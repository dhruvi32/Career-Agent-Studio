#!/usr/bin/env python3
"""
Career Agent Studio — On-Demand CLI Pipeline Runner.
Discovers live jobs matching your saved profile & preferences, scores ATS fit,
syncs into the local SQLite database & application tracker, and generates
tailored resumes, interview cheat-sheets, alumni links, and a Markdown dossier.
"""
import json
import os
import sys
from datetime import datetime
from typing import Any, Dict, List, Tuple

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from alumni.referral_finder import AlumniReferralFinder
from data.db import CareerDB
from linkedin.optimizer import LinkedInOptimizer
from matcher.scorer import JobScorer
from prep.interview_cheat_sheet import InterviewCheatSheetGenerator
from resume.generator import ResumeGenerator
from scrapers.aggregator import JobAggregator

DATA_DIR = os.path.join(BASE_DIR, "data")
SEEN_JOBS_FILE = os.path.join(DATA_DIR, "seen_jobs.json")


def load_json(filepath: str) -> Dict[str, Any]:
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
        if "search_criteria" in data and isinstance(data["search_criteria"], dict):
            merged = dict(data)
            merged.update(data["search_criteria"])
            return merged
        return data


def load_seen_jobs() -> Dict[str, str]:
    if not os.path.exists(SEEN_JOBS_FILE):
        return {}
    try:
        with open(SEEN_JOBS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_seen_jobs(seen_data: Dict[str, str]) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SEEN_JOBS_FILE, "w", encoding="utf-8") as f:
        json.dump(seen_data, f, indent=2)


def generate_recruiter_outreach(job, profile: Dict[str, Any]) -> Tuple[str, str]:
    """Generates a personalized LinkedIn / InMail outreach message from the user's profile."""
    personal = profile.get("personal", {})
    name = personal.get("name") or "Candidate"
    exp_years = profile.get("total_experience_years", 0)
    curr_role = profile.get("current_role") or "Specialist"
    skills = ", ".join((profile.get("skills") or [])[:4]) or "core domain skills"
    contact = " | ".join(x for x in [personal.get("email"), personal.get("phone"), personal.get("github_url")] if x)

    recruiter_search_query = (
        "https://www.linkedin.com/search/results/people/?keywords="
        f"{job.company.replace(' ', '+')}+recruiter+{job.title.replace(' ', '+')}"
    )
    exp_phrase = f"With {exp_years}+ years of experience as a {curr_role}" if exp_years else f"As a {curr_role}"
    message = (
        f"Hi [Name],\n\n"
        f"I came across the {job.title} opening at {job.company} (ID: {job.id}) and wanted to reach out. "
        f"{exp_phrase} specializing in {skills}, my background aligns closely with the role.\n\n"
        f"I have submitted my application via the portal and would welcome the chance to connect briefly.\n\n"
        f"Best regards,\n{name}"
        + (f" | {contact}" if contact else "")
    )
    return message, recruiter_search_query


