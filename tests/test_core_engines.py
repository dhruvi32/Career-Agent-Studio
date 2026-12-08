"""
Tests for generalized Scorer, ATSAnalyzer, ResumeGenerator, InterviewCheatSheetGenerator,
AlumniReferralFinder, LinkedInOptimizer, GlobalATSScraper, and CareerDB.
"""
import os
import sys
import tempfile
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from alumni.referral_finder import AlumniReferralFinder
from data.db import CareerDB
from linkedin.optimizer import LinkedInOptimizer
from matcher.ats_analyzer import ATSAnalyzer
from matcher.scorer import JobScorer
from prep.interview_cheat_sheet import InterviewCheatSheetGenerator
from resume.generator import ResumeGenerator
from scrapers.ats_global_scraper import _build_role_pattern
from scrapers.base import JobListing
from tracker import ApplicationTracker


SYNTHETIC_PROFILE = {
    "personal": {
        "name": "Taylor & Morgan",
        "email": "taylor@example.org",
        "phone": "+44-20-7946-0958",
        "location": "London, UK",
        "linkedin_url": "https://linkedin.com/in/example-candidate",
        "github_url": "https://github.com/example-candidate",
        "education": [
            {
                "degree": "M.S. Software Engineering",
                "institution": "Imperial College London",
                "period": "2018 - 2020",
                "score": "Distinction",
            }
        ],
    },
    "total_experience_years": 4,
    "current_role": "Frontend Engineer",
    "current_company": "Monzo",
    "skills": ["React", "TypeScript", "C++", "GraphQL", "Docker"],
    "certifications": ["AWS Certified Developer"],
    "experience": [
        {
            "company": "Monzo",
            "location": "London, UK",
            "period": "2022 - Present",
            "roles": [
                {
                    "title": "Frontend Engineer",
                    "period": "2022 - Present",
                    "bullets": ["Built accessible React & TypeScript banking flows for 100% of retail users."],
                }
            ],
        }
    ],
    "highlights": ["Reduced bundle size by 38% and improved Lighthouse score to 98."],
}

SYNTHETIC_CRITERIA = {
    "target_roles": ["Frontend Engineer", "Full Stack Developer"],
    "locations": ["London", "Remote"],
    "target_companies": ["Stripe", "Vercel"],
    "expected_salary": "£85k - £110k",
    "salary_currency": "GBP",
    "match_score_threshold": 60,
}


