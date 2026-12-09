"""
Zero-Dependency Local Web Server & REST API for Career Agent Studio.
Runs on Python standard library (http.server) with zero pip dependencies.
Supports one-time resume/profile onboarding, live on-demand job scanning,
ATS gap analysis, resume & cheat-sheet generation, and application tracking.
"""
import base64
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import platform
import re
import subprocess
import sys
import threading
import urllib.parse
from typing import Any, Dict, List

# Ensure UTF-8 console output on Windows (prevents cp1252 emoji crashes)
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from alumni.referral_finder import AlumniReferralFinder
from data.db import CareerDB, CSV_PATH, DB_PATH, JSON_PATH
from matcher.ats_analyzer import ATSAnalyzer
from matcher.scorer import JobScorer, extract_profile_skills
from parsers.resume_parser import extract_profile_from_text, parse_resume_bytes
from prep.interview_cheat_sheet import InterviewCheatSheetGenerator
from resume.generator import ResumeGenerator
from scrapers.aggregator import JobAggregator
from scrapers.base import JobListing

RUNTIME_BASE = os.path.abspath(os.environ.get("CAREER_AGENT_HOME") or BASE_DIR)
CONFIG_DIR = os.path.join(RUNTIME_BASE, "config")
CRITERIA_FILE = os.path.join(CONFIG_DIR, "criteria.json")
CRITERIA_TEMPLATE_FILE = os.path.join(BASE_DIR, "config", "criteria_template.json")
PROFILE_FILE = os.path.join(CONFIG_DIR, "profile.json")
PROFILE_TEMPLATE_FILE = os.path.join(BASE_DIR, "config", "profile_template.json")
OUTPUT_DIR = os.path.join(RUNTIME_BASE, "output")
PREP_DIR = os.path.join(OUTPUT_DIR, "prep")
TEMPLATES_DIR = os.path.join(BASE_DIR, "resume", "templates")
UI_DIR = os.path.join(BASE_DIR, "ui")
PID_FILE = os.path.join(RUNTIME_BASE, "data", "server.pid")

APP_VERSION = "2.1.0"
GITHUB_REPO = "dhruvi32/Career-Agent-Studio"
MAX_RESUME_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

_scan_lock = threading.RLock()
_scan_status = {"running": False, "last_scan": None, "last_result": None}
_version_cache: Dict[str, Any] = {"ts": 0.0, "payload": None}


def _parse_semver(version_str: str) -> tuple:
    nums = [int(x) for x in re.findall(r"\d+", str(version_str or ""))[:4]]
    return tuple(nums) if nums else (0,)


def _get_version_info() -> Dict[str, Any]:
    import time as _time
    import urllib.request as _urlreq

    now = _time.time()
    cached = _version_cache.get("payload")
    if cached and (now - float(_version_cache.get("ts", 0.0))) < 1800:
        return cached

    is_git_repo = os.path.isdir(os.path.join(BASE_DIR, ".git"))
    payload: Dict[str, Any] = {
        "current_version": APP_VERSION,
        "latest_version": APP_VERSION,
        "update_available": False,
        "is_git_repo": is_git_repo,
        "platform": platform.system(),
        "release_url": f"https://github.com/{GITHUB_REPO}/releases/latest",
        "dmg_url": f"https://github.com/{GITHUB_REPO}/releases/latest/download/Career-Agent-Studio-Mac.dmg",
        "zip_url": f"https://github.com/{GITHUB_REPO}/archive/refs/heads/main.zip",
        "release_notes": "",
    }
    try:
        req = _urlreq.Request(
            f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
            headers={"User-Agent": "Career-Agent-Studio", "Accept": "application/vnd.github+json"},
        )
        with _urlreq.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        tag = str(data.get("tag_name") or "").lstrip("vV").strip()
        if tag:
            payload["latest_version"] = tag
            payload["update_available"] = _parse_semver(tag) > _parse_semver(APP_VERSION)
            payload["release_url"] = data.get("html_url") or payload["release_url"]
            payload["release_notes"] = str(data.get("body") or "")[:300]
    except Exception:
        pass

    _version_cache["ts"] = now
    _version_cache["payload"] = payload
    return payload


