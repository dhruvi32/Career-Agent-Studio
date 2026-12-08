"""
Dynamic Alumni & Employee Referral Finder.
Identifies potential internal referrers across the user's actual alma mater(s)
and previous/current employers at target hiring companies, generating 1-click
LinkedIn people search queries and personalized outreach drafts.
"""
import urllib.parse
from typing import Any, Dict, List
from matcher.scorer import extract_profile_skills


class AlumniReferralFinder:
    def __init__(self, profile: Dict[str, Any]):
        self.profile = profile or {}
        personal = self.profile.get("personal", {})
        self.candidate_name = personal.get("name") or self.profile.get("full_name") or "Candidate"
        self.phone = personal.get("phone", "")
        self.email = personal.get("email", "")
        self.github = personal.get("github_url", "")
        self.linkedin = personal.get("linkedin_url", "")
        self.exp_years = self.profile.get("total_experience_years", 0)
        self.skills = extract_profile_skills(self.profile)
        self.colleges = self._extract_colleges(personal)
        self.past_companies = self._extract_companies()

    def _extract_colleges(self, personal: Dict[str, Any]) -> List[str]:
        colleges: List[str] = []
        for edu in personal.get("education", []):
            inst = (edu.get("institution") or "").strip()
            if inst and inst not in colleges:
                colleges.append(inst)
        return colleges

    def _extract_companies(self) -> List[str]:
        companies: List[str] = []
        curr = (self.profile.get("current_company") or "").strip()
        if curr:
            companies.append(curr)
        for exp in self.profile.get("experience", []):
            comp = (exp.get("company") or "").strip()
            if comp and comp not in companies and comp.lower() != "previous employer":
                companies.append(comp)
        return companies

    def generate_search_links(self, company: str, target_role: str = "") -> Dict[str, str]:
        """Generates 1-click LinkedIn People Search URLs for college, past-company alumni, and hiring managers."""
        # 1. College Alumni at Target Company
        if self.colleges:
            college_terms = " OR ".join(f'"{c}"' for c in self.colleges[:2])
            college_query = urllib.parse.quote_plus(f"{company} ({college_terms})")
        else:
            college_query = urllib.parse.quote_plus(f'{company} ("alumni" OR "university")')
        college_link = f"https://www.linkedin.com/search/results/people/?keywords={college_query}"

        # 2. Ex-Colleagues at Target Company
        if self.past_companies:
            comp_terms = " OR ".join(f'"{c}"' for c in self.past_companies[:2])
            ex_query = urllib.parse.quote_plus(f"{company} ({comp_terms})")
        else:
            ex_query = urllib.parse.quote_plus(f"{company} {target_role}".strip())
        ex_link = f"https://www.linkedin.com/search/results/people/?keywords={ex_query}"

        # 3. Hiring Managers / Team Leads
        role_tokens = [w for w in target_role.split() if len(w) >= 3]
        role_keyword = role_tokens[0] if role_tokens else "Engineering"
        lead_query = urllib.parse.quote_plus(
            f'{company} ("{role_keyword} Manager" OR "Lead {role_keyword}" OR "Hiring Manager" OR "Director")'
        )
        lead_link = f"https://www.linkedin.com/search/results/people/?keywords={lead_query}"

        return {
            "college_alumni_search": college_link,
            "company_alumni_search": ex_link,
            "hiring_manager_search": lead_link,
            "college_label": self.colleges[0] if self.colleges else "University Alumni",
            "company_label": self.past_companies[0] if self.past_companies else "Peer Network",
        }

    def generate_referral_messages(self, job) -> Dict[str, str]:
        company = job.company
        title = job.title
        job_id = job.id
        job_url = getattr(job, "url", "")
        skills_str = ", ".join(self.skills[:4]) if self.skills else "relevant domain skills"
        exp_str = f"With {self.exp_years}+ years of experience" if self.exp_years else "With hands-on experience"
        college_name = self.colleges[0] if self.colleges else "our university"
        past_comp = self.past_companies[0] if self.past_companies else "my previous team"
        contact_line = " | ".join([x for x in [self.linkedin, self.email, self.phone] if x])

        college_msg = (
            f"Hi [Name],\n\n"
            f"I hope you are doing well! I noticed we share an affiliation with {college_name}, "
            f"and it's inspiring to see your work at {company}.\n\n"
            f"I came across the {title} opening (ID: {job_id}) at {company}. "
            f"{exp_str} specializing in {skills_str}, my background aligns closely with the role requirements.\n\n"
            f"If you're open to it, would you consider referring me for this position? "
            f"I'd be happy to send over my tailored resume and any details.\n\n"
            f"Job Link: {job_url}\n\n"
            f"Thank you for your time!\n\n"
            f"Best regards,\n{self.candidate_name}"
            + (f"\n{contact_line}" if contact_line else "")
        )

        company_msg = (
            f"Hi [Name],\n\n"
            f"I hope you're having a great week! I noticed your background at {past_comp} and your current role at {company}.\n\n"
            f"I'm targeting the {title} opening at {company} (ID: {job_id}). "
            f"{exp_str} delivering solutions across {skills_str}, I'm excited about the opportunity to contribute to the team.\n\n"
            f"If you feel comfortable submitting an internal referral, I would truly appreciate it and can share my resume right away.\n\n"
            f"Best regards,\n{self.candidate_name}"
            + (f"\n{contact_line}" if contact_line else "")
        )

        manager_msg = (
            f"Hi [Name],\n\n"
            f"I came across the {title} opening on your team at {company} (ID: {job_id}) and wanted to reach out directly.\n\n"
            f"{exp_str} working with {skills_str}, I'm confident I can bring immediate value to {company}.\n\n"
            f"I have submitted my application via the portal and would welcome a brief conversation if my profile fits what you're looking for.\n\n"
            f"Best regards,\n{self.candidate_name}"
            + (f"\n{contact_line}" if contact_line else "")
        )

        return {
            "college_alum": college_msg,
            "company_alum": company_msg,
            "hiring_manager": manager_msg,
        }

    def get_full_referral_pack(self, job) -> Dict[str, Any]:
        links = self.generate_search_links(job.company, job.title)
        messages = self.generate_referral_messages(job)
        return {
            "company": job.company,
            "role": job.title,
            "job_id": job.id,
            "links": links,
            "messages": messages,
        }
