"""
Zero-Dependency Multi-Format Resume Parser & Profile Extractor.
Supports .pdf, .docx, .txt/.md files and raw pasted resume text across macOS, Windows, and Linux.
Uses Python standard library only (zipfile, xml.etree.ElementTree, zlib, re) with optional pdftotext support.
"""
import io
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple


# Broad multi-industry skill bank for automatic extraction
SKILL_TAXONOMY: List[str] = [
    # Programming Languages
    "Python", "JavaScript", "TypeScript", "Java", "C++", "C#", "Go", "Golang", "Rust",
    "Ruby", "PHP", "Swift", "Kotlin", "Scala", "R", "SQL", "Bash", "Shell", "HTML", "CSS",
    # Web & App Frameworks
    "React", "Next.js", "Angular", "Vue.js", "Node.js", "Express", "Django", "Flask",
    "FastAPI", "Spring Boot", "ASP.NET", "GraphQL", "REST API", "gRPC", "Tailwind CSS",
    # Data, Analytics & BI
    "Pandas", "NumPy", "Scikit-learn", "PyTorch", "TensorFlow", "Keras", "Spark", "PySpark",
    "Airflow", "dbt", "Snowflake", "BigQuery", "Redshift", "Databricks", "Kafka",
    "Power BI", "Tableau", "Looker", "Excel", "DAX", "Power Query", "ETL", "Data Modeling",
    "Data Visualization", "Statistical Analysis", "A/B Testing", "Machine Learning", "Deep Learning",
    "NLP", "LLM", "Generative AI", "Prompt Engineering", "RAG", "LangChain",
    # Databases
    "PostgreSQL", "MySQL", "SQLite", "MongoDB", "Redis", "Oracle", "SQL Server", "DynamoDB",
    "Elasticsearch", "Cassandra",
    # Cloud & DevOps
    "AWS", "Azure", "GCP", "Google Cloud", "Docker", "Kubernetes", "Terraform", "Ansible",
    "Jenkins", "GitHub Actions", "CI/CD", "Linux", "Git", "GitHub", "GitLab", "Nginx",
    "Microservices", "Serverless", "Lambda", "S3", "EC2",
    # Testing, Enterprise & Product
    "Selenium", "Playwright", "Cypress", "Pytest", "JUnit", "Jira", "ServiceNow", "Confluence",
    "Agile", "Scrum", "Kanban", "Product Management", "Roadmapping", "User Research", "Figma",
    "UI/UX", "Wireframing", "CRM", "Salesforce", "SAP", "Financial Modeling", "Risk Analysis",
    "Stakeholder Management", "Root Cause Analysis", "KPI", "SLA", "Data Governance",
]

# Lowercase lookup map preserving canonical casing
_CANONICAL_SKILLS: Dict[str, str] = {s.lower(): s for s in SKILL_TAXONOMY}
# Aliases
_SKILL_ALIASES: Dict[str, str] = {
    "rest apis": "REST API",
    "restful apis": "REST API",
    "postgres": "PostgreSQL",
    "ms excel": "Excel",
    "advanced excel": "Excel",
    "microsoft power bi": "Power BI",
    "powerbi": "Power BI",
    "k8s": "Kubernetes",
    "nodejs": "Node.js",
    "node": "Node.js",
    "reactjs": "React",
    "nextjs": "Next.js",
    "vuejs": "Vue.js",
    "genai": "Generative AI",
    "gen ai": "Generative AI",
    "ci cd": "CI/CD",
    "github copilot": "GitHub Copilot",
}

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

SECTION_HEADERS = {
    "summary": {"summary", "professional summary", "profile", "about", "about me", "objective", "career objective"},
    "skills": {"skills", "technical skills", "core competencies", "competencies", "technologies", "tech stack", "tools & technologies", "areas of expertise"},
    "experience": {"experience", "work experience", "professional experience", "employment history", "work history", "career history"},
    "education": {
        "education", "academic background", "academics", "qualifications",
        "academic qualifications", "educational qualifications", "educational background",
        "education & certifications", "academic profile",
    },
    "certifications": {"certifications", "licenses & certifications", "certificates", "credentials", "licenses"},
    "projects": {"projects", "key projects", "personal projects", "academic projects"},
    "awards": {"awards", "honors", "achievements", "recognition", "awards & achievements"},
}


