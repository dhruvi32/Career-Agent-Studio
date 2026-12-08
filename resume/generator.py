"""
Dynamic ATS Resume Generator.
Synthesizes tailored LaTeX (.tex), Markdown (.md), and Printable HTML/PDF (.html) resumes
purely from the user's saved profile and the target job listing.
"""
import html
import os
import re
from typing import Any, Dict, List
from matcher.scorer import extract_profile_skills
from scrapers.base import JobListing


def _escape_latex(text: str) -> str:
    """Escapes special LaTeX characters so arbitrary user/company strings compile cleanly."""
    if not text:
        return ""
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    out = str(text)
    for old, new in replacements:
        out = out.replace(old, new)
    return out


class ResumeGenerator:
    def __init__(self, templates_dir: str, output_dir: str, profile: Dict[str, Any]):
        self.templates_dir = templates_dir
        self.output_dir = output_dir
        self.profile = profile or {}
        os.makedirs(output_dir, exist_ok=True)

    def generate_tailored_resume(self, job: JobListing) -> Dict[str, str]:
        personal = self.profile.get("personal", {})
        candidate_name = personal.get("name") or self.profile.get("full_name") or "Candidate"

        safe_name = re.sub(r"[^a-zA-Z0-9]+", "_", candidate_name).strip("_") or "Candidate"
        safe_company = re.sub(r"[^a-zA-Z0-9]+", "_", job.company).strip("_") or "Company"
        safe_role = re.sub(r"[^a-zA-Z0-9]+", "_", job.title).strip("_") or "Role"
        base_name = f"{safe_name}_{safe_role[:40]}_{safe_company[:30]}"

        tex_path = os.path.join(self.output_dir, f"{base_name}.tex")
        md_path = os.path.join(self.output_dir, f"{base_name}.md")
        html_path = os.path.join(self.output_dir, f"{base_name}.html")

        with open(tex_path, "w", encoding="utf-8") as f:
            f.write(self._render_latex_resume(job))

        with open(md_path, "w", encoding="utf-8") as f:
            f.write(self._render_markdown_resume(job))

        with open(html_path, "w", encoding="utf-8") as f:
            f.write(self._render_html_resume(job))

        return {
            "tex_path": tex_path,
            "md_path": md_path,
            "html_path": html_path,
        }

    def _prioritized_skills(self, job: JobListing) -> List[str]:
        all_skills = extract_profile_skills(self.profile)
        jd_lower = f"{job.title} {job.description}".lower()
        matched = [s for s in all_skills if s.lower() in jd_lower]
        remaining = [s for s in all_skills if s not in matched]
        return matched + remaining

    def _experience_entries(self) -> List[Dict[str, Any]]:
        exp = self.profile.get("experience", [])
        if isinstance(exp, list) and exp:
            return exp
        current_role = self.profile.get("current_role", "")
        current_company = self.profile.get("current_company", "")
        highlights = self.profile.get("highlights", []) or self.profile.get("past_highlights", [])
        if current_role or current_company or highlights:
            return [{
                "company": current_company or "Professional Experience",
                "location": self.profile.get("personal", {}).get("location", ""),
                "period": "",
                "roles": [{
                    "title": current_role or "Specialist",
                    "period": "",
                    "bullets": list(highlights),
                }],
            }]
        return []

    def _summary_text(self, job: JobListing, skills: List[str]) -> str:
        custom_summary = (self.profile.get("summary") or "").strip()
        exp_years = self.profile.get("total_experience_years", 0)
        role = self.profile.get("current_role") or job.title
        top_skills = ", ".join(skills[:6]) if skills else "core domain skills"
        certs = self.profile.get("certifications", [])
        exp_phrase = f" with {exp_years}+ years of experience" if exp_years else ""
        cert_phrase = f" Holds credentials including {', '.join(certs[:2])}." if certs else ""
        if custom_summary:
            return f"{custom_summary} Tailored for {job.title} at {job.company} with strengths in {top_skills}."
        return (
            f"Results-driven {role}{exp_phrase} specializing in {top_skills}.{cert_phrase} "
            f"Focused on delivering measurable outcomes for the {job.title} role at {job.company}."
        )

    def _render_markdown_resume(self, job: JobListing) -> str:
        personal = self.profile.get("personal", {})
        name = personal.get("name") or "Candidate"
        contact_parts = [
            p for p in [
                personal.get("location"),
                personal.get("phone"),
                personal.get("email"),
                personal.get("linkedin_url"),
                personal.get("github_url"),
                personal.get("portfolio_url"),
            ] if p
        ]
        skills = self._prioritized_skills(job)
        summary = self._summary_text(job, skills)
        experiences = self._experience_entries()
        certs = self.profile.get("certifications", [])
        education = personal.get("education", [])
        awards = self.profile.get("awards", [])

        lines = [f"# {name}"]
        if contact_parts:
            lines.append(" | ".join(contact_parts))
        lines.extend([
            "",
            "---",
            "",
            f"## Targeted Position",
            f"**{job.title}** at **{job.company}** (`{job.id}`)",
            "",
            "## Professional Summary",
            summary,
            "",
        ])

        if skills:
            lines.append("## Skills & Competencies")
            lines.append(", ".join(skills))
            lines.append("")

        if experiences:
            lines.append("## Professional Experience")
            for exp in experiences:
                comp = exp.get("company", "")
                loc = exp.get("location", "")
                comp_line = f"### **{comp}**" + (f" | {loc}" if loc else "")
                lines.append(comp_line)
                for role in exp.get("roles", []):
                    r_title = role.get("title", "")
                    r_period = role.get("period") or exp.get("period", "")
                    lines.append(f"**{r_title}**" + (f" *({r_period})*" if r_period else ""))
                    bullets = role.get("bullets") or role.get("data_analyst_bullets") or role.get("python_dev_bullets") or []
                    for b in bullets:
                        lines.append(f"* {b}")
                lines.append("")

        if certs:
            lines.append("## Certifications")
            for c in certs:
                lines.append(f"* {c}")
            lines.append("")

        if education:
            lines.append("## Education")
            for edu in education:
                deg = edu.get("degree", "")
                inst = edu.get("institution", "")
                per = edu.get("period", "")
                sc = edu.get("score", "")
                parts = [p for p in [deg, inst, per, sc] if p]
                lines.append(f"* {' — '.join(parts)}")
            lines.append("")

        if awards:
            lines.append("## Awards & Achievements")
            for a in awards:
                lines.append(f"* {a}")
            lines.append("")

        return "\n".join(lines)

    def _render_html_resume(self, job: JobListing) -> str:
        personal = self.profile.get("personal", {})
        name = html.escape(personal.get("name") or "Candidate")
        contact_items = [
            html.escape(p) for p in [
                personal.get("location"),
                personal.get("phone"),
                personal.get("email"),
                personal.get("linkedin_url"),
                personal.get("github_url"),
                personal.get("portfolio_url"),
            ] if p
        ]
        skills = self._prioritized_skills(job)
        summary = html.escape(self._summary_text(job, skills))
        experiences = self._experience_entries()
        certs = self.profile.get("certifications", [])
        education = personal.get("education", [])
        awards = self.profile.get("awards", [])

        skills_html = ""
        if skills:
            skills_html = (
                "<h2>Core Skills &amp; Competencies</h2>\n"
                f"<p>{html.escape(' • '.join(skills))}</p>"
            )

        exp_blocks: List[str] = []
        for exp in experiences:
            comp = html.escape(exp.get("company", ""))
            loc = html.escape(exp.get("location", ""))
            for role in exp.get("roles", []):
                r_title = html.escape(role.get("title", ""))
                r_period = html.escape(role.get("period") or exp.get("period", ""))
                heading = " &mdash; ".join([p for p in [comp, loc, r_title] if p])
                if r_period:
                    heading += f" ({r_period})"
                bullets = role.get("bullets") or role.get("data_analyst_bullets") or role.get("python_dev_bullets") or []
                bullets_li = "\n".join(f"  <li>{html.escape(b)}</li>" for b in bullets)
                exp_blocks.append(f"<h3>{heading}</h3>\n<ul>\n{bullets_li}\n</ul>")
        exp_html = "<h2>Professional Experience</h2>\n" + "\n".join(exp_blocks) if exp_blocks else ""

        certs_html = ""
        if certs:
            certs_li = "\n".join(f"  <li>{html.escape(c)}</li>" for c in certs)
            certs_html = f"<h2>Certifications</h2>\n<ul>\n{certs_li}\n</ul>"

        edu_html = ""
        if education:
            edu_items = []
            for edu in education:
                parts = [html.escape(str(edu.get(k, ""))) for k in ("degree", "institution", "period", "score") if edu.get(k)]
                if parts:
                    edu_items.append(f"  <li>{' &mdash; '.join(parts)}</li>")
            if edu_items:
                edu_html = "<h2>Education</h2>\n<ul>\n" + "\n".join(edu_items) + "\n</ul>"

        awards_html = ""
        if awards:
            awards_li = "\n".join(f"  <li>{html.escape(a)}</li>" for a in awards)
            awards_html = f"<h2>Awards &amp; Recognition</h2>\n<ul>\n{awards_li}\n</ul>"

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{name} - Resume ({html.escape(job.title)})</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; line-height: 1.48; max-width: 850px; margin: 36px auto; color: #1e293b; padding: 0 24px; }}
h1 {{ margin-bottom: 4px; text-transform: uppercase; font-size: 24px; text-align: center; letter-spacing: 0.03em; }}
.contact {{ text-align: center; font-size: 13px; color: #475569; margin-bottom: 18px; word-break: break-word; }}
h2 {{ font-size: 14px; border-bottom: 1.5px solid #1e293b; padding-bottom: 3px; margin-top: 18px; margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.04em; }}
h3 {{ font-size: 13.5px; margin: 10px 0 4px 0; color: #0f172a; }}
p, li {{ font-size: 13px; }}
ul {{ margin-top: 4px; padding-left: 20px; }}
li {{ margin-bottom: 3px; }}
.btn-print {{ display: inline-block; background: #4f46e5; color: #fff; border: none; padding: 8px 16px; border-radius: 6px; font-weight: 700; cursor: pointer; margin-bottom: 16px; }}
@media print {{ .no-print {{ display: none; }} body {{ margin: 0; padding: 0; }} }}
</style>
</head>
<body>
<div class="no-print">
  <button class="btn-print" onclick="window.print()">Print / Save as PDF</button>
</div>
<h1>{name}</h1>
<div class="contact">{' | '.join(contact_items)}</div>

<h2>Target Role: {html.escape(job.title)} at {html.escape(job.company)}</h2>

<h2>Professional Summary</h2>
<p>{summary}</p>

{skills_html}
{exp_html}
{certs_html}
{edu_html}
{awards_html}
</body>
</html>"""

    def _render_latex_resume(self, job: JobListing) -> str:
        personal = self.profile.get("personal", {})
        name = _escape_latex(personal.get("name") or "Candidate")
        contact_pieces = [
            _escape_latex(p) for p in [
                personal.get("location"),
                personal.get("phone"),
                personal.get("email"),
                personal.get("linkedin_url"),
                personal.get("github_url"),
            ] if p
        ]
        contact_line = " $|$ ".join(contact_pieces) if contact_pieces else ""
        skills = self._prioritized_skills(job)
        skills_tex = _escape_latex(", ".join(skills))
        summary_tex = _escape_latex(self._summary_text(job, skills))

        exp_tex_blocks: List[str] = []
        for exp in self._experience_entries():
            comp = _escape_latex(exp.get("company", ""))
            loc = _escape_latex(exp.get("location", ""))
            for role in exp.get("roles", []):
                r_title = _escape_latex(role.get("title", ""))
                r_period = _escape_latex(role.get("period") or exp.get("period", ""))
                bullets = role.get("bullets") or role.get("data_analyst_bullets") or role.get("python_dev_bullets") or []
                items_tex = "\n".join(f"        \\resumeItem{{{_escape_latex(b)}}}" for b in bullets)
                exp_tex_blocks.append(
                    f"    \\resumeSubheading\n"
                    f"      {{{comp}}}{{{loc}}}\n"
                    f"      {{{r_title}}}{{{r_period}}}\n"
                    f"      \\resumeItemListStart\n"
                    f"{items_tex}\n"
                    f"      \\resumeItemListEnd"
                )

        exp_section = ""
        if exp_tex_blocks:
            exp_section = (
                "\\section{Professional Experience}\n"
                "  \\resumeSubHeadingListStart\n"
                + "\n".join(exp_tex_blocks)
                + "\n  \\resumeSubHeadingListEnd\n"
            )

        certs = self.profile.get("certifications", [])
        cert_section = ""
        if certs:
            cert_items = "\n".join(f"    \\resumeItem{{{_escape_latex(c)}}}" for c in certs)
            cert_section = (
                "\\section{Certifications}\n"
                "  \\resumeItemListStart\n"
                f"{cert_items}\n"
                "  \\resumeItemListEnd\n"
            )

        edu_entries = personal.get("education", [])
        edu_section = ""
        if edu_entries:
            edu_blocks = []
            for edu in edu_entries:
                deg = _escape_latex(edu.get("degree", ""))
                inst = _escape_latex(edu.get("institution", ""))
                per = _escape_latex(edu.get("period", ""))
                sc = _escape_latex(edu.get("score", ""))
                edu_blocks.append(
                    f"    \\resumeSubheading\n"
                    f"      {{{inst or deg}}}{{{per}}}\n"
                    f"      {{{deg if inst else ''}}}{{{sc}}}"
                )
            edu_section = (
                "\\section{Education}\n"
                "  \\resumeSubHeadingListStart\n"
                + "\n".join(edu_blocks)
                + "\n  \\resumeSubHeadingListEnd\n"
            )

        return f"""\\documentclass[letterpaper,10pt]{{article}}
\\usepackage[empty]{{fullpage}}
\\usepackage{{titlesec}}
\\usepackage{{enumitem}}
\\usepackage[hidelinks]{{hyperref}}
\\usepackage[english]{{babel}}

\\addtolength{{\\oddsidemargin}}{{-0.5in}}
\\addtolength{{\\evensidemargin}}{{-0.5in}}
\\addtolength{{\\textwidth}}{{1.0in}}
\\addtolength{{\\topmargin}}{{-.5in}}
\\addtolength{{\\textheight}}{{1.0in}}

\\raggedbottom
\\raggedright
\\setlength{{\\tabcolsep}}{{0in}}

\\titleformat{{\\section}}{{\\vspace{{-4pt}}\\scshape\\raggedright\\large}}{{}}{{0em}}{{}}[\\titlerule \\vspace{{-5pt}}]
\\newcommand{{\\resumeItem}}[1]{{\\item\\small{{{{#1 \\vspace{{-2pt}}}}}}}}
\\newcommand{{\\resumeSubheading}}[4]{{\\vspace{{-2pt}}\\item\\begin{{tabular*}}{{0.97\\textwidth}}[t]{{l@{{\\extracolsep{{\\fill}}}}r}}\\textbf{{#1}} & #2 \\\\\\textit{{\\small#3}} & \\textit{{\\small #4}} \\\\\\end{{tabular*}}\\vspace{{-5pt}}}}
\\newcommand{{\\resumeSubHeadingListStart}}{{\\begin{{itemize}}[leftmargin=0.15in, label={{}}]}}
\\newcommand{{\\resumeSubHeadingListEnd}}{{\\end{{itemize}}}}
\\newcommand{{\\resumeItemListStart}}{{\\begin{{itemize}}}}
\\newcommand{{\\resumeItemListEnd}}{{\\end{{itemize}}\\vspace{{-5pt}}}}

\\begin{{document}}

\\begin{{center}}
    \\textbf{{\\Huge \\scshape {name}}} \\\\ \\vspace{{3pt}}
    \\small {contact_line}
\\end{{center}}

\\section{{Target Position}}
\\small{{\\textbf{{{_escape_latex(job.title)}}} at \\textbf{{{_escape_latex(job.company)}}} ({_escape_latex(job.id)})}}

\\section{{Professional Summary}}
\\small{{{summary_tex}}}

\\section{{Skills \\& Competencies}}
\\begin{{itemize}}[leftmargin=0.15in, label={{}}]
    \\small{{\\item{{{skills_tex}}}}}
\\end{{itemize}}

{exp_section}
{cert_section}
{edu_section}
\\end{{document}}
"""
