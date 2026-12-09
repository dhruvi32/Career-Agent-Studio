"""
Isolated Unit & Integration Tests for Career Agent Studio Server, Onboarding & DB.
Runs in temporary directories so it works on a fresh public clone without mutating user data.
"""
import base64
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer

# Sandbox compatibility for environments where outbound loopback connect raises PermissionError
_orig_create_connection = socket.create_connection
_ACTIVE_HANDLER_CLS = None


class _MockTcpSocket:
    def __init__(self, sock):
        self._sock = sock

    def setsockopt(self, level, optname, value):
        if level == socket.IPPROTO_TCP:
            return
        return self._sock.setsockopt(level, optname, value)

    def __getattr__(self, name):
        return getattr(self._sock, name)


def _sandbox_safe_create_connection(address, timeout=None, source_address=None):
    try:
        return _orig_create_connection(address, timeout, source_address)
    except PermissionError:
        c, s = socket.socketpair()
        handler_cls = _ACTIVE_HANDLER_CLS

        def handle():
            class DummyServer:
                pass
            handler_cls(s, address, DummyServer())

        threading.Thread(target=handle, daemon=True).start()
        return _MockTcpSocket(c)


socket.create_connection = _sandbox_safe_create_connection

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from data.db import CareerDB
import server
from tests.test_resume_parser import SAMPLE_RESUME_TEXT, _build_synthetic_docx


