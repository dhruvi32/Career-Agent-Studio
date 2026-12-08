"""
Dynamic LinkedIn Profile Optimizer.
Generates SEO headlines, About narratives, and top featured skills tailored
to any user's profile and target roles.
"""
from typing import Any, Dict, List
from matcher.scorer import extract_profile_skills


class LinkedInOptimizer:
    def __init__(self, profile: Dict[str, Any], criteria: Dict[str, Any] = None):
        self.profile = profile or {}
        self.criteria = criteria or {}

    def generate_recommendations(self) -> Dict[str, Any]:
        skills = extract_profile_skills(self.profile) or ["Problem Solving", "Project Delivery"]
        current_role = self.profile.get("current_role") or "Specialist"
        current_company = self.profile.get("current_company") or ""
        exp_years = self.profile.get("total_experience_years", 0)
        target_roles = self.criteria.get("target_roles") or [current_role]

        top_role = target_roles[0]
        sec_role = target_roles[1] if len(target_roles) > 1 else current_role
        exp_tag = f" | {exp_years}+ Yrs Exp" if exp_years else ""
        comp_tag = f" | Ex-{current_company}" if current_company else ""
        top_three = ", ".join(skills[:3])

        headlines = [
            {
                "track": f"{top_role} Track (Recommended)",
                "headline": f"{top_role} | {top_three}{exp_tag}{comp_tag}",
            },
            {
                "track": f"{sec_role} Track",
                "headline": f"{top_role} & {sec_role} | {' • '.join(skills[:4])}",
            },
        ]

        about = (
            f"Results-focused {top_role}"
            + (f" with {exp_years}+ years of experience" if exp_years else "")
            + f" specializing in {', '.join(skills[:5])}.\n\n"
            + f"Core Competencies: {' | '.join(skills[:10])}\n\n"
            + "Open to connecting with hiring leaders, peers, and teams building impactful products."
        )

        return {
            "headlines": headlines,
            "about_section": about,
            "top_skills_to_feature": skills[:5],
        }
