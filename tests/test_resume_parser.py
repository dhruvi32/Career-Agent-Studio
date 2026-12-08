"""
Automated Tests for Multi-Format Resume Parser (.pdf, .docx, .txt, pasted text).
Uses synthetic in-memory fixtures so tests are self-contained and leave zero side effects.
"""
import io
import os
import sys
import unittest
import zipfile
import zlib

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from parsers.resume_parser import extract_profile_from_text, parse_resume_bytes

SAMPLE_RESUME_TEXT = """Jordan Rivera
Austin, TX | jordan.rivera@example.com | +1-512-555-0144
linkedin.com/in/example-profile-test | github.com/example-profile-test

Summary
Senior Full Stack Engineer with 5+ years of experience building cloud-native web applications and APIs.

Technical Skills
Languages: Python, TypeScript, JavaScript, SQL, Go
Frameworks & Cloud: React, Node.js, FastAPI, Docker, Kubernetes, AWS, PostgreSQL, CI/CD

Experience
Senior Software Engineer | CloudScale Labs | Jan 2022 - Present
• Architected microservices in Python and TypeScript serving 2M daily requests with 99.98% uptime.
• Reduced API p95 latency by 42% using Redis caching and PostgreSQL query optimization.

Software Engineer | BrightWeb Inc | Jun 2019 - Dec 2021
• Built React and Node.js customer portals and automated CI/CD deployments on AWS.

Certifications
AWS Certified Solutions Architect
Certified Kubernetes Application Developer

Education
B.S. in Computer Science — University of Texas at Austin | 2015 - 2019 | GPA: 3.85/4.0
"""


def _build_synthetic_docx(text: str) -> bytes:
    paragraphs = "".join(
        f"<w:p><w:r><w:t>{line.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')}</w:t></w:r></w:p>"
        for line in text.splitlines() if line.strip()
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraphs}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>')
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


def _build_synthetic_pdf(lines: list[str], compress: bool = True, use_cmap: bool = False) -> bytes:
    """Builds a valid minimal PDF with optional FlateDecode and ToUnicode CMap."""
    ascii_lines = [
        ln.replace("•", "*").replace("—", "-").replace("–", "-")
        for ln in lines
    ]
    if use_cmap:
        # Map codes 0x01..0x5F to ASCII 0x20..0x7E
        cmap_entries = "\n".join(f"<{i:04X}> <{i + 31:04X}>" for i in range(1, 96))
        cmap_stream = (
            "/CIDInit /ProcSet findresource begin\n"
            "12 dict begin\nbegincmap\n"
            f"95 beginbfchar\n{cmap_entries}\nendbfchar\n"
            "endcmap\n"
        ).encode("latin-1")
        encoded_lines = []
        for ln in ascii_lines:
            hx = "".join(f"{max(1, ord(c) - 31):04X}" for c in ln)
            encoded_lines.append(f"<{hx}> Tj T*")
        content_raw = ("BT /F1 11 Tf 50 750 Td 14 TL\n" + "\n".join(encoded_lines) + "\nET").encode("latin-1")
    else:
        tj_lines = []
        for ln in ascii_lines:
            esc = ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            tj_lines.append(f"[({esc})] TJ T*")
        content_raw = ("BT /F1 11 Tf 50 750 Td 14 TL\n" + "\n".join(tj_lines) + "\nET").encode("cp1252", errors="replace")
        cmap_stream = b""

    streams = [content_raw]
    if cmap_stream:
        streams.append(cmap_stream)

    parts = [b"%PDF-1.4\n"]
    for idx, st in enumerate(streams, 1):
        if compress:
            comp = zlib.compress(st)
            obj = (
                f"{idx} 0 obj\n<< /Length {len(comp)} /Filter /FlateDecode >>\nstream\n".encode("latin-1")
                + comp
                + b"\nendstream\nendobj\n"
            )
        else:
            obj = (
                f"{idx} 0 obj\n<< /Length {len(st)} >>\nstream\n".encode("latin-1")
                + st
                + b"\nendstream\nendobj\n"
            )
        parts.append(obj)
    parts.append(b"%%EOF\n")
    return b"".join(parts)


