"""
Unit Tests for Generalized Scoring, ATS Analysis, Resume Generation,
Interview Cheat-Sheets, Alumni Referrals, LinkedIn Optimizer & Scraper Pattern.
"""
import os
import sys
import tempfile
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from alumni.referral_finder import AlumniReferralFinder
from linkedin.optimizer import LinkedInOptimizer
from matcher.ats_analyzer import ATSAnalyzer
from matcher.scorer import JobScorer
from prep.interview_cheat_sheet import InterviewCheatSheetGenerator
from resume.generator import ResumeGenerator
from scrapers.ats_global_scraper import GlobalATSScraper, _build_role_pattern
from scrapers.base import JobListing
from tracker import ApplicationTracker


def _sample_profile():
    return {
        "personal": {
            "name": "Morgan Patel",
            "email": "morgan@example.com",
            "phone": "+44-7700-900123",
            "location": "London, UK",
            "linkedin_url": "https://linkedin.com/in/example-user-test",
            "github_url": "https://github.com/example-user-test",
            "education": [
                {
                    "degree": "M.Sc. Computer Science",
                    "institution": "University of Manchester",
                    "period": "2018 - 2019",
                    "score": "Distinction",
                }
            ],
        },
        "total_experience_years": 4,
        "current_role": "Frontend Engineer",
        "current_company": "Monzo",
        "skills": ["TypeScript", "React", "Next.js", "GraphQL", "C++", "Docker"],
        "certifications": ["AWS Certified Developer"],
        "experience": [
            {
                "company": "Monzo",
                "location": "London, UK",
                "period": "2021 - Present",
                "roles": [
                    {
                        "title": "Frontend Engineer",
                        "period": "2021 - Present",
                        "bullets": [
                            "Built accessible React & TypeScript banking flows serving 4M+ customers.",
                            "Improved Core Web Vitals LCP by 38% across checkout & onboarding.",
                        ],
                    }
                ],
            }
        ],
        "highlights": ["Built accessible React & TypeScript banking flows serving 4M+ customers."],
    }


def _sample_criteria():
    return {
        "target_roles": ["Frontend Engineer", "Full Stack Developer"],
        "locations": ["London", "Remote"],
        "target_companies": ["Stripe", "Datadog"],
        "expected_salary": "£80,000 - £100,000",
        "salary_currency": "GBP",
        "match_score_threshold": 60,
    }


