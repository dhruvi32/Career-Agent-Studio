"""
Dynamic Job Scorer and Ranker Engine.
Scores any job posting against any user's saved profile, skills, target roles,
preferred locations, and target companies.
"""
import re
from typing import Dict, List, Optional, Set, Tuple
from scrapers.base import JobListing

_STOP_WORDS = {
    "senior", "sr", "junior", "jr", "lead", "principal", "staff", "associate",
    "intern", "i", "ii", "iii", "iv", "and", "or", "of", "for", "the", "in",
}

_LOCATION_ALIASES = {
    "bengaluru": ["bangalore", "bengaluru", "blr"],
    "bangalore": ["bangalore", "bengaluru", "blr"],
    "new york": ["new york", "nyc", "ny"],
    "nyc": ["new york", "nyc", "ny"],
    "san francisco": ["san francisco", "sf", "bay area"],
    "london": ["london", "uk", "united kingdom"],
    "gurugram": ["gurugram", "gurgaon"],
    "gurgaon": ["gurugram", "gurgaon"],
}


def extract_profile_skills(profile: Dict) -> List[str]:
    skills: List[str] = []
    seen: Set[str] = set()

    def _add(item: str):
        s = str(item).strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            skills.append(s)

    raw_skills = profile.get("skills", [])
    if isinstance(raw_skills, list):
        for s in raw_skills:
            _add(s)
    elif isinstance(raw_skills, dict):
        for v in raw_skills.values():
            if isinstance(v, list):
                for s in v:
                    _add(s)

    tech_skills = profile.get("technical_skills", {})
    if isinstance(tech_skills, dict):
        for v in tech_skills.values():
            if isinstance(v, list):
                for s in v:
                    _add(s)

    for s in profile.get("key_skills", []):
        _add(s)

    return skills


def classify_track(title_lower: str, target_roles: List[str]) -> str:
    combined = f"{title_lower} {' '.join(target_roles).lower()}"
    if any(k in title_lower for k in ("data", "analyst", "analytics", "bi ", "business intelligence", "tableau", "power bi")):
        return "data_analytics"
    if any(k in title_lower for k in ("devops", "sre", "cloud", "infrastructure", "platform", "kubernetes")):
        return "cloud_devops"
    if any(k in title_lower for k in ("product", "designer", "ux", "ui", "research")):
        return "product_design"
    if any(k in title_lower for k in ("finance", "financial", "accounting", "operations", "marketing", "sales", "hr")):
        return "business_finance"
    if any(k in title_lower for k in ("engineer", "developer", "programmer", "software", "backend", "frontend", "full stack", "fullstack")):
        return "software_engineering"
    if any(k in combined for k in ("data", "analyst")):
        return "data_analytics"
    return "general"


def _parse_salary_range(text: str, default_currency: str = "") -> Optional[Tuple[float, float, str]]:
    """Extracts (min_annual, max_annual, unit) if text contains numeric compensation."""
    if not text:
        return None
    low = text.lower().strip()
    if any(w in low for w in ("not disclosed", "competitive", "see listing", "negotiable", "tbd")):
        return None

    currency = default_currency.upper().strip()
    if "£" in text or "gbp" in low:
        currency = "GBP"
    elif "€" in text or "eur" in low:
        currency = "EUR"
    elif "₹" in text or "inr" in low or "lpa" in low or "lakh" in low:
        currency = "INR"
    elif "$" in text or "usd" in low:
        currency = "USD"

    is_lpa = "lpa" in low or "lakh" in low
    nums = re.findall(r"(\d+(?:\.\d+)?)\s*(k|m|lpa|lakhs?)?", low)
    values: List[float] = []
    for num_str, suffix in nums:
        val = float(num_str)
        if suffix == "k":
            val *= 1000.0
        elif suffix == "m":
            val *= 1_000_000.0
        elif is_lpa or suffix in ("lpa", "lakh", "lakhs"):
            val *= 100_000.0
        elif val < 500 and not is_lpa:
            # Ambiguous small number (e.g. hourly or malformed) unless k/lpa specified
            continue
        values.append(val)
    if not values:
        return None
    return min(values), max(values), currency