class TestResumeParser(unittest.TestCase):
    def test_extract_profile_from_pasted_text(self):
        ext = extract_profile_from_text(SAMPLE_RESUME_TEXT)
        self.assertEqual(ext["name"], "Jordan Rivera")
        self.assertEqual(ext["email"], "jordan.rivera@example.com")
        self.assertIn("512-555-0144", ext["phone"])
        self.assertEqual(ext["location"], "Austin, TX")
        self.assertEqual(ext["linkedin_url"], "https://linkedin.com/in/example-profile-test")
        self.assertEqual(ext["github_url"], "https://github.com/example-profile-test")
        self.assertGreaterEqual(ext["total_experience_years"], 5.0)
        self.assertIn("Python", ext["skills"])
        self.assertIn("Kubernetes", ext["skills"])
        self.assertIn("React", ext["skills"])
        self.assertTrue(any("AWS Certified" in c for c in ext["certifications"]))
        self.assertTrue(len(ext["education"]) >= 1)
        self.assertIn("University of Texas at Austin", ext["education"][0]["institution"])
        self.assertEqual(ext["current_role"], "Senior Software Engineer")
        self.assertEqual(ext["current_company"], "CloudScale Labs")
        self.assertTrue(len(ext["highlights"]) >= 2)

    def test_parse_txt_bytes(self):
        res = parse_resume_bytes(SAMPLE_RESUME_TEXT.encode("utf-8"), "jordan_resume.txt")
        self.assertEqual(res["warnings"], [])
        self.assertEqual(res["extracted"]["name"], "Jordan Rivera")
        self.assertIn("TypeScript", res["extracted"]["skills"])

    def test_parse_docx_bytes_and_corrupt_docx(self):
        docx_bytes = _build_synthetic_docx(SAMPLE_RESUME_TEXT)
        res = parse_resume_bytes(docx_bytes, "resume.docx")
        self.assertEqual(res["warnings"], [])
        self.assertEqual(res["extracted"]["name"], "Jordan Rivera")
        self.assertEqual(res["extracted"]["email"], "jordan.rivera@example.com")
        self.assertIn("Docker", res["extracted"]["skills"])

        bad = parse_resume_bytes(b"not-a-zip-file", "broken.docx")
        self.assertTrue(len(bad["warnings"]) > 0)
        self.assertEqual(bad["text"], "")

    def test_parse_pdf_flate_and_tounicode_and_scanned_fallback(self):
        lines = [ln.strip() for ln in SAMPLE_RESUME_TEXT.splitlines() if ln.strip()]

        # 1. Compressed FlateDecode PDF with TJ arrays
        pdf_flate = _build_synthetic_pdf(lines, compress=True, use_cmap=False)
        res1 = parse_resume_bytes(pdf_flate, "resume.pdf")
        self.assertEqual(res1["warnings"], [])
        self.assertEqual(res1["extracted"]["name"], "Jordan Rivera")
        self.assertIn("Python", res1["extracted"]["skills"])

        # 2. Compressed PDF with ToUnicode CMap hex strings
        pdf_cmap = _build_synthetic_pdf(lines, compress=True, use_cmap=True)
        res2 = parse_resume_bytes(pdf_cmap, "cmap_resume.pdf")
        self.assertEqual(res2["warnings"], [])
        self.assertEqual(res2["extracted"]["name"], "Jordan Rivera")
        self.assertIn("PostgreSQL", res2["extracted"]["skills"])

        # 3. Scanned / image-only PDF produces graceful warning
        scanned_pdf = b"%PDF-1.4\n1 0 obj\n<< /Length 10 >>\nstream\n10 10 100 100 re f\nendstream\nendobj\n%%EOF"
        res3 = parse_resume_bytes(scanned_pdf, "scanned.pdf")
        self.assertTrue(len(res3["warnings"]) > 0)
        self.assertIn("paste", res3["warnings"][0].lower())

    def test_empty_input_returns_empty_profile(self):
        ext = extract_profile_from_text("   \n  ")
        self.assertEqual(ext["name"], "")
        self.assertEqual(ext["skills"], [])

    def test_csharp_markdown_and_corrupt_pdf(self):
        md_text = "Sam Lee\nBoston, MA | sam@example.com\nSkills: C#, ASP.NET, SQL, Azure\n"
        res_md = parse_resume_bytes(md_text.encode("utf-8"), "resume.md")
        self.assertEqual(res_md["warnings"], [])
        self.assertIn("C#", res_md["extracted"]["skills"])
        self.assertIn("ASP.NET", res_md["extracted"]["skills"])

        res_bad_pdf = parse_resume_bytes(b"%PDF-1.4\nnot-valid-streams", "bad.pdf")
        self.assertTrue(len(res_bad_pdf["warnings"]) > 0)

    def test_real_world_comma_education_abbrev_experience_and_slash_skills(self):
        text = """Alex Chen
San Francisco, CA | alex@example.com | (415) 555-0192

Skills
Python, CI/CD, UI/UX, React, PostgreSQL

Experience
Senior Product Manager, Acme Technologies (Mar 2021 - Present)
- Launched self-serve analytics dashboard used by 12k teams.

Education
B.S. Computer Science, Stanford University, 2018 - 2022, GPA: 3.9/4.0
B.Tech in Information Technology
NIT Surathkal | 2014 - 2018 | CGPA: 8.7/10
"""
        ext = extract_profile_from_text(text)
        self.assertIn("CI/CD", ext["skills"])
        self.assertIn("UI/UX", ext["skills"])
        self.assertNotIn("CI", ext["skills"])
        self.assertNotIn("UI", ext["skills"])
        self.assertEqual(ext["current_role"], "Senior Product Manager")
        self.assertEqual(ext["current_company"], "Acme Technologies")
        self.assertEqual(ext["education"][0]["degree"], "B.S. Computer Science")
        self.assertEqual(ext["education"][0]["institution"], "Stanford University")
        self.assertEqual(ext["education"][0]["period"], "2018 - 2022")
        self.assertEqual(ext["education"][0]["score"], "GPA: 3.9/4.0")
        self.assertEqual(ext["education"][1]["degree"], "B.Tech in Information Technology")
        self.assertEqual(ext["education"][1]["institution"], "NIT Surathkal")

    def test_two_line_latex_experience_and_header_links(self):
        text = """Sample Candidate
Ahmedabad, Gujarat | candidate@example.com | +1-555-0188
linkedin.com / in / sample-candidate-01 | github.com/sample.dev

Experience
Horizon Analytics    Pune, India
Data Analyst    Jan '22 - Present
- Automated SQL reporting pipelines reducing manual effort by 35%.
"""
        ext = extract_profile_from_text(text)
        self.assertEqual(ext["location"], "Ahmedabad, Gujarat")
        self.assertEqual(ext["linkedin_url"], "https://linkedin.com/in/sample-candidate-01")
        self.assertEqual(ext["github_url"], "https://github.com/sample.dev")
        self.assertEqual(ext["current_company"], "Horizon Analytics")
        self.assertEqual(ext["current_role"], "Data Analyst")
        self.assertGreaterEqual(ext["total_experience_years"], 1.0)
        self.assertEqual(ext["experience"][0]["location"], "Pune, India")
        self.assertEqual(len(ext["experience"][0]["roles"][0]["bullets"]), 1)

    def test_skills_never_mistaken_for_location(self):
        text = """Sample Candidate
candidate@example.com | +1-555-0188

Skills
Languages: Python, HTML, SQL, Power BI, Automation
"""
        ext = extract_profile_from_text(text)
        self.assertEqual(ext["location"], "")

    def test_company_date_line1_role_line2_wrapped_bullets_and_inst_first_edu(self):
        text = """Sample Candidate
candidate@example.com | +1-555-0188

Experience
Acme Limited, Pune    Oct 2021 - Present
Technology Analyst
? Led the migration of 1,000+ automation scripts from a legacy framework
to the Unified Automation Framework.
? Built CI/CD dashboards for release tracking.

Education
State Technical University
B.E. Computer Engineering    2017-2021
"""
        ext = extract_profile_from_text(text)
        self.assertEqual(ext["current_company"], "Acme Limited")
        self.assertEqual(ext["current_role"], "Technology Analyst")
        self.assertEqual(ext["location"], "Pune")
        self.assertEqual(len(ext["highlights"]), 2)
        self.assertIn("Unified Automation Framework.", ext["highlights"][0])
        self.assertEqual(ext["education"][0]["institution"], "State Technical University")
        self.assertEqual(ext["education"][0]["degree"], "B.E. Computer Engineering")


if __name__ == "__main__":
    unittest.main()
