"""
Dynamic Interview Prep Cheat-Sheet Generator.
Generates company-specific culture intelligence, role-specific technical questions,
STAR behavioral story prompts mapped to the user's actual experience, and
reverse-interviewing questions in both Markdown (.md) and Printable HTML (.html).
"""
import html
import os
import re
from typing import Any, Dict, List
from matcher.scorer import extract_profile_skills

COMPANY_INTEL: Dict[str, Dict[str, Any]] = {
    "amazon": {
        "culture": "Amazon Leadership Principles (LPs): 'Customer Obsession', 'Invent and Simplify', 'Bias for Action', and 'Deliver Results'.",
        "focus_areas": [
            "Quantified customer impact and operational efficiency metrics.",
            "Scalable system/data design and edge-case ownership.",
            "Translating ambiguous requirements into crisp deliverables.",
        ],
        "interviewer_tips": "Structure every behavioral answer using STAR (Situation, Task, Action, Result) with concrete numbers.",
    },
    "google": {
        "culture": "Engineering rigor, scalability, user focus, and collaborative 'Googleyness'.",
        "focus_areas": [
            "Clean architecture, algorithmic/query efficiency, and testability.",
            "Root-cause debugging and trade-off analysis under scale.",
            "Clear communication of assumptions before jumping into implementation.",
        ],
        "interviewer_tips": "Think out loud, clarify constraints early, and discuss trade-offs (latency vs. cost vs. simplicity).",
    },
    "microsoft": {
        "culture": "Growth mindset, customer empathy, cross-team collaboration, and enterprise reliability.",
        "focus_areas": [
            "Modular design, maintainability, and cloud-scale resilience.",
            "Inclusive collaboration and iterative product delivery.",
            "Security, accessibility, and automated quality gates.",
        ],
        "interviewer_tips": "Emphasize how you learned from setbacks, mentored peers, and delivered value across teams.",
    },
    "stripe": {
        "culture": "Users first, extreme reliability, thoughtful API/data design, and fast execution.",
        "focus_areas": [
            "Idempotency, data consistency, and edge-case handling in financial/production systems.",
            "Pragmatic debugging and clean, readable code.",
            "Strong product intuition and written communication.",
        ],
        "interviewer_tips": "Be methodical, verify edge cases, and focus on reliability and developer/user experience.",
    },
    "jp morgan": {
        "culture": "Corporate technology & financial services with strict emphasis on governance, security, and zero-defect reliability.",
        "focus_areas": [
            "Data integrity, ACID compliance, and auditability.",
            "Automated validation pipelines and risk mitigation.",
            "Clear executive reporting and stakeholder alignment.",
        ],
        "interviewer_tips": "Highlight reliability, testing discipline, and compliance awareness.",
    },
    "morgan stanley": {
        "culture": "Institutional analytical rigor, high-throughput systems, and timely stakeholder reporting.",
        "focus_areas": [
            "Performance optimization, clean data modeling, and latency reduction.",
            "Cross-functional communication with technical and business teams.",
        ],
        "interviewer_tips": "Show end-to-end ownership from design/ingestion through production monitoring.",
    },
}

DEFAULT_INTEL: Dict[str, Any] = {
    "culture": "Modern engineering and product-driven culture valuing ownership, measurable impact, and collaborative problem-solving.",
    "focus_areas": [
        "Core domain fundamentals and practical architecture/modeling trade-offs.",
        "Reliability, automation, and debugging complex real-world bottlenecks.",
        "Clear communication with cross-functional stakeholders.",
    ],
    "interviewer_tips": "Be specific with metrics, explain the 'why' behind your decisions, and connect technical work to business outcomes.",
}


