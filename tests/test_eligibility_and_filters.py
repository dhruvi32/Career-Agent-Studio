"""
Unit & Integration Tests for:
1. Citizenship, Visa Sponsorship & Regional Eligibility Filtering
2. Date Posted Normalization, Newest-First Sorting & Max Age Filtering
3. Multi-Select Company Filtering & /api/jobs Metadata
"""
from datetime import datetime, timedelta
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from data.db import CareerDB
from scrapers.aggregator import JobAggregator
from scrapers.base import JobListing
from scrapers.date_utils import parse_posted_date
from scrapers.eligibility import canonicalize_country, infer_user_country, is_job_eligible
from scrapers.linkedin_scraper import LinkedInScraper


class TestEligibilityAndDateFilters(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db = CareerDB(
            db_path=os.path.join(self.tmp_dir.name, "test.db"),
            json_path=os.path.join(self.tmp_dir.name, "apps.json"),
            csv_path=os.path.join(self.tmp_dir.name, "apps.csv"),
        )

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_infer_user_country(self):
        self.assertEqual(
            infer_user_country({"locations": ["Remote", "Pune", "Bengaluru"], "salary_currency": "INR"}),
            "india",
        )
        self.assertEqual(
            infer_user_country({"locations": ["Remote"], "work_authorization_country": "India"}),
            "india",
        )
        self.assertEqual(
            infer_user_country({"locations": ["Remote", "Bengaluru"], "work_authorization_country": "Global"}),
            "global",
        )
        self.assertEqual(
            infer_user_country({"locations": ["Remote"]}, {"personal": {"location": "Toronto, Canada"}}),
            "canada",
        )

    def test_india_eligibility_blocks_foreign_citizenship_and_regions(self):
        criteria = {
            "target_roles": ["Software Engineer"],
            "locations": ["Remote", "Bengaluru", "Pune"],
            "salary_currency": "INR",
            "exclude_restricted_citizenship": True,
        }

        blocked_jobs = [
            JobListing("1", "Backend Engineer", "Stripe", "San Francisco, CA", "https://ex.com/1", "GH", "Today", description="Build APIs."),
            JobListing("2", "Full Stack Developer", "RemoteCo", "Remote (USA Only)", "https://ex.com/2", "Remotive", "Today", description="React & Node."),
            JobListing("3", "Software Engineer", "DefenseCo", "Remote", "https://ex.com/3", "GH", "Today", description="Requires US Citizenship and Active Secret Clearance."),
            JobListing("4", "Data Engineer", "FinCo", "Remote", "https://ex.com/4", "Lever", "Today", description="Must be authorized to work in the United States without visa sponsorship."),
            JobListing("5", "Software Engineer", "MapleTech", "Toronto, Canada", "https://ex.com/5", "GH", "Today", description="Eligible to work in Canada."),
            JobListing("6", "Platform Engineer", "EuroCo", "Remote", "https://ex.com/6", "ABN", "Today", description="Must reside in Europe / EMEA only."),
        ]
        for job in blocked_jobs:
            ok, reason = is_job_eligible(job, criteria)
            self.assertFalse(ok, f"Expected job {job.id} ({job.location}) to be blocked, got ok=True")
            self.assertTrue(len(reason) > 0)

        allowed_jobs = [
            JobListing("10", "Software Engineer", "Amazon", "Bengaluru, India", "https://ex.com/10", "Amazon", "Today", description="No visa sponsorship needed."),
            JobListing("11", "Backend Engineer", "GitLab", "Remote (Worldwide)", "https://ex.com/11", "GH", "Today", description="We hire globally."),
            JobListing("12", "Full Stack Developer", "OpenCo", "Remote", "https://ex.com/12", "Remotive", "Today", description="Python, React, PostgreSQL."),
            JobListing("13", "Data Engineer", "CloudCo", "Remote (APAC)", "https://ex.com/13", "GH", "Today", description="Distributed data pipelines."),
        ]
        for job in allowed_jobs:
            ok, reason = is_job_eligible(job, criteria)
            self.assertTrue(ok, f"Expected job {job.id} ({job.location}) to be allowed, blocked: {reason}")

    def test_global_user_allows_all(self):
        criteria = {"work_authorization_country": "Global", "exclude_restricted_citizenship": False}
        job = JobListing("99", "Engineer", "USCo", "Austin, TX", "https://ex.com/99", "GH", "Today", description="US citizen only.")
        ok, _ = is_job_eligible(job, criteria)
        self.assertTrue(ok)

    def test_parse_posted_date_formats(self):
        now = datetime(2026, 12, 9, 12, 0, 0)
        self.assertEqual(parse_posted_date("2026-12-08T14:22:00-05:00", now=now), ("2026-12-08", "2026-12-08T14:22:00"))
        self.assertEqual(parse_posted_date("December 05, 2026", now=now), ("2026-12-05", "2026-12-05T00:00:00"))
        self.assertEqual(parse_posted_date("Today", now=now)[0], "2026-12-09")
        self.assertEqual(parse_posted_date("3 days ago", now=now)[0], "2026-12-06")
        self.assertEqual(parse_posted_date("2 weeks ago", now=now)[0], "2026-11-25")

        # Epoch ms (Lever)
        ts_ms = int(datetime(2026, 12, 7, 10, 0, 0).timestamp() * 1000)
        d, iso = parse_posted_date(ts_ms, now=now)
        self.assertTrue(d.startswith("2026-12-"))
        self.assertNotEqual(iso, "")

        # Empty / invalid
        self.assertEqual(parse_posted_date("", now=now), ("Recent", ""))
        self.assertEqual(parse_posted_date("Unknown", now=now), ("Unknown", ""))

    def test_db_newest_first_sorting_age_filter_and_multi_company(self):
        today = datetime.now()
        d_today = today.strftime("%Y-%m-%d")
        d_5d = (today - timedelta(days=5)).strftime("%Y-%m-%d")
        d_25d = (today - timedelta(days=25)).strftime("%Y-%m-%d")

        self.db.upsert_job({
            "id": "OLD-HIGH",
            "company": "Amazon",
            "title": "Senior Engineer",
            "location": "Bengaluru",
            "url": "https://ex.com/old",
            "match_score": 98,
            "posted_date": d_25d,
            "posted_at": f"{d_25d}T10:00:00",
        })
        self.db.upsert_job({
            "id": "MID-MED",
            "company": "Stripe",
            "title": "Backend Engineer",
            "location": "Remote",
            "url": "https://ex.com/mid",
            "match_score": 75,
            "posted_date": d_5d,
            "posted_at": f"{d_5d}T10:00:00",
        })
        self.db.upsert_job({
            "id": "NEW-LOW",
            "company": "Datadog",
            "title": "Data Engineer",
            "location": "Remote",
            "url": "https://ex.com/new",
            "match_score": 65,
            "posted_date": d_today,
            "posted_at": f"{d_today}T12:00:00",
        })

        # Default sort: newest first (NEW-LOW -> MID-MED -> OLD-HIGH)
        newest = self.db.get_jobs()
        self.assertEqual([j["job_id"] for j in newest], ["NEW-LOW", "MID-MED", "OLD-HIGH"])

        # Match sort: highest score first
        by_match = self.db.get_jobs(sort="match")
        self.assertEqual([j["job_id"] for j in by_match], ["OLD-HIGH", "MID-MED", "NEW-LOW"])

        # Max age 7 days excludes 25-day-old job
        recent_7 = self.db.get_jobs(max_age_days=7)
        self.assertEqual([j["job_id"] for j in recent_7], ["NEW-LOW", "MID-MED"])

        # Multi-select company filter
        multi = self.db.get_jobs(company=["Amazon", "Datadog"])
        self.assertEqual({j["company"] for j in multi}, {"Amazon", "Datadog"})
        self.assertEqual(self.db.get_available_companies(), ["Amazon", "Datadog", "Stripe"])
        self.assertEqual(self.db.get_total_discovered_count(), 3)

    def test_aggregator_filters_ineligible_and_sorts_newest(self):
        criteria = {
            "target_roles": ["Backend Engineer"],
            "locations": ["Remote", "Bengaluru"],
            "work_authorization_country": "India",
        }
        agg = JobAggregator(criteria)
        mock_gh = [
            JobListing("GH-US", "Backend Engineer", "Stripe", "San Francisco, CA", "https://ex.com/us", "GH", "2026-12-09", posted_at="2026-12-09T10:00:00"),
            JobListing("GH-WW", "Backend Engineer", "GitLab", "Remote, Worldwide", "https://ex.com/ww", "GH", "2026-12-01", posted_at="2026-12-01T10:00:00"),
        ]
        mock_amz = [
            JobListing("AMZ-IN", "Backend Engineer", "Amazon", "Bengaluru, India", "https://ex.com/in", "Amazon", "2026-12-08", posted_at="2026-12-08T10:00:00"),
        ]
        with patch.object(agg.company_scraper, "fetch_live_amazon_jobs", return_value=mock_amz), \
             patch.object(agg.global_ats_scraper, "get_global_openings", return_value=mock_gh), \
             patch.object(agg.linkedin_scraper, "fetch_jobs", return_value=[]):
            res = agg.aggregate()

        self.assertEqual([j.id for j in res], ["AMZ-IN", "GH-WW"])

    def test_short_location_code_no_substring_leak_and_remote_us_desc(self):
        # "IN" in user locations must NOT match "Austin, TX" via substring "in" in "austin"
        criteria = {
            "target_roles": ["Software Engineer"],
            "locations": ["IN", "Remote"],
            "work_authorization_country": "india",
        }
        austin_job = JobListing("201", "Software Engineer", "Stripe", "Austin, TX", "https://ex.com/201", "GH", "Today", description="Backend APIs")
        ok, _ = is_job_eligible(austin_job, criteria)
        self.assertFalse(ok)

        # "Remote" job with "Remote (US)" or "US work authorization" in description must be blocked for India user
        remote_us_job = JobListing("202", "Software Engineer", "Figma", "Remote", "https://ex.com/202", "GH", "Today", description="This is a Remote (US) role. Candidates must have US work authorization.")
        ok2, _ = is_job_eligible(remote_us_job, criteria)
        self.assertFalse(ok2)

    def test_parse_posted_date_30_plus_days(self):
        now = datetime(2026, 12, 9, 12, 0, 0)
        d, iso = parse_posted_date("30+ days ago", now=now)
        self.assertEqual(d, "2026-11-09")
        self.assertEqual(iso, "2026-11-09T12:00:00")

    def test_linkedin_scraper_no_synthetic_live_search_fallback(self):
        scraper = LinkedInScraper()
        with patch("urllib.request.urlopen", side_effect=OSError("rate limited")):
            jobs = scraper.fetch_jobs("Full Stack Developer", "Pune")
        self.assertEqual(jobs, [])

        # Also verify empty HTML returns [] without LI-LIVE-* card
        class _FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b"<ul></ul>"

        with patch("urllib.request.urlopen", return_value=_FakeResp()):
            jobs2 = scraper.fetch_jobs("Backend Engineer", "Remote")
        self.assertEqual(jobs2, [])

    def test_india_eligibility_blocks_israel_us_uk_and_other_countries(self):
        criteria = {
            "target_roles": ["Backend Engineer"],
            "locations": ["Remote", "Pune"],
            "work_authorization_country": "india",
            "exclude_restricted_citizenship": True,
        }
        blocked = [
            JobListing("301", "Intermediate Backend Engineer", "Gitlab", "Remote, Israel", "https://ex.com/301", "GH", "Today"),
            JobListing("302", "Staff Software Engineer", "Okta", "Tel Aviv, Israel", "https://ex.com/302", "GH", "Today"),
            JobListing("303", "Customer Success Engineer", "Gitlab", "Remote, KSA", "https://ex.com/303", "GH", "Today"),
            JobListing("304", "Backend Engineer", "Co", "Tokyo, Japan", "https://ex.com/304", "GH", "Today"),
            JobListing("305", "Backend Engineer", "Co", "Seoul, South Korea", "https://ex.com/305", "GH", "Today"),
            JobListing("306", "Backend Engineer", "Co", "Dubai, United Arab Emirates", "https://ex.com/306", "GH", "Today"),
            JobListing("307", "Backend Engineer", "Co", "Manila, Philippines", "https://ex.com/307", "GH", "Today"),
            JobListing("308", "Backend Engineer", "Co", "Aarhus, Denmark", "https://ex.com/308", "GH", "Today"),
            JobListing("309", "Backend Engineer", "Co", "Remote, US", "https://ex.com/309", "GH", "Today"),
            JobListing("310", "Backend Engineer", "Co", "Remote in the US", "https://ex.com/310", "GH", "Today"),
            JobListing("311", "Backend Engineer", "Co", "US - Remote", "https://ex.com/311", "GH", "Today"),
            JobListing("312", "Backend Engineer", "Co", "Home Based - Americas", "https://ex.com/312", "GH", "Today"),
            JobListing("313", "Site Reliability Engineer — UK (Staff)", "Gitlab", "Remote", "https://ex.com/313", "GH", "Today"),
            JobListing("314", "Customer Engineer - Austin/Dallas,TX or Raleigh, NC", "Cloudflare", "Hybrid", "https://ex.com/314", "GH", "Today"),
            JobListing("315", "Dedicated Linux Support Engineer, Singapore", "Canonical", "Home Based - APAC", "https://ex.com/315", "GH", "Today"),
            JobListing("316", "Senior Customer Engineer, Korea", "Cloudflare", "Hybrid", "https://ex.com/316", "GH", "Today"),
            JobListing("317", "Software Engineer", "Co", "Remote", "https://ex.com/317", "GH", "Today", description="This is a Remote, Singapore role."),
        ]
        for job in blocked:
            ok, _ = is_job_eligible(job, criteria)
            self.assertFalse(ok, f"Expected {job.id} ({job.title} @ {job.location}) to be blocked")

        # Lowercase "us" in title must not false-positive as United States
        ok_us_word, _ = is_job_eligible(
            JobListing("318", "Help us build distributed systems", "Co", "Remote", "https://ex.com/318", "GH", "Today"),
            criteria,
        )
        self.assertTrue(ok_us_word)

        # Word-boundary check: "Austria" / "Mauritius" must not match "us"
        self.assertEqual(canonicalize_country("Austria"), "eu")
        self.assertEqual(canonicalize_country("Mauritius"), "global")

    def test_db_purge_ineligible_and_synthetic_jobs(self):
        criteria = {"locations": ["Remote", "Pune"], "work_authorization_country": "india"}
        self.db.upsert_job({
            "id": "LI-LIVE-12345678",
            "company": "LinkedIn Live Search",
            "title": "Backend Engineer (Live Postings in Past 24h)",
            "location": "Pune",
            "url": "https://www.linkedin.com/jobs/search/?keywords=Backend&f_TPR=r86400",
            "match_score": 80,
        })
        self.db.upsert_job({
            "id": "GH-GITL-IL",
            "company": "Gitlab",
            "title": "Intermediate Backend Engineer",
            "location": "Remote, Israel",
            "url": "https://job-boards.greenhouse.io/gitlab/jobs/1",
            "match_score": 85,
        })
        self.db.upsert_job({
            "id": "GH-GITL-IN",
            "company": "Gitlab",
            "title": "Quality Assurance Engineer",
            "location": "Bangalore, India",
            "url": "https://job-boards.greenhouse.io/gitlab/jobs/2",
            "match_score": 85,
        })
        removed = self.db.purge_ineligible_and_synthetic_jobs(criteria)
        self.assertEqual(removed, 2)
        remaining = self.db.get_jobs()
        self.assertEqual([j["job_id"] for j in remaining], ["GH-GITL-IN"])


if __name__ == "__main__":
    unittest.main()