class TestGeneralizedEngine(unittest.TestCase):
    def test_job_scorer_dynamic_roles_locations_and_skills(self):
        scorer = JobScorer(_sample_criteria(), _sample_profile())
        job = JobListing(
            id="STR-101",
            title="Senior Frontend Engineer",
            company="Stripe",
            location="London, United Kingdom",
            url="https://stripe.com/jobs/101",
            source="Greenhouse Official ATS",
            posted_date="Today",
            description="Looking for React, TypeScript, GraphQL, and Docker expertise.",
        )
        scored = scorer.evaluate_and_score(job)
        self.assertGreaterEqual(scored.match_score, 90)
        self.assertEqual(scored.target_track, "software_engineering")
        self.assertTrue(any("Frontend Engineer" in r for r in scored.match_reasons))

    def test_ats_analyzer_real_jd_gap(self):
        jd = "We seek a Frontend Engineer skilled in TypeScript, React, GraphQL, Kubernetes, and Terraform."
        res = ATSAnalyzer.analyze_gap(jd, ["TypeScript", "React", "GraphQL"])
        self.assertIn("typescript", res["matched_keywords"])
        self.assertIn("react", res["matched_keywords"])
        self.assertIn("kubernetes", res["suggested_emphasis"])
        self.assertIn("terraform", res["suggested_emphasis"])
        self.assertGreater(res["ats_score_pct"], 0)
        self.assertLess(res["ats_score_pct"], 100)

    def test_dynamic_scraper_role_pattern(self):
        pat = _build_role_pattern(["Product Manager", "UX Designer"])
        self.assertIsNotNone(pat.search("Senior Product Manager - Core"))
        self.assertIsNotNone(pat.search("Staff UX Designer"))
        self.assertIsNone(pat.search("Accountant"))

        pat_special = _build_role_pattern(["C++ Developer", "C# Engineer"])
        self.assertIsNotNone(pat_special.search("Senior C++ Developer"))
        self.assertIsNotNone(pat_special.search("Backend C# Engineer"))

        pat_empty = _build_role_pattern([])
        self.assertIsNotNone(pat_empty.search("Any Role"))

    def test_resume_generator_escapes_html_and_latex(self):
        profile = _sample_profile()
        profile["personal"]["name"] = "Morgan & <Patel>"
        job = JobListing(
            id="TEST-1",
            title="C++ & React Engineer",
            company="AT&T Labs",
            location="Remote",
            url="https://example.com/1",
            source="Portal",
            posted_date="Today",
            description="React TypeScript C++ 100% reliability",
        )
        with tempfile.TemporaryDirectory() as tmp:
            gen = ResumeGenerator("", tmp, profile)
            assets = gen.generate_tailored_resume(job)
            with open(assets["html_path"], encoding="utf-8") as fh:
                html_txt = fh.read()
            with open(assets["tex_path"], encoding="utf-8") as ft:
                tex_txt = ft.read()
            self.assertIn("Morgan &amp; &lt;Patel&gt;", html_txt)
            self.assertNotIn("<Patel>", html_txt)
            self.assertIn(r"AT\&T Labs", tex_txt)

    def test_alumni_referral_uses_user_university_and_company(self):
        finder = AlumniReferralFinder(_sample_profile())
        job = JobListing(
            id="JOB-9",
            title="Frontend Engineer",
            company="Datadog",
            location="Remote",
            url="https://datadoghq.com/jobs/9",
            source="Greenhouse",
            posted_date="Today",
        )
        pack = finder.get_full_referral_pack(job)
        self.assertIn("University+of+Manchester", pack["links"]["college_alumni_search"])
        self.assertIn("Monzo", pack["links"]["company_alumni_search"])
        self.assertIn("Morgan Patel", pack["messages"]["college_alum"])

    def test_interview_cheat_sheet_and_linkedin_optimizer(self):
        profile = _sample_profile()
        job = JobListing(
            id="JOB-10",
            title="Frontend Engineer",
            company="Stripe",
            location="London",
            url="https://stripe.com/10",
            source="Greenhouse",
            posted_date="Today",
            target_track="software_engineering",
        )
        with tempfile.TemporaryDirectory() as tmp:
            gen = InterviewCheatSheetGenerator(profile, tmp)
            cs = gen.generate_cheat_sheet(job)
            with open(cs["md_path"], encoding="utf-8") as f:
                md = f.read()
            self.assertIn("Morgan Patel", md)
            self.assertIn("Monzo", md)

        li = LinkedInOptimizer(profile, _sample_criteria()).generate_recommendations()
        self.assertTrue(len(li["headlines"]) >= 2)
        self.assertIn("Frontend Engineer", li["headlines"][0]["headline"])

    def test_tracker_atomic_backup_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = os.path.join(tmp, "apps.json")
            t1 = ApplicationTracker(storage_file=store)
            t1.add_or_update_job("J1", "Stripe", "Frontend Engineer", status="Applied")
            t1.add_or_update_job("J2", "Datadog", "React Engineer", status="Screening")
            # Corrupt primary file; backup (.bak) holds J1
            with open(store, "w", encoding="utf-8") as f:
                f.write("{CORRUPTED")
            t2 = ApplicationTracker(storage_file=store)
            self.assertIsNotNone(t2.get_application("J1"))

    def test_scorer_experience_salary_certs_and_company_priority(self):
        profile = _sample_profile()
        profile["total_experience_years"] = 1.5
        profile["skills"] = ["Java", "SQL"]
        profile["certifications"] = ["AWS Certified Developer"]
        criteria = {
            "target_roles": ["Backend Engineer"],
            "locations": ["Remote"],
            "target_companies": ["Comp1", "Comp2", "Comp3", "Comp4", "Comp5", "Comp6"],
            "min_experience_years": 0,
            "max_experience_years": 2,
            "expected_salary": "$120k - $140k",
            "salary_currency": "USD",
        }
        scorer = JobScorer(criteria, profile)

        # 1. Job requiring 10+ yrs exp and JavaScript (not Java) should be penalized & not falsely match Java
        senior_job = JobListing(
            id="SR-1",
            title="Backend Engineer",
            company="Other",
            location="Remote",
            url="https://example.com/sr",
            source="Board",
            posted_date="Today",
            salary_range="$70k - $80k",
            description="Requires 10+ years of experience in JavaScript and Go.",
        )
        scored_sr = scorer.evaluate_and_score(senior_job)
        self.assertTrue(any("Requires 10+ yrs" in r for r in scored_sr.match_reasons))
        self.assertTrue(any("below expected" in r for r in scored_sr.match_reasons))
        self.assertFalse(any("Java" in r for r in scored_sr.match_reasons))

        # 2. Job fitting experience, certification, and salary gets boosted
        fit_job = JobListing(
            id="FIT-1",
            title="Backend Engineer",
            company="Comp6",
            location="Remote",
            url="https://example.com/fit",
            source="Board",
            posted_date="Today",
            salary_range="$130k - $150k",
            description="2 years of experience with Java, SQL, and AWS Certified Developer preferred.",
        )
        scored_fit = scorer.evaluate_and_score(fit_job)
        self.assertGreaterEqual(scored_fit.match_score, 90)
        self.assertTrue(any("Credential match" in r for r in scored_fit.match_reasons))
        self.assertTrue(any("Compensation aligns" in r for r in scored_fit.match_reasons))

        # 3. User target companies come first and aren't truncated after 19 defaults
        scraper = GlobalATSScraper({"search_criteria": criteria})
        slugs = scraper._target_board_slugs(["stripe", "mongodb", "datadog", "okta", "elastic", "gitlab"] * 4)
        self.assertEqual(slugs[:6], ["comp1", "comp2", "comp3", "comp4", "comp5", "comp6"])


if __name__ == "__main__":
    unittest.main()