def _track_questions(track: str, skills: List[str], job_title: str) -> List[Dict[str, str]]:
    skills_str = ", ".join(skills[:4]) if skills else "your core stack"
    if track == "data_analytics":
        return [
            {
                "q": "How do you diagnose and optimize a slow analytical SQL query over large datasets?",
                "a": "1. Inspect the query plan (`EXPLAIN` / `EXPLAIN ANALYZE`) for full table scans or expensive joins.\n"
                     "2. Add selective composite indexes, avoid non-sargable functions in `WHERE`, and filter early with CTEs.\n"
                     "3. Partition large fact tables and materialize recurring aggregations.",
            },
            {
                "q": "Explain ROW_NUMBER(), RANK(), and DENSE_RANK() with a practical business example.",
                "a": "- `ROW_NUMBER()`: unique sequential IDs (1, 2, 3, 4) — ideal for deduplicating latest records.\n"
                     "- `RANK()`: shares rank on ties with gaps (1, 2, 2, 4).\n"
                     "- `DENSE_RANK()`: shares rank without gaps (1, 2, 2, 3) — ideal for top-N revenue tiers.",
            },
            {
                "q": "How do you handle missing values, schema drift, and KPI discrepancies in pipelines?",
                "a": "Profile null rates, distinguish MCAR vs. systemic drops, enforce automated schema assertions before dashboard refresh, and document metric definitions with stakeholders.",
            },
        ]
    if track == "cloud_devops":
        return [
            {
                "q": "How do you design a zero-downtime CI/CD deployment pipeline?",
                "a": "Use immutable build artifacts, automated unit/integration gates, blue-green or canary rollouts with health checks, and automated rollback triggers on error-rate spikes.",
            },
            {
                "q": "How do you troubleshoot a production latency spike or CrashLoopBackOff?",
                "a": "Check golden signals (latency, traffic, errors, saturation), inspect logs/events, correlate recent deploys, isolate resource limits/OOMs, and mitigate before deep root-cause remediation.",
            },
            {
                "q": f"How have you applied {skills_str} to improve infrastructure reliability?",
                "a": "Walk through an Infrastructure-as-Code, containerization, or monitoring improvement with measurable MTTR or deployment speed gains.",
            },
        ]
    if track == "product_design":
        return [
            {
                "q": f"How do you prioritize competing roadmap items for a {job_title} initiative?",
                "a": "Align on North Star metrics, evaluate user impact vs. engineering effort (RICE/ICE), validate assumptions with user research/experiments, and communicate clear trade-offs.",
            },
            {
                "q": "How do you measure feature success post-launch?",
                "a": "Define leading adoption metrics, guardrails (latency, churn, support tickets), and run structured A/B or cohort analyses before iterating.",
            },
        ]
    if track == "software_engineering":
        return [
            {
                "q": "How do you design a scalable API or service for high throughput and reliability?",
                "a": "Define clear contracts and pagination, add caching and connection pooling, handle idempotency and retries with backoff, and instrument structured logging/metrics.",
            },
            {
                "q": "How do you approach debugging an intermittent production failure?",
                "a": "Reproduce with minimal test cases, correlate traces/logs around timestamps, inspect concurrency/state boundaries, add regression tests, and deploy a clean fix.",
            },
            {
                "q": f"What trade-offs do you consider when working with {skills_str}?",
                "a": "Discuss maintainability, test coverage, latency/memory footprint, and team velocity using a concrete project example.",
            },
        ]
    return [
        {
            "q": f"What core methodologies and tools ({skills_str}) make you effective as a {job_title}?",
            "a": "Connect your primary skills directly to the job requirements with concrete examples of process improvements and measurable results.",
        },
        {
            "q": "How do you manage competing priorities and ambiguous requirements?",
            "a": "Clarify success criteria with stakeholders, break work into milestone deliverables, surface risks early, and iterate based on feedback.",
        },
    ]