def configure_runtime_dirs(config_dir: str, data_dir: str, output_dir: str) -> None:
    """Reconfigures runtime config, database, and output paths (used for isolated tests)."""
    global CONFIG_DIR, CRITERIA_FILE, CRITERIA_TEMPLATE_FILE, PROFILE_FILE, PROFILE_TEMPLATE_FILE
    global OUTPUT_DIR, PREP_DIR, PID_FILE, DB_PATH, JSON_PATH, CSV_PATH
    CONFIG_DIR = config_dir
    CRITERIA_FILE = os.path.join(config_dir, "criteria.json")
    CRITERIA_TEMPLATE_FILE = os.path.join(config_dir, "criteria_template.json")
    PROFILE_FILE = os.path.join(config_dir, "profile.json")
    PROFILE_TEMPLATE_FILE = os.path.join(config_dir, "profile_template.json")
    OUTPUT_DIR = output_dir
    PREP_DIR = os.path.join(output_dir, "prep")
    PID_FILE = os.path.join(data_dir, "server.pid")
    DB_PATH = os.path.join(data_dir, "career_vault.db")
    JSON_PATH = os.path.join(data_dir, "applications.json")
    CSV_PATH = os.path.join(data_dir, "applications.csv")


def _get_db() -> CareerDB:
    return CareerDB(db_path=DB_PATH, json_path=JSON_PATH, csv_path=CSV_PATH)