class JobScorer:
    def __init__(self, criteria: Dict, profile: Dict):
        if "search_criteria" in criteria and isinstance(criteria["search_criteria"], dict):
            merged = dict(criteria)
            merged.update(criteria["search_criteria"])
            self.criteria = merged
        else:
            self.criteria = criteria
        self.profile = profile
        self.user_skills = extract_profile_skills(profile)
        self.user_certs = [str(c).strip() for c in (profile.get("certifications") or []) if str(c).strip()]

    def evaluate_and_score(self, job: JobListing) -> JobListing:
        score = 0
        reasons: List[str] = []

        title_lower = (job.title or "").lower()
        company_lower = (job.company or "").lower()
        location_lower = (job.location or "").lower()
        desc_lower = (job.description or "").lower()
        searchable = f"{title_lower} {desc_lower}"

        # 1. Role Title Alignment (up to 35 pts)
        target_roles = [r.strip() for r in self.criteria.get("target_roles", []) if r.strip()]
        if not target_roles and self.profile.get("current_role"):
            target_roles = [self.profile["current_role"]]

        role_matched = False
        for role in target_roles:
            if role.lower() in title_lower:
                score += 35
                reasons.append(f"Target role match: '{role}'")
                role_matched = True
                break

        if not role_matched and target_roles:
            role_tokens = []
            for role in target_roles:
                for tok in re.split(r"[\s/,&-]+", role.lower()):
                    if len(tok) >= 3 and tok not in _STOP_WORDS and tok not in role_tokens:
                        role_tokens.append(tok)
            matched_tokens = [tok for tok in role_tokens if re.search(r"\b" + re.escape(tok) + r"\b", title_lower)]
            if len(matched_tokens) >= 2:
                score += 28
                reasons.append(f"Strong role keyword alignment: {', '.join(matched_tokens[:2])}")
            elif len(matched_tokens) == 1:
                score += 20
                reasons.append(f"Related role keyword: '{matched_tokens[0]}'")

        # 2. Location Fit (up to 25 pts)
        locations = [l.strip() for l in self.criteria.get("locations", []) if l.strip()]
        wants_remote = not locations or any(
            term in " ".join(locations).lower() for term in ("remote", "worldwide", "anywhere", "global")
        )
        is_job_remote = any(term in location_lower for term in ("remote", "worldwide", "global", "anywhere"))

        loc_matched = False
        for loc in locations:
            loc_l = loc.lower()
            aliases = _LOCATION_ALIASES.get(loc_l, [loc_l])
            if any(alias in location_lower for alias in aliases):
                score += 25
                reasons.append(f"Preferred location: '{loc}'")
                loc_matched = True
                break

        if not loc_matched:
            if is_job_remote and wants_remote:
                score += 25
                reasons.append("Remote / Worldwide eligibility matched")
            elif is_job_remote:
                score += 20
                reasons.append("Remote role flexibility")

        # 3. Target Company Boost (up to 15 pts)
        target_companies = [c.strip() for c in self.criteria.get("target_companies", []) if c.strip()]
        if target_companies:
            for comp in target_companies:
                if comp.lower() in company_lower or company_lower in comp.lower():
                    score += 15
                    reasons.append(f"Target company: '{comp}'")
                    break
        else:
            score += 10

        # 4. Profile Skills & Certifications Overlap (up to 25 pts)
        matched_skills: List[str] = []
        for sk in self.user_skills:
            sk_l = sk.lower()
            if len(sk_l) <= 4 and sk_l.isalnum():
                pat = r"(?<![a-z0-9])" + re.escape(sk_l) + r"(?![a-z0-9])"
                if re.search(pat, searchable):
                    matched_skills.append(sk)
            elif len(sk_l) <= 2:
                pat = r"(?<![a-z0-9])" + re.escape(sk_l) + r"(?![a-z0-9])"
                if re.search(pat, searchable):
                    matched_skills.append(sk)
            elif sk_l in searchable:
                matched_skills.append(sk)

        matched_certs: List[str] = []
        for cert in self.user_certs:
            c_l = cert.lower()
            if c_l in searchable:
                matched_certs.append(cert)

        if len(matched_skills) >= 3:
            score += 25
            reasons.append(f"Strong skill overlap: {', '.join(matched_skills[:4])}")
        elif len(matched_skills) == 2:
            score += 20
            reasons.append(f"Skill overlap: {', '.join(matched_skills)}")
        elif len(matched_skills) == 1:
            score += 14
            reasons.append(f"Skill match: {matched_skills[0]}")
        elif matched_certs:
            score += 14
            reasons.append(f"Certification match: {matched_certs[0]}")
        elif len(desc_lower) < 80:
            # Brief listings without full JD shouldn't be zeroed out on skills
            score += 10

        if matched_certs and matched_skills:
            score += 5
            reasons.append(f"Credential match: {matched_certs[0]}")

        # 5. Experience Level Alignment (adjusts score when JD specifies years)
        exp_m = re.search(
            r"(?:\b(\d{1,2})\s*(?:\+|-\s*\d{1,2})?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:[a-z]+\s+){0,2}experience\b"
            r"|\bexperience\s*[:\-]?\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b)",
            searchable,
        )
        if exp_m:
            req_yrs = float(exp_m.group(1) or exp_m.group(2))
            user_exp = float(self.profile.get("total_experience_years") or 0)
            pref_min = self.criteria.get("min_experience_years")
            pref_max = self.criteria.get("max_experience_years")
            cap = max(float(pref_max) if pref_max is not None else 0.0, user_exp)
            if cap > 0 and req_yrs > cap + 3:
                score = max(0, score - 15)
                reasons.append(f"Requires {req_yrs:g}+ yrs exp (above {cap:g} yrs target)")
            elif pref_min is not None and pref_max is not None and float(pref_min) <= req_yrs <= float(pref_max):
                score += 5
                reasons.append(f"Experience fit ({req_yrs:g}+ yrs)")

        # 6. Compensation Alignment (when job discloses numeric salary & user set expected salary)
        pref_cur = str(self.criteria.get("salary_currency") or "")
        user_sal = _parse_salary_range(str(self.criteria.get("expected_salary") or ""), pref_cur)
        job_sal = _parse_salary_range(str(job.salary_range or ""), pref_cur)
        if user_sal and job_sal and (not user_sal[2] or not job_sal[2] or user_sal[2] == job_sal[2]):
            if job_sal[1] >= user_sal[0] * 0.9:
                score += 5
                reasons.append(f"Compensation aligns ({job.salary_range})")
            elif job_sal[1] < user_sal[0] * 0.7:
                score = max(0, score - 10)
                reasons.append(f"Listed pay below expected ({job.salary_range})")

        job.target_track = classify_track(title_lower, target_roles)
        job.match_score = min(score, 100)
        job.match_reasons = reasons
        return job