def _decode_text_bytes(raw_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "utf-16", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _extract_docx_bytes(raw_bytes: bytes) -> Tuple[str, List[str]]:
    warnings: List[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            xml_names = [
                n for n in zf.namelist()
                if n == "word/document.xml"
                or re.match(r"word/(header|footer)\d*\.xml$", n)
            ]
            if "word/document.xml" not in xml_names:
                return "", ["Invalid DOCX archive: word/document.xml not found."]

            # Order headers first, then document body, then footers
            ordered = (
                sorted(n for n in xml_names if "header" in n)
                + ["word/document.xml"]
                + sorted(n for n in xml_names if "footer" in n)
            )
            lines: List[str] = []
            for name in ordered:
                xml_data = zf.read(name)
                root = ET.fromstring(xml_data)
                for p in root.iter():
                    if p.tag.endswith("}p"):
                        chunks: List[str] = []
                        for node in p.iter():
                            if node.tag.endswith("}t") and node.text:
                                chunks.append(node.text)
                            elif node.tag.endswith("}tab"):
                                chunks.append(" ")
                            elif node.tag.endswith("}br"):
                                chunks.append("\n")
                        para = "".join(chunks).strip()
                        if para:
                            lines.append(para)
            text = "\n".join(lines)
            if not text.strip():
                warnings.append("DOCX file contained no readable text.")
            return text, warnings
    except zipfile.BadZipFile:
        return "", ["Uploaded .docx file appears corrupted or is not a valid Word document."]
    except Exception as exc:
        return "", [f"DOCX parsing failed: {exc}"]


def _parse_tounicode_cmap(stream_text: str) -> Dict[int, str]:
    """Parses PDF ToUnicode CMap tables (beginbfchar / beginbfrange) into code->unicode dict."""
    cmap: Dict[int, str] = {}

    def _hex_to_str(hx: str) -> str:
        hx = hx.strip()
        if len(hx) % 2 == 1:
            hx = "0" + hx
        try:
            raw = bytes.fromhex(hx)
            if len(raw) >= 2 and len(raw) % 2 == 0:
                return raw.decode("utf-16-be", errors="ignore")
            return raw.decode("latin-1", errors="ignore")
        except Exception:
            return ""

    for block in re.findall(r"beginbfchar(.*?)endbfchar", stream_text, re.S):
        for src_hex, dst_hex in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            try:
                cmap[int(src_hex, 16)] = _hex_to_str(dst_hex)
            except Exception:
                pass

    for block in re.findall(r"beginbfrange(.*?)endbfrange", stream_text, re.S):
        for line in block.splitlines():
            line = line.strip()
            m = re.match(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", line)
            if m:
                start_code = int(m.group(1), 16)
                end_code = int(m.group(2), 16)
                dst_start = int(m.group(3), 16)
                if end_code - start_code <= 512:
                    for offset in range(end_code - start_code + 1):
                        cmap[start_code + offset] = chr(dst_start + offset)
                continue
            m_arr = re.match(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", line)
            if m_arr:
                start_code = int(m_arr.group(1), 16)
                targets = re.findall(r"<([0-9A-Fa-f]+)>", m_arr.group(3))
                for offset, hx in enumerate(targets):
                    cmap[start_code + offset] = _hex_to_str(hx)

    return cmap


def _decode_pdf_literal(raw: bytes) -> str:
    """Decodes a PDF literal string inside (...) handling escapes and octal codes."""
    out = bytearray()
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == 0x5C and i + 1 < n:  # backslash
            nxt = raw[i + 1]
            escapes = {
                ord("n"): 10,
                ord("r"): 13,
                ord("t"): 9,
                ord("b"): 8,
                ord("f"): 12,
                ord("("): ord("("),
                ord(")"): ord(")"),
                ord("\\"): ord("\\"),
            }
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
            elif nxt in (10, 13):  # line continuation
                i += 2
                if nxt == 13 and i < n and raw[i] == 10:
                    i += 1
            elif ord("0") <= nxt <= ord("7"):
                oct_digits = bytes([nxt])
                j = i + 2
                while j < min(i + 4, n) and ord("0") <= raw[j] <= ord("7"):
                    oct_digits += bytes([raw[j]])
                    j += 1
                out.append(int(oct_digits, 8) & 0xFF)
                i = j
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1

    if out.startswith(b"\xfe\xff"):
        return out[2:].decode("utf-16-be", errors="ignore")
    if out.startswith(b"\xff\xfe"):
        return out[2:].decode("utf-16-le", errors="ignore")
    try:
        return out.decode("utf-8")
    except UnicodeDecodeError:
        return out.decode("cp1252", errors="ignore")


def _decode_pdf_hex(hex_str: str, cmap: Dict[int, str]) -> str:
    hex_clean = re.sub(r"\s+", "", hex_str)
    if not hex_clean:
        return ""
    if len(hex_clean) % 2 == 1:
        hex_clean += "0"
    if cmap:
        # Try 2-byte codes first if keys > 255 exist, else 1-byte
        step = 4 if any(k > 255 for k in cmap) and len(hex_clean) % 4 == 0 else 2
        chars: List[str] = []
        for idx in range(0, len(hex_clean), step):
            code = int(hex_clean[idx:idx + step], 16)
            if code in cmap:
                chars.append(cmap[code])
            elif step == 4:
                # Fallback byte-by-byte
                for sub in (hex_clean[idx:idx + 2], hex_clean[idx + 2:idx + 4]):
                    c = int(sub, 16)
                    chars.append(cmap.get(c, chr(c) if 32 <= c < 127 else ""))
            else:
                chars.append(chr(code) if 32 <= code < 127 else "")
        return "".join(chars)

    try:
        raw = bytes.fromhex(hex_clean)
        if raw.startswith(b"\xfe\xff"):
            return raw[2:].decode("utf-16-be", errors="ignore")
        if b"\x00" in raw and len(raw) % 2 == 0:
            return raw.decode("utf-16-be", errors="ignore")
        return raw.decode("cp1252", errors="ignore")
    except Exception:
        return ""


def _extract_pdf_text_from_content_stream(stream_bytes: bytes, cmap: Dict[int, str]) -> str:
    """Extracts readable text lines from a PDF content stream (BT ... ET)."""
    # Quick check: does it contain PDF text operators?
    if b"BT" not in stream_bytes and b"Tj" not in stream_bytes and b"TJ" not in stream_bytes:
        return ""

    out_lines: List[str] = []
    current_line: List[str] = []

    def _flush_line():
        joined = "".join(current_line).strip()
        if joined:
            out_lines.append(joined)
        current_line.clear()

    n = len(stream_bytes)
    i = 0
    in_bt = False

    while i < n:
        ch = stream_bytes[i:i + 1]
        if ch in b" \t\r\n\x00\x0c":
            i += 1
            continue

        # Literal string (...)
        if ch == b"(":
            depth = 1
            j = i + 1
            buf = bytearray()
            while j < n and depth > 0:
                b = stream_bytes[j]
                if b == 0x5C and j + 1 < n:
                    buf.append(b)
                    buf.append(stream_bytes[j + 1])
                    j += 2
                    continue
                if b == ord("("):
                    depth += 1
                    buf.append(b)
                elif b == ord(")"):
                    depth -= 1
                    if depth > 0:
                        buf.append(b)
                else:
                    buf.append(b)
                j += 1
            if in_bt:
                txt = _decode_pdf_literal(bytes(buf))
                if txt:
                    current_line.append(txt)
            i = j
            continue

        # Hex string <...> (not dictionary <<...>>)
        if ch == b"<":
            if i + 1 < n and stream_bytes[i + 1:i + 2] == b"<":
                i += 2
                continue
            end = stream_bytes.find(b">", i + 1)
            if end != -1:
                if in_bt:
                    hex_content = stream_bytes[i + 1:end].decode("ascii", errors="ignore")
                    txt = _decode_pdf_hex(hex_content, cmap)
                    if txt:
                        current_line.append(txt)
                i = end + 1
                continue

        # Array [...] for TJ
        if ch == b"[":
            j = i + 1
            while j < n:
                sub = stream_bytes[j:j + 1]
                if sub == b"]":
                    j += 1
                    break
                if sub == b"(":
                    depth = 1
                    k = j + 1
                    buf = bytearray()
                    while k < n and depth > 0:
                        b = stream_bytes[k]
                        if b == 0x5C and k + 1 < n:
                            buf.append(b)
                            buf.append(stream_bytes[k + 1])
                            k += 2
                            continue
                        if b == ord("("):
                            depth += 1
                            buf.append(b)
                        elif b == ord(")"):
                            depth -= 1
                            if depth > 0:
                                buf.append(b)
                        else:
                            buf.append(b)
                        k += 1
                    if in_bt:
                        txt = _decode_pdf_literal(bytes(buf))
                        if txt:
                            current_line.append(txt)
                    j = k
                    continue
                if sub == b"<":
                    end = stream_bytes.find(b">", j + 1)
                    if end != -1:
                        if in_bt:
                            hex_content = stream_bytes[j + 1:end].decode("ascii", errors="ignore")
                            txt = _decode_pdf_hex(hex_content, cmap)
                            if txt:
                                current_line.append(txt)
                        j = end + 1
                        continue
                # Kerning adjustment number inside TJ: large negative number indicates word space
                if sub in b"-0123456789.":
                    k = j + 1
                    while k < n and stream_bytes[k:k + 1] in b"0123456789.":
                        k += 1
                    try:
                        val = float(stream_bytes[j:k].decode("ascii"))
                        if in_bt and val <= -120 and current_line and not current_line[-1].endswith(" "):
                            current_line.append(" ")
                    except Exception:
                        pass
                    j = k
                    continue
                j += 1
            i = j
            continue

        # PDF operators / tokens
        if ch.isalpha() or ch in b"'\"*":
            j = i + 1
            while j < n and (stream_bytes[j:j + 1].isalnum() or stream_bytes[j:j + 1] in b"*_'\""):
                j += 1
            tok = stream_bytes[i:j].decode("ascii", errors="ignore")
            if tok == "BT":
                in_bt = True
            elif tok == "ET":
                _flush_line()
                in_bt = False
            elif in_bt and tok in ("T*", "Td", "TD", "Tm", "'", "\""):
                # Line / cursor move operators
                if tok in ("T*", "'", "\""):
                    _flush_line()
                else:
                    # Td/TD/Tm often move vertically or start new word groups; insert space or newline
                    if current_line and not current_line[-1].endswith((" ", "\n")):
                        current_line.append("\n")
            i = j
            continue

        i += 1

    _flush_line()
    return "\n".join(out_lines)


def _extract_pdf_pure_python(raw_bytes: bytes) -> Tuple[str, List[str]]:
    warnings: List[str] = []
    if b"/Encrypt" in raw_bytes and b"/EncryptMetadata" not in raw_bytes:
        # Still attempt if user password is empty, else report encrypted
        pass

    decompressed_streams: List[bytes] = []
    global_cmap: Dict[int, str] = {}

    for match in re.finditer(rb"stream(?:\r\n|\n|\r)(.*?)(?:\r\n|\n|\r)?endstream", raw_bytes, re.S):
        body = match.group(1)
        # Check preceding object dictionary for /FlateDecode
        header_slice = raw_bytes[max(0, match.start() - 350):match.start()]
        is_flate = b"/FlateDecode" in header_slice or b"/Fl" in header_slice
        data = body
        if is_flate:
            decompressed = None
            for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS, zlib.MAX_WBITS + 32):
                try:
                    decompressed = zlib.decompress(body.strip(b"\r\n"), wbits)
                    break
                except Exception:
                    continue
            if decompressed is None:
                try:
                    decompressed = zlib.decompress(body)
                except Exception:
                    continue
            data = decompressed
        else:
            # Try zlib anyway if magic bytes match
            if body.startswith((b"\x78\x9c", b"\x78\x01", b"\x78\xda")):
                try:
                    data = zlib.decompress(body)
                except Exception:
                    pass

        if b"beginbfchar" in data or b"beginbfrange" in data:
            cmap_text = data.decode("latin-1", errors="ignore")
            global_cmap.update(_parse_tounicode_cmap(cmap_text))
        else:
            decompressed_streams.append(data)

    extracted_parts: List[str] = []
    for st in decompressed_streams:
        txt = _extract_pdf_text_from_content_stream(st, global_cmap)
        if txt.strip():
            extracted_parts.append(txt)

    full_text = "\n".join(extracted_parts)
    # Clean excessive blank lines while keeping structure
    full_text = re.sub(r"\n{3,}", "\n\n", full_text).strip()

    printable_chars = sum(1 for c in full_text if c.isalnum())
    if printable_chars < 25:
        if b"/Encrypt" in raw_bytes:
            warnings.append("This PDF appears to be password-protected/encrypted. Please upload an unlocked PDF, .docx, .txt, or paste your resume text.")
        else:
            warnings.append("Could not extract selectable text from this PDF (it may be scanned/image-based). Please paste your resume text or upload a .docx / .txt file.")
        return "", warnings

    return full_text, warnings


def _extract_pdf_uris(raw_bytes: bytes) -> List[str]:
    """Extracts embedded hyperlink URIs (LinkedIn, GitHub, mailto) from raw and compressed PDF streams."""
    blobs = [raw_bytes]
    for match in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]+endstream", raw_bytes, re.DOTALL):
        try:
            blobs.append(zlib.decompress(match.group(1)))
        except Exception:
            pass

    uris: List[str] = []
    seen = set()
    for blob in blobs:
        for match in re.finditer(rb"/URI\s*\(([^)]{4,300})\)", blob):
            uri = match.group(1).decode("latin-1", errors="ignore").strip()
            uri = uri.replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\")
            low = uri.lower()
            if any(k in low for k in ("linkedin.com/in/", "github.com/", "mailto:")):
                cleaned = uri.replace("mailto:", "") if low.startswith("mailto:") else uri
                if cleaned not in seen:
                    seen.add(cleaned)
                    uris.append(cleaned)
    return uris


def _extract_pdf_bytes(raw_bytes: bytes) -> Tuple[str, List[str]]:
    uris = _extract_pdf_uris(raw_bytes)
    uri_suffix = ("\n" + " | ".join(uris)) if uris else ""

    # 1. Try system pdftotext if available (macOS Homebrew / Linux / Windows Poppler)
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        try:
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                tf.write(raw_bytes)
                tmp_path = tf.name
            try:
                proc = subprocess.run(
                    [pdftotext, "-layout", tmp_path, "-"],
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
                if proc.returncode == 0:
                    text = _decode_text_bytes(proc.stdout).strip()
                    if sum(1 for c in text if c.isalnum()) >= 25:
                        return text + uri_suffix, []
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
        except Exception:
            pass

    # 2. Pure-Python fallback (works everywhere with zero dependencies)
    text, warnings = _extract_pdf_pure_python(raw_bytes)
    if text and uri_suffix:
        text = text + uri_suffix
    return text, warnings


def parse_resume_bytes(raw_bytes: bytes, filename: str = "resume.txt") -> Dict[str, Any]:
    """Parses raw file bytes (.pdf, .docx, .txt, .md) into text and structured profile fields."""
    ext = os.path.splitext(filename.lower())[1]
    warnings: List[str] = []

    if ext == ".docx":
        text, warnings = _extract_docx_bytes(raw_bytes)
    elif ext == ".pdf":
        text, warnings = _extract_pdf_bytes(raw_bytes)
    elif ext in (".txt", ".md", ".rtf", ""):
        text = _decode_text_bytes(raw_bytes)
    elif ext == ".doc":
        warnings.append("Legacy .doc binary format is not supported directly. Please save as .docx, .pdf, or .txt, or paste your resume text.")
        text = ""
    else:
        # Attempt plain text decode as fallback
        text = _decode_text_bytes(raw_bytes)

    extracted = extract_profile_from_text(text) if text.strip() else _empty_extracted_profile()
    return {
        "text": text,
        "extracted": extracted,
        "warnings": warnings,
    }


def parse_resume_file(filepath: str) -> Dict[str, Any]:
    with open(filepath, "rb") as f:
        return parse_resume_bytes(f.read(), os.path.basename(filepath))


def _empty_extracted_profile() -> Dict[str, Any]:
    return {
        "name": "",
        "email": "",
        "phone": "",
        "location": "",
        "linkedin_url": "",
        "github_url": "",
        "portfolio_url": "",
        "total_experience_years": 0,
        "current_role": "",
        "current_company": "",
        "summary": "",
        "skills": [],
        "certifications": [],
        "experience": [],
        "education": [],
        "highlights": [],
        "suggested_roles": [],
    }


def _split_sections(lines: List[str]) -> Dict[str, List[str]]:
    sections: Dict[str, List[str]] = {"header": []}
    current = "header"

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        norm = re.sub(r"[:|\-_=]+$", "", line).strip().lower()
        norm = re.sub(r"\s+", " ", norm)
        matched_sec = None
        if len(norm) <= 45:
            for sec_name, aliases in SECTION_HEADERS.items():
                if norm in aliases:
                    matched_sec = sec_name
                    break
        if matched_sec:
            current = matched_sec
            sections.setdefault(current, [])
        else:
            sections.setdefault(current, []).append(line)
    return sections


def _parse_date_token(token: str) -> Optional[datetime]:
    tok = token.strip().lower().replace("’", "'")
    if tok in ("present", "current", "now", "till date", "today", "ongoing"):
        return datetime.now()
    m_my = re.match(r"([a-z]+)\.?\s+'?(\d{2,4})", tok)
    if m_my and m_my.group(1) in MONTH_MAP:
        yr = int(m_my.group(2))
        if yr < 100:
            yr += 2000 if yr <= 50 else 1900
        return datetime(yr, MONTH_MAP[m_my.group(1)], 1)
    m_slash = re.match(r"(\d{1,2})/(\d{2,4})", tok)
    if m_slash:
        mo = max(1, min(12, int(m_slash.group(1))))
        yr = int(m_slash.group(2))
        if yr < 100:
            yr += 2000 if yr <= 50 else 1900
        return datetime(yr, mo, 1)
    m_yr = re.match(r"^((?:19|20)\d{2})$", tok)
    if m_yr:
        return datetime(int(m_yr.group(1)), 6, 1)
    return None


def _estimate_experience_years(text: str, exp_lines: List[str]) -> float:
    # 1. Explicit mention like "4+ years of experience" or "5.5 yrs experience"
    m_exp = re.search(
        r"\b(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:[a-z]+\s+){0,3}experience\b",
        text,
        re.IGNORECASE,
    )
    if m_exp:
        try:
            val = float(m_exp.group(1))
            if 0 < val <= 45:
                return round(val, 1)
        except Exception:
            pass

    # 2. Sum / span date ranges inside experience section
    range_pat = re.compile(
        r"((?:[A-Za-z]{3,9}\.?\s+'?\d{2,4}|\d{1,2}/\d{2,4}|(?:19|20)\d{2}))"
        r"\s*(?:-|–|—|to)\s*"
        r"((?:[A-Za-z]{3,9}\.?\s+'?\d{2,4}|\d{1,2}/\d{2,4}|(?:19|20)\d{2}|Present|Current|Now|Till\s*Date|Ongoing))",
        re.IGNORECASE,
    )
    search_blob = "\n".join(exp_lines) if exp_lines else text
    spans: List[Tuple[datetime, datetime]] = []
    for m in range_pat.finditer(search_blob):
        d1 = _parse_date_token(m.group(1))
        d2 = _parse_date_token(m.group(2))
        if d1 and d2 and d2 >= d1:
            spans.append((d1, d2))

    if spans:
        earliest = min(s[0] for s in spans)
        latest = max(s[1] for s in spans)
        months = (latest.year - earliest.year) * 12 + (latest.month - earliest.month)
        years = max(0.5, round(months / 12.0, 1))
        if years <= 45:
            return years
    return 0.0


def _extract_skills(text: str, skill_lines: List[str]) -> List[str]:
    found: List[str] = []
    seen_lower = set()

    def _add(skill_label: str):
        clean = skill_label.strip(" •-*|\t")
        if not clean or len(clean) > 45:
            return
        key = clean.lower()
        canonical = _CANONICAL_SKILLS.get(key) or _SKILL_ALIASES.get(key) or clean
        canon_key = canonical.lower()
        if canon_key not in seen_lower:
            seen_lower.add(canon_key)
            found.append(canonical)

    # 1. Explicit skills section items (supports "Category: item1, item2, item3")
    for line in skill_lines:
        body = line.split(":", 1)[1] if ":" in line else line
        parts = re.split(r"[,|•;]+|\s+/\s+", body)
        for p in parts:
            p_clean = p.strip()
            if p_clean and len(p_clean.split()) <= 5:
                _add(p_clean)

    # 2. Scan entire resume text against taxonomy
    text_lower = text.lower()
    for term_lower, canonical in {**_CANONICAL_SKILLS, **_SKILL_ALIASES}.items():
        if term_lower in seen_lower or canonical.lower() in seen_lower:
            continue
        if term_lower == "r":
            if re.search(r"(?:^|[,|\s/])R(?:[,|\s/]|$)", text):
                _add(canonical)
            continue
        if term_lower == "go":
            if re.search(r"\b(?:Golang|Go)\b", text) and re.search(r"\b(?:programming|backend|developer|engineer|skills|python|java)\b", text_lower):
                _add("Go")
            continue
        pat = r"(?<![A-Za-z0-9])" + re.escape(term_lower) + r"(?![A-Za-z0-9])"
        if re.search(pat, text_lower):
            _add(canonical)

    return found[:35]


def _extract_certifications(text: str, cert_lines: List[str]) -> List[str]:
    certs: List[str] = []
    seen = set()

    for line in cert_lines:
        cleaned = re.sub(r"^[•\-*\d.)\s]+", "", line).strip()
        if cleaned and len(cleaned) >= 4:
            for part in re.split(r"\s*\|\s*", cleaned):
                p = part.strip()
                if p and p.lower() not in seen:
                    seen.add(p.lower())
                    certs.append(p)

    # Also catch inline certification lines across text
    cert_patterns = [
        r"(?:AWS|Amazon Web Services)\s+Certified[^\n,;•|]{0,50}",
        r"(?:Microsoft|Azure)\s+Certified[^\n,;•|]{0,50}",
        r"(?:Google Cloud|GCP)\s+Certified[^\n,;•|]{0,50}",
        r"IBM\s+(?:Data Analyst|Data Science|AI)[^\n,;•|]{0,45}",
        r"(?:PMP|CAPM|CISSP|CKA|CKAD|CFA|CPA|Scrum Master|CSM)\b[^\n,;•|]{0,30}",
    ]
    for pat in cert_patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            val = m.group(0).strip(" .-|")
            if val.lower() not in seen:
                seen.add(val.lower())
                certs.append(val)

    return certs[:15]


def _extract_education(edu_lines: List[str], full_text: str) -> List[Dict[str, str]]:
    entries: List[Dict[str, str]] = []
    source_lines = edu_lines if edu_lines else []

    if not source_lines:
        # Fallback: scan full text for degree lines and include the adjacent line (often institution)
        all_lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
        for idx, line in enumerate(all_lines):
            if re.search(r"\b(B\.?S\.?|B\.?E\.?|B\.?Tech|M\.?S\.?|M\.?Tech|MBA|Ph\.?D|Bachelor|Master|University|College|Institute)\b", line, re.IGNORECASE):
                source_lines.append(line)
                if idx + 1 < len(all_lines):
                    source_lines.append(all_lines[idx + 1])

    degree_pat = re.compile(
        r"\b(B\.?\s?E\.?|B\.?\s?Tech|B\.?\s?S\.?|B\.?\s?A\.?|M\.?\s?S\.?|M\.?\s?Tech|M\.?\s?B\.?\s?A\.?|MBA|Ph\.?\s?D\.?|Bachelor(?:'s)?|Master(?:'s)?|Associate|Diploma)\b",
        re.IGNORECASE,
    )
    inst_pat = re.compile(
        r"([A-Za-z0-9&.'\- ]+(?:University|Institute|College|School|Academy|Polytechnic)(?:\s+(?:of|at|in)\s+[A-Za-z0-9&.'\- ]+)?|"
        r"\b(?:IIT|NIT|IIIT|BITS|MIT|UCLA|UC\s+[A-Za-z]+|NYU|USC|CMU|ETH|NUS|NTU)\b[A-Za-z0-9&.'\- ]*)",
        re.IGNORECASE,
    )
    period_pat = re.compile(r"((?:19|20)\d{2}\s*(?:-|–|—|to)\s*(?:(?:19|20)\d{2}|Present)|(?:19|20)\d{2})", re.IGNORECASE)
    score_pat = re.compile(r"((?:CGPA|GPA|Grade|Percentage)\s*[:\-]?\s*\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?%?)", re.IGNORECASE)

    i = 0
    while i < len(source_lines):
        line = re.sub(r"^[•\-*\s]+", "", source_lines[i]).strip()
        if not line:
            i += 1
            continue

        # Combine current line with next line if degree and institution are split across lines (either order)
        combined = line
        consumed_next = False
        if i + 1 < len(source_lines):
            nxt = re.sub(r"^[•\-*\s]+", "", source_lines[i + 1]).strip()
            if degree_pat.search(line) and not inst_pat.search(line) and not degree_pat.search(nxt) and (inst_pat.search(nxt) or period_pat.search(nxt) or "|" in nxt or (len(nxt) <= 75 and not nxt.endswith("."))):
                combined = f"{line} | {nxt}"
                consumed_next = True
            elif inst_pat.search(line) and not degree_pat.search(line) and degree_pat.search(nxt):
                combined = f"{line} | {nxt}"
                consumed_next = True

        m_deg = degree_pat.search(combined)
        m_inst = inst_pat.search(combined)
        if m_deg or m_inst:
            period_m = period_pat.search(combined)
            score_m = score_pat.search(combined)
            period_str = period_m.group(1).strip() if period_m else ""
            score_str = score_m.group(1).strip() if score_m else ""

            cleaned_body = combined
            if period_m:
                cleaned_body = cleaned_body.replace(period_m.group(0), " ")
            if score_m:
                cleaned_body = cleaned_body.replace(score_m.group(0), " ")

            segments = [
                re.sub(r"\s+", " ", seg).strip(" ,.-|—–")
                for seg in re.split(r"\s*(?:\||—|–|,| - )\s*", cleaned_body)
                if seg.strip(" ,.-|—–")
            ]

            deg_parts: List[str] = []
            inst_parts: List[str] = []
            for seg in segments:
                seg_has_deg = bool(degree_pat.search(seg))
                seg_has_inst = bool(inst_pat.search(seg))
                if seg_has_deg and seg_has_inst:
                    # Single segment contains both (e.g. "B.S. CS from Stanford University")
                    m_si = inst_pat.search(seg)
                    inst_piece = m_si.group(1).strip(" ,.-|—–")
                    deg_piece = re.sub(r"\s+", " ", seg.replace(m_si.group(0), " ")).strip(" ,.-|—–")
                    if inst_piece:
                        inst_parts.append(inst_piece)
                    if deg_piece:
                        deg_parts.append(deg_piece)
                elif seg_has_deg:
                    deg_parts.append(seg)
                elif seg_has_inst or (consumed_next and not deg_parts == []):
                    inst_parts.append(seg)
                elif not deg_parts and m_deg:
                    deg_parts.append(seg)
                else:
                    inst_parts.append(seg)

            deg_str = " ".join(deg_parts).strip(" ,.-|—–")
            inst_str = " ".join(inst_parts).strip(" ,.-|—–")
            if not deg_str and m_deg:
                deg_str = m_deg.group(0)
            if not inst_str and m_inst and m_inst.group(1).strip(" ,.-|—–") != deg_str:
                inst_str = m_inst.group(1).strip(" ,.-|—–")

            entries.append({
                "degree": deg_str or "Degree",
                "institution": inst_str,
                "period": period_str,
                "score": score_str,
            })
            i += 2 if consumed_next else 1
        else:
            i += 1

    return entries[:5]


def _extract_experience(exp_lines: List[str]) -> List[Dict[str, Any]]:
    """Parses work experience lines into structured company/role/bullet objects."""
    if not exp_lines:
        return []

    date_pat = re.compile(
        r"((?:[A-Za-z]{3,9}\.?\s+'?\d{2,4}|\d{1,2}/\d{2,4}|(?:19|20)\d{2})\s*(?:-|–|—|to)\s*"
        r"(?:[A-Za-z]{3,9}\.?\s+'?\d{2,4}|\d{1,2}/\d{2,4}|(?:19|20)\d{2}|Present|Current|Now|Till\s*Date|Ongoing))",
        re.IGNORECASE,
    )

    experiences: List[Dict[str, Any]] = []
    current_entry: Optional[Dict[str, Any]] = None
    pending_header: str = ""

    def _split_company_location(text_line: str) -> Tuple[str, str]:
        # Handle wide-space separated columns from PDF layout (e.g. "Acme Corp    London, UK")
        cols = [c.strip() for c in re.split(r"\s{3,}", text_line) if c.strip()]
        if len(cols) >= 2:
            return cols[0], cols[1]
        return text_line.strip(), ""

    for line in exp_lines:
        is_bullet = line.startswith(("•", "-", "*", "–", "▪", "◦", "●")) or bool(re.match(r"^\?\s+", line))
        clean = re.sub(r"^(?:[•\-*–▪◦●]+|\?\s+)", "", line).strip()
        if is_bullet:
            clean = re.sub(r"\s+", " ", clean)
        if not clean:
            continue

        date_m = date_pat.search(clean)
        has_sep = "|" in clean or "—" in clean or " at " in clean.lower()
        if not is_bullet and (date_m or has_sep) and len(clean) < 140:
            period_str = date_m.group(1).strip() if date_m else ""
            header_body = clean.replace(date_m.group(0), "").strip(" |,—–-()") if date_m else clean

            role_title = ""
            company = ""
            location = ""
            if " at " in header_body.lower():
                parts = re.split(r"\s+at\s+", header_body, maxsplit=1, flags=re.IGNORECASE)
                role_title, company = parts[0].strip(), parts[1].strip()
            elif "|" in header_body:
                parts = [p.strip() for p in header_body.split("|") if p.strip()]
                if len(parts) >= 2:
                    role_title, company = parts[0], parts[1]
                else:
                    role_title = parts[0] if parts else header_body
            elif "—" in header_body or " - " in header_body:
                parts = [p.strip() for p in re.split(r"\s*[—\-]\s*", header_body, maxsplit=1) if p.strip()]
                if len(parts) >= 2:
                    role_title, company = parts[0], parts[1]
                else:
                    role_title = parts[0] if parts else header_body
            elif ", " in header_body:
                parts = [p.strip() for p in header_body.split(",", 1) if p.strip()]
                if len(parts) == 2:
                    if re.search(r"\b(Limited|Ltd|Inc|Corp|LLC|Pvt|Solutions|Systems|Technologies|Labs)\b", parts[0], re.IGNORECASE) or re.match(
                        r"^(?:[A-Z]{2}|USA|UK|India|Remote|Pune|Bengaluru|Bangalore|Mumbai|Hyderabad|Chennai|Delhi|Ahmedabad|London|New York|San Francisco|Austin|Seattle|Toronto|Berlin|Singapore)$",
                        parts[1],
                        re.IGNORECASE,
                    ):
                        company, location = parts[0], parts[1]
                    else:
                        role_title, company = parts[0], parts[1]
                else:
                    role_title = header_body
            else:
                role_title = header_body

            # Pair with a pending 2-line header (e.g. Line 1: "Company   City", Line 2: "Role   Dates")
            if pending_header and not company:
                p_comp, p_loc = _split_company_location(pending_header)
                company = p_comp
                location = p_loc
                pending_header = ""
            elif pending_header and company:
                pending_header = ""

            if current_entry and not company and current_entry["company"]:
                # Another role at the same company
                current_entry["roles"].append({
                    "title": role_title or "Team Member",
                    "period": period_str,
                    "bullets": [],
                })
            else:
                current_entry = {
                    "company": company or "Previous Employer",
                    "location": location,
                    "period": period_str,
                    "roles": [
                        {
                            "title": role_title or "Specialist",
                            "period": period_str,
                            "bullets": [],
                        }
                    ],
                }
                experiences.append(current_entry)
        elif (
            not is_bullet
            and current_entry is not None
            and current_entry["roles"][-1]["title"] == "Specialist"
            and not current_entry["roles"][-1]["bullets"]
            and len(clean) <= 70
            and not clean.endswith(".")
        ):
            # Line 2 of a 2-line header where Line 1 had "Company   Dates" and Line 2 has "Role Title"
            current_entry["roles"][-1]["title"] = clean
        elif not is_bullet and current_entry is not None and current_entry["roles"][-1]["bullets"] and len(clean) > 2:
            # Wrapped continuation line of the previous bullet in PDF text
            prev = current_entry["roles"][-1]["bullets"][-1]
            if prev.endswith("-"):
                current_entry["roles"][-1]["bullets"][-1] = prev[:-1] + clean
            else:
                current_entry["roles"][-1]["bullets"][-1] = prev + " " + clean
        elif not is_bullet and len(clean) <= 85 and not clean.endswith(".") and not pending_header:
            # Likely the first line of a 2-line experience header (e.g., "Acme Corp   London, UK")
            pending_header = clean
        else:
            if pending_header:
                if current_entry is None:
                    p_comp, p_loc = _split_company_location(pending_header)
                    current_entry = {
                        "company": p_comp,
                        "location": p_loc,
                        "period": "",
                        "roles": [{"title": "Experience Highlights", "period": "", "bullets": []}],
                    }
                    experiences.append(current_entry)
                else:
                    current_entry["roles"][-1]["bullets"].append(pending_header)
                pending_header = ""
            if current_entry is None:
                current_entry = {
                    "company": "",
                    "location": "",
                    "period": "",
                    "roles": [{"title": "Experience Highlights", "period": "", "bullets": []}],
                }
                experiences.append(current_entry)
            current_entry["roles"][-1]["bullets"].append(clean)

    return experiences[:8]


def extract_profile_from_text(text: str) -> Dict[str, Any]:
    """Extracts structured candidate profile fields from raw resume text."""
    if not text or not text.strip():
        return _empty_extracted_profile()

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    sections = _split_sections(lines)

    # Contact info
    email_m = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
    email = email_m.group(0) if email_m else ""

    phone_m = re.search(r"(?:\+?\d{1,3}[\s\-.]?)?(?:\(?\d{2,5}\)?[\s\-.]?)\d{3,5}[\s\-.]?\d{3,5}", text)
    phone = phone_m.group(0).strip() if phone_m and len(re.sub(r"\D", "", phone_m.group(0))) >= 8 else ""

    linkedin_m = re.search(r"(?:https?://)?(?:[a-z0-9\-]+\.)?linkedin\.com\s*/\s*in\s*/\s*([A-Za-z0-9._\-]+)", text, re.IGNORECASE)
    linkedin_url = f"https://linkedin.com/in/{linkedin_m.group(1).rstrip('/')}" if linkedin_m else ""

    github_m = re.search(r"(?:https?://)?(?:www\.)?github\.com\s*/\s*([A-Za-z0-9._\-]+)", text, re.IGNORECASE)
    github_url = f"https://github.com/{github_m.group(1).rstrip('/')}" if github_m else ""

    # Name: check first 5 header lines for a plausible name
    name = ""
    skip_words = {"resume", "curriculum vitae", "cv", "profile", "contact"}
    for ln in sections.get("header", [])[:6]:
        cleaned = re.split(r"[|•]", ln)[0].strip()
        if not cleaned or cleaned.lower() in skip_words:
            continue
        if "@" in cleaned or "http" in cleaned.lower() or "linkedin.com" in cleaned.lower() or "github.com" in cleaned.lower():
            continue
        if sum(c.isdigit() for c in cleaned) >= 4:
            continue
        if 1 <= len(cleaned.split()) <= 5 and len(cleaned) <= 50:
            name = cleaned
            break

    # Location heuristic from header lines only (e.g. "Austin, TX", "Pune, India", "Ahmedabad, Gujarat")
    location = ""
    _NON_LOC_WORDS = {
        "university", "college", "institute", "engineer", "analyst", "developer",
        "sql", "python", "power", "excel", "react", "aws", "java", "html", "css",
        "api", "data", "tableau", "docker", "git", "linux", "automation", "testing",
    }
    _KNOWN_REGIONS = (
        r"[A-Z]{2}|India|USA|UK|United\s+States|United\s+Kingdom|Canada|Germany|Singapore|"
        r"Australia|Remote|UAE|Netherlands|Ireland|France|Japan|Gujarat|Maharashtra|"
        r"Karnataka|Telangana|Tamil\s+Nadu|Delhi|Ontario|California|Texas|New\s+York"
    )
    header_lines = [ln for ln in sections.get("header", [])[:8] if ":" not in ln]
    header_blob = "\n".join(header_lines)
    loc_m = re.search(
        rf"\b([A-Z][A-Za-z .]{{1,22}},\s*(?:{_KNOWN_REGIONS}))\b",
        header_blob,
    )
    if loc_m:
        cand = loc_m.group(1).strip()
        cand_words = {w.strip(".,").lower() for w in cand.split()}
        if not (cand_words & _NON_LOC_WORDS):
            location = cand
    if not location:
        city_m = re.search(
            r"\b(Ahmedabad|Pune|Bengaluru|Bangalore|Mumbai|Hyderabad|Chennai|Delhi|New Delhi|Gurugram|Gurgaon|Noida|Kolkata|"
            r"London|Manchester|New York|San Francisco|Austin|Seattle|Boston|Chicago|Toronto|Vancouver|Berlin|Munich|Singapore|Dubai|Sydney|Melbourne)\b",
            header_blob,
            re.IGNORECASE,
        )
        if city_m:
            location = city_m.group(1)

    skills = _extract_skills(text, sections.get("skills", []))
    certifications = _extract_certifications(text, sections.get("certifications", []))
    education = _extract_education(sections.get("education", []), text)
    experience = _extract_experience(sections.get("experience", []))
    total_exp = _estimate_experience_years(text, sections.get("experience", []))

    current_role = ""
    current_company = ""
    highlights: List[str] = []
    for exp in experience:
        if not current_company and exp.get("company"):
            current_company = exp["company"]
        for role in exp.get("roles", []):
            if not current_role and role.get("title") and role["title"] != "Experience Highlights":
                current_role = role["title"]
            for b in role.get("bullets", []):
                if len(highlights) < 8:
                    highlights.append(b)

    if not location and experience:
        location = experience[0].get("location", "")
        if not location and "," in (current_company or ""):
            tail = current_company.split(",")[-1].strip()
            if 2 <= len(tail) <= 25 and not any(c.isdigit() for c in tail):
                location = tail

    summary = " ".join(sections.get("summary", [])[:4]).strip()

    # Suggest target roles from current role and extracted skills
    suggested_roles: List[str] = []
    if current_role:
        suggested_roles.append(current_role)
    skills_lower = {s.lower() for s in skills}
    if {"python", "react", "javascript", "typescript", "node.js", "java"} & skills_lower:
        for r in ("Software Engineer", "Full Stack Developer", "Backend Engineer"):
            if r not in suggested_roles:
                suggested_roles.append(r)
    if {"sql", "power bi", "tableau", "pandas", "data modeling", "etl"} & skills_lower:
        for r in ("Data Analyst", "Business Intelligence Analyst", "Data Engineer"):
            if r not in suggested_roles:
                suggested_roles.append(r)
    if {"aws", "kubernetes", "docker", "terraform", "ci/cd"} & skills_lower:
        for r in ("DevOps Engineer", "Cloud Engineer"):
            if r not in suggested_roles:
                suggested_roles.append(r)
    if {"product management", "roadmapping", "figma", "user research"} & skills_lower:
        for r in ("Product Manager", "Product Designer"):
            if r not in suggested_roles:
                suggested_roles.append(r)

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "location": location,
        "linkedin_url": linkedin_url,
        "github_url": github_url,
        "portfolio_url": "",
        "total_experience_years": total_exp,
        "current_role": current_role,
        "current_company": current_company,
        "summary": summary,
        "skills": skills,
        "certifications": certifications,
        "experience": experience,
        "education": education,
        "highlights": highlights,
        "suggested_roles": suggested_roles[:5],
    }