def _atomic_write_json(filepath: str, data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    tmp_path = f"{filepath}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, filepath)


def load_json(filepath: str) -> Dict[str, Any]:
    target = filepath
    if not os.path.exists(target):
        if target == PROFILE_FILE and os.path.exists(PROFILE_TEMPLATE_FILE):
            target = PROFILE_TEMPLATE_FILE
        elif target == CRITERIA_FILE and os.path.exists(CRITERIA_TEMPLATE_FILE):
            target = CRITERIA_TEMPLATE_FILE
        else:
            return {}
    with open(target, "r", encoding="utf-8") as f:
        data = json.load(f)
    if "search_criteria" in data and isinstance(data["search_criteria"], dict):
        merged = dict(data)
        merged.update(data["search_criteria"])
        return merged
    return data


def is_onboarding_complete() -> bool:
    if not os.path.exists(PROFILE_FILE) or not os.path.exists(CRITERIA_FILE):
        return False
    try:
        profile = load_json(PROFILE_FILE)
        criteria = load_json(CRITERIA_FILE)
    except Exception:
        return False
    name = (profile.get("personal", {}).get("name") or "").strip()
    roles = criteria.get("target_roles", [])
    if not name or name.lower() in ("your full name", "candidate", ""):
        return False
    if not isinstance(roles, list) or not any(str(r).strip() for r in roles):
        return False
    return True


def _normalize_profile_payload(payload: Dict[str, Any], existing: Dict[str, Any] = None) -> Dict[str, Any]:
    base = dict(existing or {})
    personal_in = payload.get("personal", {}) if isinstance(payload.get("personal"), dict) else {}
    personal_base = dict(base.get("personal", {}))

    for field in ("name", "email", "phone", "location", "linkedin_url", "github_url", "portfolio_url"):
        if field in payload:
            personal_base[field] = str(payload.get(field) or "").strip()
        elif field in personal_in:
            personal_base[field] = str(personal_in.get(field) or "").strip()

    if "education" in payload and isinstance(payload["education"], list):
        personal_base["education"] = payload["education"]
    elif "education" in personal_in and isinstance(personal_in["education"], list):
        personal_base["education"] = personal_in["education"]
    else:
        personal_base.setdefault("education", [])

    def _clean_str_list(val: Any) -> List[str]:
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        if isinstance(val, str):
            return [x.strip() for x in val.split(",") if x.strip()]
        return []

    skills = _clean_str_list(payload.get("skills", base.get("skills", [])))
    certs = _clean_str_list(payload.get("certifications", base.get("certifications", [])))
    highlights = payload.get("highlights", base.get("highlights", []))
    if isinstance(highlights, str):
        highlights = [ln.strip(" •-*") for ln in highlights.splitlines() if ln.strip()]
    elif isinstance(highlights, list):
        highlights = [str(h).strip() for h in highlights if str(h).strip()]
    else:
        highlights = []

    try:
        exp_years = float(payload.get("total_experience_years", base.get("total_experience_years", 0)) or 0)
    except (TypeError, ValueError):
        exp_years = 0.0

    experience = payload.get("experience", base.get("experience", []))
    if not isinstance(experience, list):
        experience = []

    current_role = str(payload.get("current_role", base.get("current_role", "")) or "").strip()
    current_company = str(payload.get("current_company", base.get("current_company", "")) or "").strip()
    summary = str(payload.get("summary", base.get("summary", "")) or "").strip()
    raw_resume_text = str(payload.get("raw_resume_text", base.get("raw_resume_text", "")) or "")
    awards = _clean_str_list(payload.get("awards", base.get("awards", [])))

    return {
        "personal": personal_base,
        "total_experience_years": exp_years,
        "current_role": current_role,
        "current_company": current_company,
        "summary": summary,
        "skills": skills,
        "technical_skills": payload.get("technical_skills", base.get("technical_skills", {})),
        "certifications": certs,
        "experience": experience,
        "highlights": highlights,
        "awards": awards,
        "raw_resume_text": raw_resume_text,
    }


def _normalize_criteria_payload(payload: Dict[str, Any], existing_raw: Dict[str, Any] = None) -> Dict[str, Any]:
    raw = dict(existing_raw or {})
    target = dict(raw.get("search_criteria", raw))

    def _clean_list(val: Any) -> List[str]:
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        if isinstance(val, str):
            return [x.strip() for x in val.split(",") if x.strip()]
        return []

    if "target_roles" in payload:
        target["target_roles"] = _clean_list(payload["target_roles"])
    if "locations" in payload:
        target["locations"] = _clean_list(payload["locations"])
    if "target_companies" in payload:
        target["target_companies"] = _clean_list(payload["target_companies"])
    if "expected_salary" in payload:
        target["expected_salary"] = str(payload["expected_salary"] or "").strip()
    elif "target_ctc_lpa" in payload:
        target["expected_salary"] = str(payload["target_ctc_lpa"] or "").strip()
    if "salary_currency" in payload:
        target["salary_currency"] = str(payload["salary_currency"] or "USD").strip()
    if "job_type" in payload:
        target["job_type"] = str(payload["job_type"] or "Remote or Hybrid").strip()
    if "work_authorization_country" in payload:
        target["work_authorization_country"] = str(payload["work_authorization_country"] or "").strip()
    if "exclude_restricted_citizenship" in payload:
        target["exclude_restricted_citizenship"] = bool(payload["exclude_restricted_citizenship"])
    if "min_experience_years" in payload and payload["min_experience_years"] is not None and str(payload["min_experience_years"]).strip() != "":
        try:
            target["min_experience_years"] = max(0.0, float(payload["min_experience_years"]))
        except (TypeError, ValueError):
            pass
    if "max_experience_years" in payload and payload["max_experience_years"] is not None and str(payload["max_experience_years"]).strip() != "":
        try:
            target["max_experience_years"] = max(0.0, float(payload["max_experience_years"]))
        except (TypeError, ValueError):
            pass
    if "match_score_threshold" in payload and payload["match_score_threshold"] is not None and str(payload["match_score_threshold"]).strip() != "":
        try:
            val = int(payload["match_score_threshold"])
            target["match_score_threshold"] = max(0, min(100, val))
        except (TypeError, ValueError):
            pass

    target.setdefault("target_roles", [])
    target.setdefault("locations", ["Remote"])
    target.setdefault("target_companies", [])
    target.setdefault("expected_salary", "Competitive")
    target.setdefault("salary_currency", "USD")
    target.setdefault("job_type", "Remote or Hybrid")
    target.setdefault("work_authorization_country", "")
    target.setdefault("exclude_restricted_citizenship", True)
    target.setdefault("min_experience_years", 0)
    target.setdefault("max_experience_years", 10)
    target.setdefault("match_score_threshold", 60)

    return {"search_criteria": target}


def _build_dynamic_cover_note(job: JobListing, profile: Dict[str, Any], ats_analysis: Dict[str, Any]) -> str:
    personal = profile.get("personal", {})
    cand_name = personal.get("name") or "Candidate"
    exp_years = profile.get("total_experience_years", 0)
    curr_role = profile.get("current_role") or job.title
    curr_comp = profile.get("current_company") or ""
    matched_kw = ats_analysis.get("matched_keywords", [])
    profile_skills = extract_profile_skills(profile)
    highlight_skills = [k.upper() if len(k) <= 4 else k.title() for k in matched_kw[:5]] or profile_skills[:5]
    skills_phrase = ", ".join(highlight_skills) if highlight_skills else "core domain competencies"

    exp_intro = (
        f"With {exp_years}+ years of experience as a {curr_role}" + (f" at {curr_comp}" if curr_comp else "")
        if exp_years else f"As a {curr_role}"
    )

    bullets = []
    for h in (profile.get("highlights") or [])[:2]:
        bullets.append(f"• {h}")
    if not bullets:
        for exp in profile.get("experience", [])[:1]:
            for role in exp.get("roles", [])[:1]:
                for b in role.get("bullets", [])[:2]:
                    bullets.append(f"• {b}")
    if not bullets:
        bullets.append(f"• Hands-on expertise across {skills_phrase} aligned to {job.title}.")

    bullets_block = "\n".join(bullets)
    certs = profile.get("certifications", [])
    cert_line = f"• Verified credentials: {', '.join(certs[:2])}.\n" if certs else ""

    return (
        f"Hi Hiring Team at {job.company},\n\n"
        f"I am excited to apply for the {job.title} role (ID: {job.id}). "
        f"{exp_intro}, I bring proven strengths in {skills_phrase}:\n"
        f"{bullets_block}\n"
        f"{cert_line}"
        f"• Ready to contribute immediately for {job.location}.\n\n"
        f"Best regards,\n{cand_name}"
    )


def run_live_scan_sync(clear_existing: bool = False) -> Dict[str, Any]:
    global _scan_status
    with _scan_lock:
        _scan_status["running"] = True
        try:
            criteria = load_json(CRITERIA_FILE)
            profile = load_json(PROFILE_FILE)
            db = _get_db()

            if clear_existing:
                db.clear_discovered_jobs()
            else:
                db.purge_ineligible_and_synthetic_jobs(criteria, profile)

            aggregator = JobAggregator(criteria, profile=profile)
            raw_jobs = aggregator.aggregate()

            scorer = JobScorer(criteria, profile)
            scored_jobs = [scorer.evaluate_and_score(j) for j in raw_jobs]

            high_matches = 0
            threshold = int(criteria.get("match_score_threshold", 60))
            for j in scored_jobs:
                db.upsert_job(j.__dict__)
                if j.match_score >= threshold:
                    high_matches += 1

            result = {
                "discovered": len(scored_jobs),
                "high_matches": high_matches,
                "timestamp": db.get_stats(threshold=threshold),
            }
            _scan_status["last_scan"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _scan_status["last_result"] = result
            return result
        finally:
            _scan_status["running"] = False


class CareerAPIRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Suppress noisy default stderr request logging during tests unless overridden
        super().log_message(format, *args)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def _send_json(self, data: Any, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file_path: str, content_type: str = "text/html; charset=utf-8"):
        if not os.path.exists(file_path):
            self.send_error(404, "File Not Found")
            return
        with open(file_path, "rb") as f:
            content = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _read_body_json(self) -> Dict[str, Any]:
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length <= 0:
                return {}
            if content_length > MAX_RESUME_UPLOAD_BYTES * 2:
                return {"__too_large__": True}
            raw_body = self.rfile.read(content_length).decode("utf-8")
            return json.loads(raw_body)
        except Exception:
            return {}

    # ==========================================
    # GET Requests
    # ==========================================
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            return self._send_file(os.path.join(UI_DIR, "index.html"), "text/html; charset=utf-8")
        elif path == "/styles.css":
            return self._send_file(os.path.join(UI_DIR, "styles.css"), "text/css; charset=utf-8")
        elif path == "/app.js":
            return self._send_file(os.path.join(UI_DIR, "app.js"), "application/javascript; charset=utf-8")
        elif path == "/logo.svg":
            return self._send_file(os.path.join(UI_DIR, "logo.svg"), "image/svg+xml")
        elif path == "/data/applications.csv":
            csv_file = CSV_PATH
            if not os.path.exists(csv_file):
                _get_db().export_to_json_and_csv()
            return self._send_file(csv_file, "text/csv; charset=utf-8")
        elif path.startswith("/output/"):
            rel_path = urllib.parse.unquote(path[len("/output/"):]).lstrip("/").replace("/", os.sep)
            abs_output = os.path.abspath(OUTPUT_DIR)
            full_path = os.path.abspath(os.path.join(abs_output, rel_path))
            if not full_path.startswith(abs_output + os.sep) and full_path != abs_output:
                self.send_error(403, "Forbidden")
                return
            content_type = "text/html; charset=utf-8" if full_path.endswith(".html") else "text/plain; charset=utf-8"
            return self._send_file(full_path, content_type)

        elif path == "/api/health":
            return self._send_json({
                "status": "ok",
                "app": "Career Agent Studio",
                "version": APP_VERSION,
                "platform": platform.system(),
                "pid": os.getpid(),
                "onboarding_complete": is_onboarding_complete(),
            })

        elif path == "/api/version":
            return self._send_json(_get_version_info())

        elif path == "/api/onboarding":
            complete = is_onboarding_complete()
            profile = load_json(PROFILE_FILE) if os.path.exists(PROFILE_FILE) else {}
            criteria = load_json(CRITERIA_FILE) if os.path.exists(CRITERIA_FILE) else {}
            return self._send_json({
                "success": True,
                "onboarding_complete": complete,
                "profile": profile,
                "criteria": criteria,
            })

        elif path == "/api/profile":
            profile = load_json(PROFILE_FILE) if os.path.exists(PROFILE_FILE) else load_json(PROFILE_TEMPLATE_FILE)
            return self._send_json({
                "success": True,
                "onboarding_complete": is_onboarding_complete(),
                "profile": profile,
            })

        elif path == "/api/stats":
            criteria = load_json(CRITERIA_FILE)
            threshold = int(criteria.get("match_score_threshold", 60))
            db = _get_db()
            stats = db.get_stats(threshold=threshold)
            stats["is_scanning"] = _scan_status["running"]
            stats["onboarding_complete"] = is_onboarding_complete()
            stats["match_threshold"] = threshold
            return self._send_json({"success": True, "stats": stats})

        elif path == "/api/jobs":
            try:
                min_score = int(query.get("min_score", [0])[0])
            except ValueError:
                min_score = 0
            try:
                max_age_days = int(query.get("max_age_days", [0])[0])
            except ValueError:
                max_age_days = 0
            search = query.get("search", [""])[0]
            companies = [c.strip() for raw in query.get("company", []) for c in raw.split(",") if c.strip()]
            location = query.get("location", [""])[0]
            sort_mode = query.get("sort", ["newest"])[0]
            db = _get_db()
            jobs = db.get_jobs(
                min_score=min_score,
                search=search,
                company=companies,
                location=location,
                max_age_days=max_age_days,
                sort=sort_mode,
            )
            return self._send_json({
                "success": True,
                "count": len(jobs),
                "total_discovered": db.get_total_discovered_count(),
                "available_companies": db.get_available_companies(),
                "jobs": jobs,
            })

        elif path == "/api/applications":
            status = query.get("status", [""])[0]
            search = query.get("search", [""])[0]
            criteria = load_json(CRITERIA_FILE)
            threshold = int(criteria.get("match_score_threshold", 60))
            db = _get_db()
            apps = db.get_all_applications(status=status, search=search)
            now = datetime.now()
            follow_up_count = 0
            for a in apps:
                days = 0
                try:
                    lu = a.get("last_updated", "")[:10]
                    if lu:
                        days = (now - datetime.strptime(lu, "%Y-%m-%d")).days
                except Exception:
                    days = 0
                a["days_since_update"] = days
                is_due = a.get("status") in ("Applied", "Screening") and days >= 5
                a["follow_up_due"] = is_due
                if is_due:
                    follow_up_count += 1
            stats = db.get_stats(threshold=threshold)
            stats["follow_up_due"] = follow_up_count
            return self._send_json({"success": True, "count": len(apps), "applications": apps, "stats": stats})

        elif path == "/api/settings":
            criteria = load_json(CRITERIA_FILE)
            profile = load_json(PROFILE_FILE)
            complete = is_onboarding_complete()
            return self._send_json({
                "success": True,
                "onboarding_complete": complete,
                "settings": {
                    "target_roles": criteria.get("target_roles", []),
                    "locations": criteria.get("locations", []),
                    "target_companies": criteria.get("target_companies", []),
                    "expected_salary": criteria.get("expected_salary", ""),
                    "salary_currency": criteria.get("salary_currency", "USD"),
                    "job_type": criteria.get("job_type", "Remote or Hybrid"),
                    "work_authorization_country": criteria.get("work_authorization_country", ""),
                    "exclude_restricted_citizenship": criteria.get("exclude_restricted_citizenship", True),
                    "min_experience_years": criteria.get("min_experience_years", 0),
                    "max_experience_years": criteria.get("max_experience_years", 10),
                    "match_score_threshold": criteria.get("match_score_threshold", 60),
                    "candidate_name": profile.get("personal", {}).get("name", "") if complete else "",
                    "skills": extract_profile_skills(profile),
                },
            })

        else:
            self.send_error(404, "Endpoint not found")

    # ==========================================
    # POST Requests
    # ==========================================
    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_body_json()
        if body.get("__too_large__"):
            return self._send_json({"success": False, "error": "Payload exceeds maximum allowed size (10 MB)."}, 413)

        # 1. Parse Resume (.pdf, .docx, .txt, or pasted text): POST /api/resume/parse
        if path == "/api/resume/parse":
            try:
                pasted_text = body.get("text")
                content_b64 = body.get("content_base64")
                filename = str(body.get("filename") or "resume.txt")

                if isinstance(content_b64, str) and content_b64.strip():
                    if "," in content_b64 and content_b64.startswith("data:"):
                        content_b64 = content_b64.split(",", 1)[1]
                    raw_bytes = base64.b64decode(content_b64, validate=False)
                    if len(raw_bytes) > MAX_RESUME_UPLOAD_BYTES:
                        return self._send_json({"success": False, "error": "Resume file exceeds 10 MB limit."}, 413)
                    parsed_res = parse_resume_bytes(raw_bytes, filename)
                elif isinstance(pasted_text, str) and pasted_text.strip():
                    parsed_res = {
                        "text": pasted_text,
                        "extracted": extract_profile_from_text(pasted_text),
                        "warnings": [],
                    }
                else:
                    return self._send_json({"success": False, "error": "Please upload a resume file or paste resume text."}, 400)

                return self._send_json({
                    "success": True,
                    "extracted": parsed_res["extracted"],
                    "text": parsed_res["text"],
                    "raw_text": parsed_res["text"],
                    "warnings": parsed_res["warnings"],
                })
            except Exception as e:
                return self._send_json({"success": False, "error": f"Resume parse error: {e}"}, 400)

        # 2. Complete First-Run Onboarding: POST /api/onboarding/complete
        elif path == "/api/onboarding/complete":
            try:
                profile_in = body.get("profile", {})
                criteria_in = body.get("criteria", {})
                if not isinstance(profile_in, dict) or not isinstance(criteria_in, dict):
                    return self._send_json({"success": False, "error": "Invalid onboarding payload."}, 400)

                normalized_profile = _normalize_profile_payload(profile_in)
                if not normalized_profile["personal"].get("name"):
                    return self._send_json({"success": False, "error": "Please provide your full name."}, 400)

                normalized_criteria = _normalize_criteria_payload(criteria_in)
                if not normalized_criteria["search_criteria"].get("target_roles"):
                    return self._send_json({"success": False, "error": "Please enter at least one target role / area of interest."}, 400)

                _atomic_write_json(PROFILE_FILE, normalized_profile)
                _atomic_write_json(CRITERIA_FILE, normalized_criteria)

                # Clear stale discovered jobs so the initial scan populates fresh user-tailored results
                _get_db().clear_discovered_jobs()

                return self._send_json({
                    "success": True,
                    "onboarding_complete": True,
                    "message": "Profile and preferences saved locally!",
                })
            except Exception as e:
                return self._send_json({"success": False, "error": str(e)}, 500)

        # 3. Update Profile Anytime: POST /api/profile
        elif path == "/api/profile":
            try:
                existing = load_json(PROFILE_FILE) if os.path.exists(PROFILE_FILE) else {}
                updated = _normalize_profile_payload(body, existing=existing)
                if not updated["personal"].get("name"):
                    return self._send_json({"success": False, "error": "Candidate name cannot be empty."}, 400)
                _atomic_write_json(PROFILE_FILE, updated)
                return self._send_json({"success": True, "profile": updated, "message": "Profile updated."})
            except Exception as e:
                return self._send_json({"success": False, "error": str(e)}, 500)

        elif path == "/api/update/git-pull":
            if not os.path.isdir(os.path.join(BASE_DIR, ".git")):
                return self._send_json({"success": False, "error": "Not a git installation."}, 400)
            try:
                proc = subprocess.run(
                    ["git", "pull", "--ff-only"],
                    cwd=BASE_DIR,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                if proc.returncode != 0:
                    return self._send_json({"success": False, "error": proc.stderr.strip() or "git pull failed"}, 500)
                _version_cache["ts"] = 0.0
                _version_cache["payload"] = None

                def _delayed_restart():
                    import time as _time
                    _time.sleep(0.5)
                    os.execv(sys.executable, [sys.executable] + sys.argv)

                threading.Thread(target=_delayed_restart, daemon=True).start()
                return self._send_json({
                    "success": True,
                    "message": proc.stdout.strip() or "Updated! Restarting server...",
                    "restart_required": True,
                })
            except Exception as e:
                return self._send_json({"success": False, "error": str(e)}, 500)

        # 4. Trigger Live Scan (On-Demand): POST /api/scan
        elif path == "/api/scan":
            if not _scan_lock.acquire(blocking=False):
                return self._send_json({"success": False, "message": "Scan already in progress"}, 409)
            try:
                clear_existing = bool(body.get("clear_existing", False))
                result = run_live_scan_sync(clear_existing=clear_existing)
                criteria = load_json(CRITERIA_FILE)
                threshold = int(criteria.get("match_score_threshold", 60))
                return self._send_json({
                    "success": True,
                    "result": result,
                    "stats": _get_db().get_stats(threshold=threshold),
                })
            finally:
                _scan_lock.release()

        # 5. Mark as Applied: POST /api/jobs/apply
        elif path == "/api/jobs/apply":
            job_id = body.get("job_id")
            if not job_id:
                return self._send_json({"success": False, "error": "Missing job_id"}, 400)
            db = _get_db()
            jobs = db.get_jobs()
            target_job = next((j for j in jobs if j["job_id"] == job_id), None) or db.get_application(job_id)
            if not target_job:
                return self._send_json({"success": False, "error": "Job not found"}, 404)

            app = db.add_or_update_application(
                job_id=job_id,
                company=target_job["company"],
                title=target_job["title"],
                url=target_job["url"],
                location=target_job.get("location", ""),
                salary=target_job.get("salary", ""),
                status="Applied",
                notes=body.get("notes", "Submitted via Direct Apply Portal"),
            )
            return self._send_json({"success": True, "application": app})

        # 6. Update Application Status: POST /api/applications/update
        elif path == "/api/applications/update":
            job_id = body.get("job_id")
            status = body.get("status")
            notes = body.get("notes", "")
            interview_date = body.get("interview_date", "")

            if not job_id or not status:
                return self._send_json({"success": False, "error": "Missing job_id or status"}, 400)

            db = _get_db()
            app = db.get_application(job_id)
            if not app:
                return self._send_json({"success": False, "error": "Application not found"}, 404)

            updated = db.add_or_update_application(
                job_id=job_id,
                company=app["company"],
                title=app["title"],
                url=app["url"],
                location=app.get("location", ""),
                salary=app.get("salary", ""),
                status=status,
                notes=notes,
                interview_date=interview_date,
            )
            return self._send_json({"success": True, "application": updated})

        # 7. Dismiss Job: POST /api/jobs/dismiss
        elif path == "/api/jobs/dismiss":
            job_id = body.get("job_id")
            if not job_id:
                return self._send_json({"success": False, "error": "Missing job_id"}, 400)
            db = _get_db()
            db.dismiss_job(job_id)
            return self._send_json({"success": True, "job_id": job_id})

        # 8. Generate Tailored Assets On-Demand: POST /api/jobs/generate-assets
        elif path == "/api/jobs/generate-assets":
            try:
                job_id = body.get("job_id")
                if not job_id:
                    return self._send_json({"success": False, "error": "Missing job_id"}, 400)

                db = _get_db()
                jobs = db.get_jobs()
                job_info = next((j for j in jobs if j["job_id"] == job_id), None) or db.get_application(job_id)
                if not job_info:
                    return self._send_json({"success": False, "error": "Job not found"}, 404)

                profile = load_json(PROFILE_FILE)
                criteria = load_json(CRITERIA_FILE)
                target_roles = criteria.get("target_roles", [])

                from matcher.scorer import classify_track
                track = job_info.get("target_track") or classify_track(job_info["title"].lower(), target_roles)

                job_obj = JobListing(
                    id=job_info["job_id"],
                    title=job_info["title"],
                    company=job_info["company"],
                    location=job_info.get("location", "Remote"),
                    url=job_info.get("url", ""),
                    source=job_info.get("source", "Portal"),
                    posted_date=job_info.get("posted_date", "Today"),
                    salary_range=job_info.get("salary", "Not Disclosed"),
                    description=job_info.get("description") or f"{job_info['title']} at {job_info['company']}",
                    target_track=track,
                )

                # 1. Generate Tailored Resume
                resume_gen = ResumeGenerator(TEMPLATES_DIR, OUTPUT_DIR, profile)
                resume_assets = resume_gen.generate_tailored_resume(job_obj)

                # 2. Generate Interview Cheat-Sheet
                cheat_gen = InterviewCheatSheetGenerator(profile, PREP_DIR)
                cheat_assets = cheat_gen.generate_cheat_sheet(job_obj)

                # 3. Generate Alumni & Recruiter Referral Links
                alumni_finder = AlumniReferralFinder(profile)
                alumni_pack = alumni_finder.get_full_referral_pack(job_obj)

                # 4. ATS Keyword Match & Gap Analysis using real job description
                profile_skills = extract_profile_skills(profile) + list(profile.get("certifications", []))
                jd_text = f"{job_obj.title}\n{job_obj.description}"
                ats_analysis = ATSAnalyzer.analyze_gap(jd_text, profile_skills)

                # 5. Recruiter & Hiring Manager Search Links + Dynamic Pitch
                comp_enc = urllib.parse.quote_plus(f"Recruiter {job_obj.company} {job_obj.title}")
                role_focus = (job_obj.title.split()[0] if job_obj.title else "Hiring")
                hm_enc = urllib.parse.quote_plus(f"Hiring Manager {role_focus} {job_obj.company}")
                recruiter_links = {
                    "recruiter_search": f"https://www.linkedin.com/search/results/people/?keywords={comp_enc}",
                    "hiring_manager_search": f"https://www.linkedin.com/search/results/people/?keywords={hm_enc}",
                }
                cover_note = _build_dynamic_cover_note(job_obj, profile, ats_analysis)

                db.add_or_update_application(
                    job_id=job_id,
                    company=job_info["company"],
                    title=job_info["title"],
                    url=job_info["url"],
                    location=job_info.get("location", ""),
                    salary=job_info.get("salary", ""),
                    status="Tailored",
                    notes="Generated tailored ATS resume, keyword gap audit, alumni/recruiter pack, and cheat-sheet",
                )

                html_rel = f"/output/{os.path.basename(resume_assets['html_path'])}"
                cs_rel = f"/output/prep/{os.path.basename(cheat_assets['html_path'])}"

                return self._send_json({
                    "success": True,
                    "job_id": job_id,
                    "resume_url": html_rel,
                    "cheat_sheet_url": cs_rel,
                    "alumni_links": alumni_pack["links"],
                    "recruiter_links": recruiter_links,
                    "outreach_messages": alumni_pack["messages"],
                    "ats_analysis": ats_analysis,
                    "cover_note": cover_note,
                })
            except Exception as e:
                return self._send_json({"success": False, "error": str(e)}, 500)

        # 9. Save Preferences: POST /api/settings
        elif path == "/api/settings":
            try:
                existing_raw = {}
                if os.path.exists(CRITERIA_FILE):
                    with open(CRITERIA_FILE, "r", encoding="utf-8") as f:
                        existing_raw = json.load(f)
                elif os.path.exists(CRITERIA_TEMPLATE_FILE):
                    with open(CRITERIA_TEMPLATE_FILE, "r", encoding="utf-8") as f:
                        existing_raw = json.load(f)

                updated = _normalize_criteria_payload(body, existing_raw=existing_raw)
                _atomic_write_json(CRITERIA_FILE, updated)
                _get_db().clear_discovered_jobs()
                return self._send_json({"success": True, "message": "Preferences saved cleanly"})
            except Exception as e:
                return self._send_json({"success": False, "error": str(e)}, 500)

        else:
            self.send_error(404, "Endpoint not found")


class CareerThreadedHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_server(port: int = 8765):
    os.makedirs(os.path.dirname(PID_FILE), exist_ok=True)
    with open(PID_FILE, "w", encoding="utf-8") as pf:
        pf.write(str(os.getpid()))

    server_address = ("127.0.0.1", port)
    httpd = CareerThreadedHTTPServer(server_address, CareerAPIRequestHandler)
    print("===========================================================")
    print(f"Career Agent Studio Local App is live! ({platform.system()})")
    print(f"Local URL: http://localhost:{port}")
    print("Zero external dependencies | Local SQLite + JSON persistence")
    print("===========================================================")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server cleanly...")
        httpd.server_close()
    finally:
        if os.path.exists(PID_FILE):
            try:
                os.remove(PID_FILE)
            except Exception:
                pass


if __name__ == "__main__":
    port = 8765
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
    start_server(port)