class InterviewCheatSheetGenerator:
    def __init__(self, profile: Dict[str, Any], output_dir: str):
        self.profile = profile or {}
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        personal = self.profile.get("personal", {})
        self.candidate_name = personal.get("name") or self.profile.get("full_name") or "Candidate"
        self.skills = extract_profile_skills(self.profile)
        self.exp_years = self.profile.get("total_experience_years", 0)

    def _get_company_intel(self, company_name: str) -> Dict[str, Any]:
        comp_lower = (company_name or "").lower()
        for key, intel in COMPANY_INTEL.items():
            if key in comp_lower or comp_lower in key:
                return intel
        return DEFAULT_INTEL

    def generate_cheat_sheet(self, job) -> Dict[str, str]:
        intel = self._get_company_intel(job.company)
        md_content = self._build_markdown(job, intel)
        html_content = self._build_html(job, md_content)

        safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"Interview_CheatSheet_{job.company}_{job.title}").strip("_")
        md_path = os.path.join(self.output_dir, f"{safe_slug[:85]}.md")
        html_path = os.path.join(self.output_dir, f"{safe_slug[:85]}.html")

        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return {
            "md_path": md_path,
            "html_path": html_path,
            "company": job.company,
            "title": job.title,
        }

    def _build_star_stories(self) -> List[Dict[str, str]]:
        stories: List[Dict[str, str]] = []
        highlights = list(self.profile.get("highlights", []))
        for exp in self.profile.get("experience", []):
            comp = exp.get("company", "")
            for role in exp.get("roles", []):
                r_title = role.get("title", "")
                for b in role.get("bullets", []):
                    if len(stories) < 3:
                        stories.append({
                            "title": f"Project Highlight ({comp or r_title})",
                            "prompt": "'Tell me about an impactful initiative you led or delivered.'",
                            "star": (
                                f"- **Context:** In my role as {r_title or 'team contributor'}"
                                + (f" at {comp}" if comp else "")
                                + ".\n"
                                f"- **Action & Result:** {b}\n"
                                f"- **Prep Tip:** Quantify scope, your personal ownership, and the measurable before/after outcome."
                            ),
                        })

        if not stories and highlights:
            for idx, h in enumerate(highlights[:3], 1):
                stories.append({
                    "title": f"Key Achievement #{idx}",
                    "prompt": "'Walk me through a challenging problem you solved.'",
                    "star": f"- **Action & Result:** {h}\n- **Prep Tip:** Expand with the initial bottleneck, alternatives considered, and final impact.",
                })

        if not stories:
            stories.append({
                "title": "High-Impact Delivery Story",
                "prompt": "'Tell me about a challenging project you delivered end-to-end.'",
                "star": (
                    "- **Situation:** Describe the business/technical constraint and stakes.\n"
                    "- **Task:** Clarify your specific ownership.\n"
                    "- **Action:** Explain the tools, trade-offs, and collaboration involved.\n"
                    "- **Result:** Share concrete metrics (time saved, quality improved, users impacted)."
                ),
            })
        return stories

    def _build_markdown(self, job, intel: Dict[str, Any]) -> str:
        exp_label = f" ({self.exp_years}+ Years Experience)" if self.exp_years else ""
        track = getattr(job, "target_track", "general")
        tech_qas = _track_questions(track, self.skills, job.title)
        star_stories = self._build_star_stories()

        lines: List[str] = [
            "# Interview Prep Cheat-Sheet",
            f"### Target Role: **{job.title}** at **{job.company}** (`ID: {job.id}`)",
            f"- **Candidate:** {self.candidate_name}{exp_label}",
            f"- **Compensation:** {getattr(job, 'salary_range', 'Not Disclosed')} | **Location:** {job.location}",
            f"- **Direct Link:** [{job.url}]({job.url})",
            "",
            "---",
            "",
            "## 1. Company Intel & Cultural Focus",
            f"**Core Philosophy:** {intel['culture']}",
            "",
            "**Key Evaluation Drivers:**",
        ]
        for f_item in intel["focus_areas"]:
            lines.append(f"- {f_item}")
        lines.append(f"\n**Interviewer Tip:** _{intel['interviewer_tips']}_\n")
        lines.append("---\n")

        lines.append("## 2. Role-Specific Technical & Domain Questions\n")
        for idx, qa in enumerate(tech_qas, 1):
            lines.append(f"### Q{idx}: {qa['q']}")
            lines.append(f"{qa['a']}\n")

        lines.append("---\n")
        lines.append("## 3. STAR Behavioral Stories (Mapped to Your Profile)\n")
        for s in star_stories:
            lines.append(f"### {s['title']}")
            lines.append(f"**Prompt:** _{s['prompt']}_\n")
            lines.append(f"{s['star']}\n")

        lines.append("---\n")
        lines.append("## 4. High-Impact Questions to Ask the Interviewer\n")
        questions = [
            f"What does success look like in the first 90 days for someone stepping into this {job.title} role at {job.company}?",
            f"What are the biggest technical or operational bottlenecks the team is tackling over the next two quarters?",
            "How does the team measure quality, reliability, and cross-functional impact?",
            f"What recent project or decision at {job.company} are you most proud of?",
        ]
        for idx, q in enumerate(questions, 1):
            lines.append(f"- {idx}. *{q}*")

        lines.append("\n---\n*Generated locally by Career Agent Studio*")
        return "\n".join(lines)

    def _build_html(self, job, md_content: str) -> str:
        # Escape raw HTML characters before applying lightweight markdown formatting
        safe_md = html.escape(md_content, quote=False)
        paragraphs: List[str] = []

        def _fmt_inline(txt: str) -> str:
            txt = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", txt)
            txt = re.sub(r"\*(.+?)\*", r"<em>\1</em>", txt)
            txt = re.sub(r"`(.+?)`", r"<code>\1</code>", txt)
            txt = re.sub(
                r"\[(.+?)\]\((https?://[^\s)]+)\)",
                r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
                txt,
            )
            return txt

        for raw_line in safe_md.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line == "---":
                paragraphs.append("<hr/>")
            elif line.startswith("### "):
                paragraphs.append(f"<h3>{_fmt_inline(line[4:])}</h3>")
            elif line.startswith("## "):
                paragraphs.append(f"<h2>{_fmt_inline(line[3:])}</h2>")
            elif line.startswith("# "):
                paragraphs.append(f"<h1>{_fmt_inline(line[2:])}</h1>")
            elif line.startswith("- "):
                paragraphs.append(f"<li>{_fmt_inline(line[2:])}</li>")
            else:
                paragraphs.append(f"<p>{_fmt_inline(line)}</p>")

        content_html = "\n".join(paragraphs)
        title_esc = html.escape(f"{job.title} at {job.company}")

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Interview Cheat-Sheet — {title_esc}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #1e293b; background: #f8fafc; margin: 0; padding: 2rem; line-height: 1.6; }}
  .container {{ max-width: 860px; margin: 0 auto; background: #ffffff; padding: 2.25rem 2.75rem; border-radius: 12px; border: 1px solid #e2e8f0; box-shadow: 0 4px 16px rgba(15,23,42,0.06); }}
  h1 {{ color: #0f172a; font-size: 1.7rem; border-bottom: 2px solid #4f46e5; padding-bottom: 0.45rem; margin-top: 0; }}
  h2 {{ color: #4338ca; font-size: 1.25rem; margin-top: 1.75rem; border-bottom: 1px solid #e2e8f0; padding-bottom: 0.25rem; }}
  h3 {{ color: #0f172a; font-size: 1.05rem; margin-top: 1.1rem; }}
  p, li {{ font-size: 0.94rem; color: #334155; }}
  li {{ margin-bottom: 0.35rem; }}
  code {{ background: #f1f5f9; color: #0369a1; padding: 0.12rem 0.38rem; border-radius: 4px; font-size: 0.88em; }}
  a {{ color: #4f46e5; text-decoration: none; font-weight: 600; }}
  a:hover {{ text-decoration: underline; }}
  hr {{ border: none; border-top: 1px solid #e2e8f0; margin: 1.4rem 0; }}
  .print-btn {{ background: #4f46e5; color: #fff; padding: 0.5rem 1.1rem; border: none; border-radius: 6px; font-size: 0.85rem; font-weight: 700; cursor: pointer; float: right; }}
  @media print {{ body {{ background: #fff; padding: 0; }} .container {{ border: none; box-shadow: none; padding: 0; }} .print-btn {{ display: none; }} }}
</style>
</head>
<body>
<div class="container">
  <button class="print-btn" onclick="window.print()">Print / Save as PDF</button>
  {content_html}
</div>
</body>
</html>"""