def run_on_demand_agent(criteria_file: str = None, profile_file: str = None) -> str:
    criteria_path = criteria_file or os.path.join(BASE_DIR, "config", "criteria.json")
    profile_path = profile_file or os.path.join(BASE_DIR, "config", "profile.json")

    if not os.path.exists(criteria_path) or not os.path.exists(profile_path):
        print("⚠️  No profile or search criteria found yet.")
        print("   Launch the Studio UI (`python3 launch_app.py open`) or run `python3 quickstart.py` to set up once.")
        raise FileNotFoundError("Missing config/profile.json or config/criteria.json")

    criteria = load_json(criteria_path)
    profile = load_json(profile_path)
    cand_name = profile.get("personal", {}).get("name", "Candidate")

    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    slot = "Morning" if now.hour < 14 else "Evening"
    slot_id = slot.lower()

    print("=" * 75)
    print(f"🎯 Career Agent Studio — On-Demand Run ({now.strftime('%Y-%m-%d %I:%M %p')})")
    print(f"Candidate: {cand_name} | Target: {', '.join(criteria.get('target_roles', []))}")
    print(f"Locations: {', '.join(criteria.get('locations', []))} | Target Comp: {criteria.get('expected_salary', 'Competitive')}")
    print("=" * 75)

    print("\n[1/5] Scanning public ATS boards, remote boards & LinkedIn...")
    aggregator = JobAggregator(criteria)
    raw_jobs = aggregator.aggregate()
    print(f"-> Discovered {len(raw_jobs)} openings.")

    seen_history = load_seen_jobs()
    new_jobs_count = 0
    for job in raw_jobs:
        if job.id not in seen_history:
            new_jobs_count += 1
            seen_history[job.id] = f"{today_str}_{slot_id}"
    save_seen_jobs(seen_history)
    print(f"-> Tracking: {new_jobs_count} fresh postings flagged.")

    print("\n[2/5] Scoring and ranking against your profile...")
    scorer = JobScorer(criteria, profile)
    scored_jobs = [scorer.evaluate_and_score(job) for job in raw_jobs]
    scored_jobs.sort(key=lambda j: j.match_score, reverse=True)

    threshold = int(criteria.get("match_score_threshold", 60))
    recommended = [j for j in scored_jobs if j.match_score >= threshold]
    print(f"-> {len(recommended)} high-match roles identified (Score >= {threshold}%).")

    db = CareerDB()
    for job in scored_jobs:
        db.upsert_job(job.__dict__)

    for job in recommended[:10]:
        if not db.get_application(job.id):
            db.add_or_update_application(
                job_id=job.id,
                company=job.company,
                title=job.title,
                url=job.url,
                salary=job.salary_range,
                location=job.location,
                status="Identified",
            )

    print("\n[3/5] Tailoring resumes, alumni referral packs & interview cheat-sheets for top 3...")
    templates_dir = os.path.join(BASE_DIR, "resume", "templates")
    output_dir = os.path.join(BASE_DIR, "output")
    prep_dir = os.path.join(output_dir, "prep")
    resume_gen = ResumeGenerator(templates_dir, output_dir, profile)
    alumni_finder = AlumniReferralFinder(profile)
    cheat_sheet_gen = InterviewCheatSheetGenerator(profile, prep_dir)

    generated_assets = []
    for job in recommended[:3]:
        assets = resume_gen.generate_tailored_resume(job)
        outreach_msg, recruiter_link = generate_recruiter_outreach(job, profile)
        referral_pack = alumni_finder.get_full_referral_pack(job)
        cheat_sheet_assets = cheat_sheet_gen.generate_cheat_sheet(job)
        generated_assets.append((job, assets, outreach_msg, recruiter_link, referral_pack, cheat_sheet_assets))

    print("\n[4/5] Generating LinkedIn profile recommendations...")
    li_opt = LinkedInOptimizer(profile, criteria)
    li_recs = li_opt.generate_recommendations()

    print("\n[5/5] Compiling Markdown dossier...")
    reports_dir = os.path.join(BASE_DIR, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    report_path = os.path.join(reports_dir, f"career_dossier_{today_str}_{slot_id}.md")
    latest_path = os.path.join(reports_dir, "career_dossier_latest.md")

    content = generate_markdown_report(today_str, slot, profile, criteria, recommended, generated_assets, li_recs)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(content)
    with open(latest_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"\n✅ Done! Report written to: {report_path}")
    return report_path


def generate_markdown_report(
    today_str: str,
    slot: str,
    profile: Dict[str, Any],
    criteria: Dict[str, Any],
    jobs: List,
    generated_assets: List,
    li_recs: Dict[str, Any],
) -> str:
    cand_name = profile.get("personal", {}).get("name", "Candidate")
    exp_years = profile.get("total_experience_years", 0)
    curr_comp = profile.get("current_company", "")
    lines = [
        f"# Career Dossier — {today_str} ({slot})",
        f"**Candidate:** {cand_name}" + (f" | **Experience:** {exp_years}+ Years" if exp_years else "") + (f" ({curr_comp})" if curr_comp else ""),
        f"**Target Roles:** {', '.join(criteria.get('target_roles', []))}",
        f"**Preferred Locations:** {', '.join(criteria.get('locations', []))}",
        "",
        "---",
        "",
        "## Top Recommended Roles",
        "",
    ]
    if not jobs:
        lines.append("No jobs met the threshold. Try lowering `match_score_threshold` or broadening target roles.")
    else:
        for idx, job in enumerate(jobs[:10], 1):
            reasons_str = ", ".join(job.match_reasons or [])
            lines.extend([
                f"### {idx}. {job.title} — **{job.company}** (`{job.match_score}% Match`)",
                f"- **Job ID:** `{job.id}` | **Location:** {job.location} | **Salary:** {job.salary_range}",
                f"- **Match Fit:** {reasons_str}",
                f"- **Apply:** [{job.url}]({job.url})",
                "",
            ])

    lines.extend(["---", "", "## Tailored Resumes, Alumni Links & Interview Prep", ""])
    for job, assets, outreach_msg, recruiter_link, referral_pack, cheat_sheet_assets in generated_assets:
        lines.extend([
            f"### {job.title} at {job.company} (`{job.id}`)",
            f"- **Resume HTML:** `output/{os.path.basename(assets['html_path'])}`",
            f"- **Resume LaTeX:** `output/{os.path.basename(assets['tex_path'])}`",
            f"- **Cheat-Sheet HTML:** `output/prep/{os.path.basename(cheat_sheet_assets['html_path'])}`",
            f"- **Recruiter Search:** [LinkedIn]({recruiter_link})",
            f"- **College Alumni:** [LinkedIn]({referral_pack['links']['college_alumni_search']})",
            f"- **Past-Company Peers:** [LinkedIn]({referral_pack['links']['company_alumni_search']})",
            "",
            "```text",
            outreach_msg,
            "```",
            "",
        ])

    lines.extend(["---", "", "## LinkedIn Optimization", ""])
    for item in li_recs.get("headlines", []):
        lines.append(f"- **{item['track']}:** `{item['headline']}`")
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    run_on_demand_agent()
