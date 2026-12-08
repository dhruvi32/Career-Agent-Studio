#!/usr/bin/env python3
"""
Optional Terminal Quickstart Wizard for Career Agent Studio.
Allows CLI-first users to configure config/profile.json & config/criteria.json
from a resume file or interactive prompts. (Most users can simply use the built-in
Web UI onboarding wizard when launching the app!)
"""
import json
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from parsers.resume_parser import parse_resume_file
import server


def prompt_default(prompt: str, default: str = "") -> str:
    if default:
        val = input(f"{prompt} [{default}]: ").strip()
        return val if val else default
    while True:
        val = input(f"{prompt}: ").strip()
        if val:
            return val
        print("  ⚠️  This field cannot be empty.")


def run_wizard(profile_file: str = None, criteria_file: str = None):
    print("=" * 70)
    print("🚀 Welcome to Career Agent Studio — CLI Quickstart Setup")
    print("Tip: You can also launch the Desktop App (`python3 launch_app.py open`)")
    print("for the visual drag-and-drop resume onboarding experience!")
    print("=" * 70 + "\n")

    extracted = {}
    resume_path = input("Optional: Path to your resume (.pdf, .docx, .txt) to auto-fill [Press Enter to skip]: ").strip()
    if resume_path and os.path.exists(os.path.expanduser(resume_path)):
        res = parse_resume_file(os.path.expanduser(resume_path))
        extracted = res.get("extracted", {})
        if res.get("warnings"):
            print("  ⚠️ ", " ".join(res["warnings"]))
        else:
            print(f"  ✅ Extracted {len(extracted.get('skills', []))} skills from resume!")

    name = prompt_default("1. Full Name", extracted.get("name", ""))
    email = prompt_default("2. Email", extracted.get("email", ""))
    phone = input(f"3. Phone [{extracted.get('phone', '')}]: ").strip() or extracted.get("phone", "")
    location = prompt_default("4. Current City / Country", extracted.get("location", "Remote"))
    linkedin = input(f"5. LinkedIn URL [{extracted.get('linkedin_url', '')}]: ").strip() or extracted.get("linkedin_url", "")
    github = input(f"6. GitHub / Portfolio URL [{extracted.get('github_url', '')}]: ").strip() or extracted.get("github_url", "")

    current_role = prompt_default("7. Current or Most Recent Role", extracted.get("current_role", "Software Engineer"))
    current_company = input(f"8. Current or Most Recent Company [{extracted.get('current_company', '')}]: ").strip() or extracted.get("current_company", "")
    exp_str = prompt_default("9. Total Years of Experience", str(extracted.get("total_experience_years") or 3))

    default_skills = ", ".join(extracted.get("skills") or ["Python", "SQL", "Git"])
    skills_raw = prompt_default("10. Key Skills (comma-separated)", default_skills)
    default_certs = ", ".join(extracted.get("certifications") or [])
    certs_raw = input(f"11. Certifications (optional, comma-separated) [{default_certs}]: ").strip() or default_certs

    edu0 = (extracted.get("education") or [{}])[0]
    degree = input(f"12. Highest Degree [{edu0.get('degree', '')}]: ").strip() or edu0.get("degree", "")
    institution = input(f"13. University / College [{edu0.get('institution', '')}]: ").strip() or edu0.get("institution", "")

    default_roles = ", ".join(extracted.get("suggested_roles") or [current_role])
    roles_raw = prompt_default("14. Target Roles (comma-separated)", default_roles)
    locs_raw = prompt_default("15. Preferred Locations (comma-separated)", f"Remote, {location.split(',')[0].strip()}")
    salary = prompt_default("16. Expected Salary / Compensation", "Competitive")
    currency = prompt_default("17. Salary Currency (USD/INR/EUR/GBP)", "USD")
    companies_raw = input("18. Target Companies (optional, comma-separated): ").strip()

    profile_doc = server._normalize_profile_payload({
        "personal": {
            "name": name,
            "email": email,
            "phone": phone,
            "location": location,
            "linkedin_url": linkedin,
            "github_url": github,
            "education": [{"degree": degree, "institution": institution, "period": edu0.get("period", ""), "score": edu0.get("score", "")}] if (degree or institution) else [],
        },
        "current_role": current_role,
        "current_company": current_company,
        "total_experience_years": exp_str,
        "skills": skills_raw,
        "certifications": certs_raw,
        "experience": extracted.get("experience", []),
        "highlights": extracted.get("highlights", []),
    })

    criteria_doc = server._normalize_criteria_payload({
        "target_roles": roles_raw,
        "locations": locs_raw,
        "expected_salary": salary,
        "salary_currency": currency,
        "target_companies": companies_raw,
        "match_score_threshold": 60,
    })

    target_profile = profile_file or server.PROFILE_FILE
    target_criteria = criteria_file or server.CRITERIA_FILE
    server._atomic_write_json(target_profile, profile_doc)
    server._atomic_write_json(target_criteria, criteria_doc)

    print("\n✅ Saved config/profile.json and config/criteria.json locally!")
    print("Launch the full Studio UI anytime with: python3 launch_app.py open")


if __name__ == "__main__":
    run_wizard()