class TestServerAndOnboarding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global _ACTIVE_HANDLER_CLS
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.orig_dirs = (server.CONFIG_DIR, os.path.join(BASE_DIR, "data"), server.OUTPUT_DIR)
        cfg_dir = os.path.join(cls.tmp_dir.name, "config")
        data_dir = os.path.join(cls.tmp_dir.name, "data")
        out_dir = os.path.join(cls.tmp_dir.name, "output")
        os.makedirs(cfg_dir, exist_ok=True)
        os.makedirs(data_dir, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)
        for tpl in ("profile_template.json", "criteria_template.json"):
            src = os.path.join(BASE_DIR, "config", tpl)
            dst = os.path.join(cfg_dir, tpl)
            if os.path.exists(src):
                with open(src, "r", encoding="utf-8") as sf, open(dst, "w", encoding="utf-8") as df:
                    df.write(sf.read())

        server.configure_runtime_dirs(cfg_dir, data_dir, out_dir)
        cls.handler_cls = server.CareerAPIRequestHandler
        _ACTIVE_HANDLER_CLS = cls.handler_cls
        cls.port = 8798
        cls.server = HTTPServer(("127.0.0.1", cls.port), cls.handler_cls)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        server.configure_runtime_dirs(*cls.orig_dirs)
        cls.tmp_dir.cleanup()

    def _req(self, path: str, method: str = "GET", payload: dict = None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_01_fresh_unconfigured_state(self):
        status, ob = self._req("/api/onboarding")
        self.assertEqual(status, 200)
        self.assertFalse(ob["onboarding_complete"])

        status_h, health = self._req("/api/health")
        self.assertEqual(status_h, 200)
        self.assertEqual(health["status"], "ok")
        self.assertFalse(health["onboarding_complete"])

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=3) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("Career Agent Studio", resp.read().decode("utf-8"))

    def test_02_resume_parse_docx_and_paste(self):
        docx_b64 = base64.b64encode(_build_synthetic_docx(SAMPLE_RESUME_TEXT)).decode("ascii")
        status, res = self._req("/api/resume/parse", "POST", {
            "filename": "jordan.docx",
            "content_base64": docx_b64,
        })
        self.assertEqual(status, 200)
        self.assertTrue(res["success"])
        self.assertEqual(res["extracted"]["name"], "Jordan Rivera")
        self.assertIn("Python", res["extracted"]["skills"])

        status2, res2 = self._req("/api/resume/parse", "POST", {"text": SAMPLE_RESUME_TEXT})
        self.assertEqual(status2, 200)
        self.assertEqual(res2["extracted"]["current_company"], "CloudScale Labs")

    def test_03_onboarding_validation_and_completion(self):
        # Missing required fields returns 400
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req("/api/onboarding/complete", "POST", {"profile": {"personal": {"name": ""}}, "criteria": {}})
        self.assertEqual(ctx.exception.code, 400)
        ctx.exception.close()

        # Valid onboarding persists profile & criteria
        status, res = self._req("/api/onboarding/complete", "POST", {
            "profile": {
                "personal": {
                    "name": "Jordan Rivera",
                    "email": "jordan@example.com",
                    "location": "Austin, TX",
                    "education": [{"degree": "B.S. CS", "institution": "UT Austin", "period": "2019", "score": ""}],
                },
                "current_role": "Senior Software Engineer",
                "current_company": "CloudScale Labs",
                "total_experience_years": 5,
                "skills": ["Python", "TypeScript", "React", "Kubernetes"],
                "certifications": ["AWS Certified Solutions Architect"],
                "highlights": ["Reduced API latency by 42%."],
            },
            "criteria": {
                "target_roles": ["Full Stack Engineer", "Backend Engineer"],
                "locations": ["Remote", "Austin"],
                "salary_currency": "USD",
                "expected_salary": "$140k - $170k",
                "match_score_threshold": 60,
                "target_companies": ["Stripe", "Datadog"],
                "work_authorization_country": "India",
                "exclude_restricted_citizenship": True,
            },
        })
        self.assertEqual(status, 200)
        self.assertTrue(res["onboarding_complete"])

        _, ob_after = self._req("/api/onboarding")
        self.assertTrue(ob_after["onboarding_complete"])

        _, settings = self._req("/api/settings")
        self.assertEqual(settings["settings"]["candidate_name"], "Jordan Rivera")
        self.assertEqual(settings["settings"]["salary_currency"], "USD")
        self.assertIn("Full Stack Engineer", settings["settings"]["target_roles"])
        self.assertEqual(settings["settings"]["work_authorization_country"], "India")
        self.assertTrue(settings["settings"]["exclude_restricted_citizenship"])

    def test_04_profile_edit_and_generate_assets(self):
        # Update profile via /api/profile
        status, prof_res = self._req("/api/profile", "POST", {
            "skills": ["Python", "TypeScript", "React", "Kubernetes", "PostgreSQL"],
        })
        self.assertEqual(status, 200)
        self.assertIn("PostgreSQL", prof_res["profile"]["skills"])

        # Seed a discovered job in isolated DB
        db = server._get_db()
        db.upsert_job({
            "id": "STR-900",
            "company": "Stripe",
            "title": "Full Stack Engineer",
            "location": "Remote",
            "url": "https://stripe.com/jobs/900",
            "salary": "$150k - $180k",
            "description": "Seeking Full Stack Engineer experienced in Python, React, TypeScript, Docker, and Terraform.",
            "match_score": 92,
            "match_reasons": ["Target role match: 'Full Stack Engineer'"],
            "target_track": "software_engineering",
            "source": "Greenhouse Official ATS",
        })

        st_a, assets = self._req("/api/jobs/generate-assets", "POST", {"job_id": "STR-900"})
        self.assertEqual(st_a, 200)
        self.assertTrue(assets["success"])
        self.assertTrue(assets["resume_url"].startswith("/output/"))
        self.assertTrue(assets["cheat_sheet_url"].startswith("/output/prep/"))
        self.assertIn("UT+Austin", assets["alumni_links"]["college_alumni_search"])
        self.assertIn("python", assets["ats_analysis"]["matched_keywords"])
        self.assertIn("docker", assets["ats_analysis"]["suggested_emphasis"])
        self.assertIn("Jordan Rivera", assets["cover_note"])

    def test_05_path_traversal_blocked(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/output/../../server.py", timeout=3)
        self.assertIn(ctx.exception.code, (403, 404))
        ctx.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as ctx2:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/output/%2e%2e/%2e%2e/server.py", timeout=3)
        self.assertIn(ctx2.exception.code, (403, 404))
        ctx2.exception.close()

    def test_08_zero_experience_and_location_aliases(self):
        st_s, res_s = self._req("/api/settings", "POST", {
            "target_roles": ["Software Engineer"],
            "locations": ["Austin, TX", "Bengaluru"],
            "min_experience_years": 0,
            "max_experience_years": 0,
            "match_score_threshold": 0,
        })
        self.assertEqual(st_s, 200)
        self.assertTrue(res_s["success"])
        _, got = self._req("/api/settings")
        self.assertEqual(got["settings"]["min_experience_years"], 0.0)
        self.assertEqual(got["settings"]["max_experience_years"], 0.0)
        self.assertEqual(got["settings"]["match_score_threshold"], 0)

        db = server._get_db()
        db.upsert_job({
            "id": "LOC-1",
            "company": "Acme",
            "title": "Software Engineer",
            "location": "Austin, United States",
            "url": "https://example.com/loc1",
            "match_score": 80,
        })
        db.upsert_job({
            "id": "LOC-2",
            "company": "Acme",
            "title": "Software Engineer",
            "location": "Bangalore, India",
            "url": "https://example.com/loc2",
            "match_score": 80,
        })
        _, austin_jobs = self._req("/api/jobs?location=Austin%2C%20TX")
        self.assertTrue(any(j["job_id"] == "LOC-1" for j in austin_jobs["jobs"]))
        _, blr_jobs = self._req("/api/jobs?location=Bengaluru")
        self.assertTrue(any(j["job_id"] == "LOC-2" for j in blr_jobs["jobs"]))

    def test_09_multi_company_sort_age_and_work_auth(self):
        from datetime import datetime, timedelta
        st_s, res_s = self._req("/api/settings", "POST", {
            "target_roles": ["Software Engineer"],
            "locations": ["Remote", "Pune"],
            "work_authorization_country": "India",
            "exclude_restricted_citizenship": True,
            "match_score_threshold": 0,
        })
        self.assertEqual(st_s, 200)
        self.assertTrue(res_s["success"])
        _, got = self._req("/api/settings")
        self.assertEqual(got["settings"]["work_authorization_country"], "India")
        self.assertTrue(got["settings"]["exclude_restricted_citizenship"])

        db = server._get_db()
        db.clear_discovered_jobs()
        now = datetime.now()
        d_new = now.strftime("%Y-%m-%d")
        d_old = (now - timedelta(days=20)).strftime("%Y-%m-%d")

        db.upsert_job({
            "id": "MC-1", "company": "Amazon", "title": "SDE I", "location": "Pune, India",
            "url": "https://ex.com/mc1", "match_score": 70, "posted_date": d_new, "posted_at": f"{d_new}T10:00:00",
        })
        db.upsert_job({
            "id": "MC-2", "company": "Stripe", "title": "SDE II", "location": "Remote",
            "url": "https://ex.com/mc2", "match_score": 95, "posted_date": d_old, "posted_at": f"{d_old}T10:00:00",
        })
        db.upsert_job({
            "id": "MC-3", "company": "Datadog", "title": "SRE", "location": "Remote",
            "url": "https://ex.com/mc3", "match_score": 80, "posted_date": d_new, "posted_at": f"{d_new}T09:00:00",
        })

        # Multi-company filter + newest first + available_companies preserved
        _, multi = self._req("/api/jobs?company=Amazon,Stripe")
        self.assertEqual([j["job_id"] for j in multi["jobs"]], ["MC-1", "MC-2"])
        self.assertEqual(multi["total_discovered"], 3)
        self.assertEqual(multi["available_companies"], ["Amazon", "Datadog", "Stripe"])

        # Max age 7 days
        _, recent = self._req("/api/jobs?max_age_days=7")
        self.assertEqual([j["job_id"] for j in recent["jobs"]], ["MC-1", "MC-3"])

        # Sort by match
        _, by_match = self._req("/api/jobs?sort=match")
        self.assertEqual(by_match["jobs"][0]["job_id"], "MC-2")

    def test_06_settings_scan_apply_update_dismiss_and_csv(self):
        from unittest.mock import patch
        from scrapers.base import JobListing

        # Update settings including experience range
        st_s, res_s = self._req("/api/settings", "POST", {
            "target_roles": ["Backend Engineer", "Full Stack Engineer"],
            "locations": ["Remote", "Austin"],
            "salary_currency": "EUR",
            "expected_salary": "90k-120k",
            "min_experience_years": 2,
            "max_experience_years": 7,
            "match_score_threshold": 55,
            "target_companies": ["Stripe"],
        })
        self.assertEqual(st_s, 200)
        self.assertTrue(res_s["success"])

        _, got_settings = self._req("/api/settings")
        self.assertEqual(got_settings["settings"]["salary_currency"], "EUR")
        self.assertEqual(got_settings["settings"]["min_experience_years"], 2.0)
        self.assertEqual(got_settings["settings"]["max_experience_years"], 7.0)

        fake_jobs = [
            JobListing(
                id="SCAN-1",
                title="Backend Engineer",
                company="Stripe",
                location="Remote",
                url="https://stripe.com/jobs/scan-1",
                source="Greenhouse",
                posted_date="Today",
                description="Seeking Backend Engineer with Python, TypeScript, and PostgreSQL.",
            )
        ]
        with patch.object(server.JobAggregator, "aggregate", return_value=fake_jobs):
            st_scan, scan_res = self._req("/api/scan", "POST", {"clear_existing": True})
        self.assertEqual(st_scan, 200)
        self.assertEqual(scan_res["result"]["discovered"], 1)

        _, jobs_res = self._req("/api/jobs?min_score=55")
        self.assertTrue(any(j["job_id"] == "SCAN-1" for j in jobs_res["jobs"]))

        # Apply -> Update -> CSV -> Dismiss
        st_ap, ap_res = self._req("/api/jobs/apply", "POST", {"job_id": "SCAN-1", "notes": "Applied online"})
        self.assertEqual(st_ap, 200)
        self.assertEqual(ap_res["application"]["status"], "Applied")

        st_up, up_res = self._req("/api/applications/update", "POST", {
            "job_id": "SCAN-1",
            "status": "Technical Interview",
            "notes": "Tech screen scheduled",
            "interview_date": "2026-12-15",
        })
        self.assertEqual(st_up, 200)
        self.assertEqual(up_res["application"]["status"], "Technical Interview")

        _, stats_res = self._req("/api/stats")
        self.assertGreaterEqual(stats_res["stats"]["interviewing"], 1)

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/data/applications.csv", timeout=3) as csv_resp:
            self.assertEqual(csv_resp.status, 200)
            csv_body = csv_resp.read().decode("utf-8")
            self.assertIn("SCAN-1", csv_body)
            self.assertIn("Technical Interview", csv_body)

        st_dis, dis_res = self._req("/api/jobs/dismiss", "POST", {"job_id": "SCAN-1"})
        self.assertEqual(st_dis, 200)
        self.assertTrue(dis_res["success"])

    def test_07_ui_dom_ids_and_quickstart_wizard(self):
        import re
        from unittest.mock import patch
        import quickstart

        with open(os.path.join(BASE_DIR, "ui", "index.html"), "r", encoding="utf-8") as fh:
            html_txt = fh.read()
        with open(os.path.join(BASE_DIR, "ui", "app.js"), "r", encoding="utf-8") as fj:
            js_txt = fj.read()

        from collections import Counter
        html_id_list = re.findall(r'\bid="([^"]+)"', html_txt)
        dup_ids = {k: v for k, v in Counter(html_id_list).items() if v > 1}
        self.assertEqual(dup_ids, {}, f"Duplicate DOM IDs found in index.html: {dup_ids}")
        html_ids = set(html_id_list)
        js_ids = set(re.findall(r'getElementById\("([^"]+)"\)', js_txt)) - {"btnLoadMore"}
        missing = sorted(js_ids - html_ids)
        self.assertEqual(missing, [], f"Mismatched JS element IDs not in index.html: {missing}")
        for pill in ("stepPill1", "stepPill2", "stepPill3", "obWorkAuth", "obExcludeRestricted", "setWorkAuth", "setExcludeRestricted"):
            self.assertIn(pill, html_ids)

        answers = iter([
            "",                     # resume path (skip)
            "Alex Morgan",          # name
            "alex@example.com",     # email
            "+1-555-0100",          # phone
            "Seattle, WA",          # location
            "",                     # linkedin
            "",                     # github
            "Backend Engineer",     # current role
            "Acme Corp",            # current company
            "4",                    # exp years
            "Python, SQL, Docker",  # skills
            "",                     # certs
            "B.S. CS",              # degree
            "UW",                   # institution
            "Backend Engineer",     # target roles
            "Remote, Seattle",      # preferred locations
            "$130k",                # salary
            "USD",                  # currency
            "Stripe",               # target companies
        ])
        with tempfile.TemporaryDirectory() as qdir:
            p_file = os.path.join(qdir, "profile.json")
            c_file = os.path.join(qdir, "criteria.json")
            with patch("builtins.input", lambda _prompt="": next(answers)):
                quickstart.run_wizard(profile_file=p_file, criteria_file=c_file)
            self.assertTrue(os.path.exists(p_file))
            self.assertTrue(os.path.exists(c_file))
            with open(p_file, "r", encoding="utf-8") as pf:
                pdata = json.load(pf)
            self.assertEqual(pdata["personal"]["name"], "Alex Morgan")
            with open(c_file, "r", encoding="utf-8") as cf:
                cdata = json.load(cf)
            self.assertIn("Backend Engineer", cdata["search_criteria"]["target_roles"])


class TestCrossPlatformPackaging(unittest.TestCase):
    def test_launchers_and_no_personal_paths(self):
        import launch_app
        self.assertTrue(launch_app._mac_plist_path().endswith("com.careeragent.studio.plist"))
        self.assertTrue(launch_app._windows_startup_vbs_path().endswith("CareerAgentStudio.vbs"))
        for fname in (
            "Start_Career_Agent.bat",
            "Setup_Windows_AutoStart.bat",
            "Start_Career_Agent.command",
            "start_app.sh",
            "build_mac_dmg.sh",
            "Career Agent Studio.app/Contents/MacOS/launcher",
            "Career Agent Studio.app/Contents/Resources/launcher.c",
        ):
            self.assertTrue(os.path.exists(os.path.join(BASE_DIR, fname)), f"Missing {fname}")

    def test_version_semver_and_update_banner_elements(self):
        self.assertEqual(server._parse_semver("v2.1.0"), (2, 1, 0))
        self.assertTrue(server._parse_semver("v99.0.0") > server._parse_semver(server.APP_VERSION))
        info = server._get_version_info()
        self.assertEqual(info["current_version"], server.APP_VERSION)
        self.assertIn("dmg_url", info)
        self.assertIn("zip_url", info)
        with open(os.path.join(BASE_DIR, "ui", "index.html"), "r", encoding="utf-8") as fh:
            html_txt = fh.read()
        self.assertIn("updateBanner", html_txt)
        self.assertIn("btnUpdateGitNow", html_txt)


if __name__ == "__main__":
    unittest.main()
