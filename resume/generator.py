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

        contact_items: List[str] = []
        if personal.get("location"):
            contact_items.append(html.escape(str(personal["location"])))
        if personal.get("phone"):
            contact_items.append(html.escape(str(personal["phone"])))
        if personal.get("email"):
            em = html.escape(str(personal["email"]))
            contact_items.append(f'<a href="mailto:{em}">{em}</a>')
        for url_key, label in (("linkedin_url", "LinkedIn"), ("github_url", "GitHub"), ("portfolio_url", "Portfolio")):
            raw_url = str(personal.get(url_key) or "").strip()
            if raw_url:
                safe_url = html.escape(raw_url if raw_url.startswith(("http://", "https://")) else f"https://{raw_url}")
                display = html.escape(raw_url.replace("https://", "").replace("http://", "").rstrip("/"))
                contact_items.append(f'<a href="{safe_url}" target="_blank" rel="noopener">{display or label}</a>')

        skills = self._prioritized_skills(job)
        summary = html.escape(self._summary_text(job, skills))
        experiences = self._experience_entries()
        certs = self.profile.get("certifications", [])
        education = personal.get("education", [])
        awards = self.profile.get("awards", [])

        skills_html = ""
        if skills:
            skills_html = (
                "<h2>Technical Skills &amp; Competencies</h2>\n"
                f"<p class=\"skills-line\"><strong>Core Skills:</strong> {html.escape(', '.join(skills))}</p>"
            )

        exp_blocks: List[str] = []
        for exp in experiences:
            comp = html.escape(str(exp.get("company") or ""))
            loc = html.escape(str(exp.get("location") or ""))
            exp_period = html.escape(str(exp.get("period") or ""))
            roles = exp.get("roles", []) or []
            for idx, role in enumerate(roles):
                r_title = html.escape(str(role.get("title") or ""))
                r_period = html.escape(str(role.get("period") or exp_period))
                bullets = role.get("bullets") or role.get("data_analyst_bullets") or role.get("python_dev_bullets") or []
                bullets_li = "\n".join(f"  <li>{html.escape(str(b))}</li>" for b in bullets)

                header_row = ""
                if idx == 0 and (comp or loc):
                    header_row = (
                        f'<div class="row-between row-primary">'
                        f'<span>{comp}</span>'
                        f'<span>{loc}</span>'
                        f'</div>\n'
                    )
                sub_row = (
                    f'<div class="row-between row-secondary">'
                    f'<span>{r_title}</span>'
                    f'<span>{r_period}</span>'
                    f'</div>'
                )
                bullets_html = f"\n<ul>\n{bullets_li}\n</ul>" if bullets_li else ""
                exp_blocks.append(f'<div class="entry">\n{header_row}{sub_row}{bullets_html}\n</div>')
        exp_html = "<h2>Experience</h2>\n" + "\n".join(exp_blocks) if exp_blocks else ""

        certs_html = ""
        if certs:
            certs_li = "\n".join(f"  <li>{html.escape(str(c))}</li>" for c in certs)
            certs_html = f"<h2>Certifications</h2>\n<ul>\n{certs_li}\n</ul>"

        edu_html = ""
        if education:
            edu_blocks: List[str] = []
            for edu in education:
                deg = html.escape(str(edu.get("degree") or ""))
                inst = html.escape(str(edu.get("institution") or ""))
                per = html.escape(str(edu.get("period") or ""))
                sc = html.escape(str(edu.get("score") or ""))
                if not any((deg, inst, per, sc)):
                    continue
                row1 = (
                    f'<div class="row-between row-primary">'
                    f'<span>{inst or deg}</span>'
                    f'<span>{per}</span>'
                    f'</div>'
                )
                row2 = ""
                if (inst and deg) or sc:
                    row2 = (
                        f'\n<div class="row-between row-secondary">'
                        f'<span>{deg if inst else ""}</span>'
                        f'<span>{sc}</span>'
                        f'</div>'
                    )
                edu_blocks.append(f'<div class="entry">\n{row1}{row2}\n</div>')
            if edu_blocks:
                edu_html = "<h2>Education</h2>\n" + "\n".join(edu_blocks)

        awards_html = ""
        if awards:
            awards_li = "\n".join(f"  <li>{html.escape(str(a))}</li>" for a in awards)
            awards_html = f"<h2>Honors &amp; Awards</h2>\n<ul>\n{awards_li}\n</ul>"

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{name} - Resume ({html.escape(job.title)})</title>
<style>
@page {{ size: letter; margin: 0.45in 0.55in; }}
* {{ box-sizing: border-box; }}
body {{
  font-family: "Times New Roman", Times, Georgia, serif;
  line-height: 1.32;
  max-width: 820px;
  margin: 24px auto;
  color: #111111;
  background: #ffffff;
  padding: 0 28px 32px;
}}
.toolbar {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 10px 14px;
  margin-bottom: 18px;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}}
.toolbar span {{ font-size: 12px; color: #475569; }}
.btn-print {{
  background: #4f46e5;
  color: #ffffff;
  border: none;
  padding: 7px 14px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}}
.btn-print:hover {{ background: #4338ca; }}
h1 {{
  margin: 0 0 3px 0;
  font-size: 24px;
  font-weight: 700;
  text-align: center;
  font-variant: small-caps;
  letter-spacing: 0.04em;
}}
.contact {{
  text-align: center;
  font-size: 11.5px;
  color: #222222;
  margin-bottom: 10px;
  word-break: break-word;
}}
.contact a {{ color: #111111; text-decoration: underline; text-underline-offset: 2px; }}
h2 {{
  font-size: 12.5px;
  font-weight: 700;
  font-variant: small-caps;
  letter-spacing: 0.06em;
  border-bottom: 1px solid #111111;
  padding-bottom: 2px;
  margin: 11px 0 6px 0;
}}
p {{ font-size: 11.5px; margin: 0 0 6px 0; text-align: justify; }}
.skills-line {{ text-align: left; }}
.entry {{ margin-bottom: 7px; page-break-inside: avoid; }}
.row-between {{
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
}}
.row-primary {{ font-size: 12px; font-weight: 700; }}
.row-secondary {{ font-size: 11.5px; font-style: italic; color: #222222; margin-bottom: 2px; }}
ul {{ margin: 2px 0 4px 0; padding-left: 18px; }}
li {{ font-size: 11.3px; margin-bottom: 2px; }}
@media print {{
  .no-print {{ display: none !important; }}
  body {{ margin: 0; padding: 0; max-width: 100%; }}
}}
</style>
</head>
<body>
<div class="toolbar no-print">
  <span>ATS-Approved LaTeX-Style Resume &bull; Tailored for <strong>{html.escape(job.title)}</strong> at <strong>{html.escape(job.company)}</strong></span>
  <button class="btn-print" onclick="window.print()">Download / Save as PDF</button>
</div>
<h1>{name}</h1>
<div class="contact">{' &nbsp;|&nbsp; '.join(contact_items)}</div>

<h2>Summary</h2>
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
