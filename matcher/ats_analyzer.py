"""
Universal ATS Keyword Gap Analyzer.
Extracts keywords from actual job descriptions across any industry and compares
them against the user's profile skills and certifications.
"""
import re
from typing import Dict, List, Optional, Set
from parsers.resume_parser import SKILL_TAXONOMY


class ATSAnalyzer:
    GENERAL_COMPETENCIES = [
        "stakeholder management", "cross-functional", "project management",
        "system design", "architecture", "scalability", "performance optimization",
        "code review", "unit testing", "integration testing", "observability",
        "monitoring", "troubleshooting", "incident response", "documentation",
        "data governance", "security", "compliance", "process optimization",
        "mentorship", "communication", "leadership", "analytics", "reporting",
        "automation", "cloud", "api design", "distributed systems",
    ]

    ALL_KEYWORDS: List[str] = list(dict.fromkeys(
        [s.lower() for s in SKILL_TAXONOMY] + GENERAL_COMPETENCIES
    ))

    @classmethod
    def extract_keywords(cls, text: str, extra_terms: Optional[List[str]] = None) -> Set[str]:
        if not text:
            return set()
        text_lower = text.lower()
        found: Set[str] = set()

        bank = list(cls.ALL_KEYWORDS)
        if extra_terms:
            for t in extra_terms:
                tl = str(t).strip().lower()
                if tl and tl not in bank:
                    bank.append(tl)

        for term in bank:
            if len(term) <= 2:
                pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
                if re.search(pattern, text_lower):
                    found.add(term)
            else:
                pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
                if re.search(pattern, text_lower):
                    found.add(term)
        return found

    @classmethod
    def analyze_gap(cls, job_desc: str, profile_skills: List[str]) -> Dict:
        profile_clean = [str(s).strip() for s in (profile_skills or []) if str(s).strip()]
        profile_lower = {s.lower() for s in profile_clean}

        jd_keywords = cls.extract_keywords(job_desc, extra_terms=profile_clean)
        matched = sorted(jd_keywords.intersection(profile_lower))
        emphasis = sorted(jd_keywords.difference(profile_lower))

        total = len(jd_keywords)
        ats_score = round((len(matched) / total) * 100) if total > 0 else 100

        return {
            "matched_keywords": matched,
            "suggested_emphasis": emphasis[:10],
            "ats_score_pct": ats_score,
        }