class TestCoreEngines(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_job_scorer_generalized_for_any_domain(self):
        scorer = JobScorer(SYNTHETIC_CRITERIA, SYNTHETIC_PROFILE)
        job_match = JobListing(
            id="STR-1",
            title="Senior Frontend Engineer",
            company="Stripe",
            location="London, UK",
            url="https://stripe.com/jobs/1",
            source="Greenhouse",
            posted_date="Today",
            description="We need React, TypeScript, GraphQL, and Docker expertise.",
        )
        scored = scorer.evaluate_and_score(job_match)
        self.assertGreaterEqual(scored.match_score, 90)
        self.assertEqual(scored.target_track, "software_engineering")

        job_mismatch = JobListing(
            id="OTH-1",
            title="Warehouse Forklift Operator",
            company="Other Corp",
            location="Tokyo, Japan",
            url="https://example.com/1",
            source="Board",
            posted_date="Today",
            description="Operate heavy machinery in warehouse logistics.",
        )
        scored_low = scorer.evaluate_and_score(job_mismatch)
        self.assertLess(scored_low.match_score, 30)

    def test_ats_analyzer_uses_actual_jd(self):
        jd = "Looking for a React and TypeScript developer with Kubernetes, Terraform, and GraphQL experience."
        gap = ATSAnalyzer.analyze_gap(jd, SYNTHETIC_PROFILE["skills"])
        self.assertIn("react", gap["matched_keywords"])
        self.assertIn("typescript", gap["matched_keywords"])
        self.assertIn("graphql", gap["matched_keywords"])
        self.assertIn("kubernetes", gap["suggested_emphasis"])
        self.assertIn("terraform", gap["suggested_emphasis"])
        # Ensure no hardcoded analytics leakage
        self.assertNotIn("Power BI", gap["suggested_emphasis"])
        self.assertNotIn("SQL Joins", gap["suggested_emphasis"])

    def test_resume_generator_escaping_and_dynamic_fields(self):
        job = JobListing(
            id="VER-101",
            title="Full Stack <Engineer> & Lead",
            company="Vercel & Co",
            location="Remote",
            url="https://vercel.com/jobs/101",
            source="Greenhouse",
            posted_date="Today",
            description="React TypeScript GraphQL",
        )
        gen = ResumeGenerator(self.tmp_dir.name, self.tmp_dir.name, SYNTHETIC_PROFILE)
        assets = gen.generate_tailored_resume(job)

        with open(assets["html_path"], "r", encoding="utf-8") as f:
            html_out = f.read()
        self.assertIn("Taylor &amp; Morgan", html_out)
        self.assertIn("Imperial College London", html_out)
        self.assertNotIn("<Engineer>", html_out)  # XSS-escaped

        with open(assets["tex_path"], "r", encoding="utf-8") as f:
            tex_out = f.read()
        self.assertIn(r"Taylor \& Morgan", tex_out)
        self.assertIn(r"100\%", tex_out)

    def test_alumni_referral_finder_dynamic_affiliations(self):
        job = JobListing(
            id="STR-9",
            title="Frontend Engineer",
            company="Stripe",
            location="London",
            url="https://stripe.com/jobs/9",
            source="Greenhouse",
            posted_date="Today",
        )
        finder = AlumniReferralFinder(SYNTHETIC_PROFILE)
        pack = finder.get_full_referral_pack(job)
        self.assertIn("Imperial+College+London", pack["links"]["college_alumni_search"])
        self.assertIn("Monzo", pack["links"]["company_alumni_search"])
        self.assertIn("Imperial College London", pack["messages"]["college_alum"])
        self.assertIn("Monzo", pack["messages"]["company_alum"])

    def test_interview_cheat_sheet_and_linkedin_optimizer(self):
        job = JobListing(
            id="STR-2",
            title="Frontend Engineer",
            company="Stripe",
            location="London",
            url="https://stripe.com/jobs/2",
            source="Greenhouse",
            posted_date="Today",
            target_track="software_engineering",
        )
        cs_gen = InterviewCheatSheetGenerator(SYNTHETIC_PROFILE, self.tmp_dir.name)
        cs = cs_gen.generate_cheat_sheet(job)
        with open(cs["md_path"], "r", encoding="utf-8") as f:
            md_txt = f.read()
        self.assertIn("Taylor & Morgan", md_txt)
        self.assertIn("Monzo", md_txt)

        li = LinkedInOptimizer(SYNTHETIC_PROFILE, SYNTHETIC_CRITERIA).generate_recommendations()
        self.assertTrue(len(li["headlines"]) >= 2)
        self.assertIn("Frontend Engineer", li["headlines"][0]["headline"])

    def test_dynamic_role_pattern(self):
        pat = _build_role_pattern(["UX Designer", "Product Manager"])
        self.assertIsNotNone(pat.search("Senior Product Manager"))
        self.assertIsNotNone(pat.search("Staff UX Designer"))
        self.assertIsNone(pat.search("Accountant"))

    def test_db_and_tracker_isolation(self):
        db = CareerDB(
            db_path=os.path.join(self.tmp_dir.name, "v.db"),
            json_path=os.path.join(self.tmp_dir.name, "a.json"),
            csv_path=os.path.join(self.tmp_dir.name, "a.csv"),
        )
        db.upsert_job({
            "id": "J-1",
            "company": "Stripe",
            "title": "Frontend Engineer",
            "location": "Remote",
            "url": "https://stripe.com/1",
            "salary": "$140k",
            "description": "React TypeScript",
            "match_score": 88,
            "match_reasons": ["Target role"],
        })
        self.assertEqual(len(db.get_jobs(min_score=80)), 1)
        db.clear_discovered_jobs()
        self.assertEqual(len(db.get_jobs()), 0)

        tracker = ApplicationTracker(os.path.join(self.tmp_dir.name, "trk.json"))
        tracker.add_or_update_job("J-1", "Stripe", "Frontend Engineer", "https://stripe.com/1")
        tracker.update_status("J-1", "Applied", "Submitted")
        csv_out = tracker.export_csv(os.path.join(self.tmp_dir.name, "trk.csv"))
        self.assertTrue(os.path.exists(csv_out))


if __name__ == "__main__":
    unittest.main()
