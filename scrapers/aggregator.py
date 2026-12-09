"""
Master Job Aggregator.
Combines live job openings tailored to any user's target roles, preferred locations,
and target companies from official ATS boards, remote boards, Amazon Jobs, and LinkedIn.
"""
from typing import Dict, List, Optional
from .base import JobListing
from .date_utils import parse_posted_date
from .eligibility import infer_user_country, is_job_eligible
from .linkedin_scraper import LinkedInScraper
from .company_boards import TargetCompanyScraper
from .ats_global_scraper import GlobalATSScraper


class JobAggregator:
    def __init__(self, criteria: Dict, profile: Optional[Dict] = None):
        if "search_criteria" in criteria and isinstance(criteria["search_criteria"], dict):
            merged = dict(criteria)
            merged.update(criteria["search_criteria"])
            self.criteria = merged
        else:
            self.criteria = criteria
        self.profile = profile or {}
        self.linkedin_scraper = LinkedInScraper()
        self.company_scraper = TargetCompanyScraper()
        self.global_ats_scraper = GlobalATSScraper(self.criteria)

    def _add_if_eligible(self, job: JobListing, results: List[JobListing], seen_ids: set, seen_urls: set) -> None:
        if job.id in seen_ids or job.url in seen_urls:
            return
        eligible, _ = is_job_eligible(job, self.criteria, self.profile)
        if not eligible:
            return
        if not job.posted_at:
            p_date, p_at = parse_posted_date(job.posted_date)
            if p_at:
                job.posted_date = p_date
                job.posted_at = p_at
        seen_ids.add(job.id)
        seen_urls.add(job.url)
        results.append(job)

    def aggregate(self) -> List[JobListing]:
        results: List[JobListing] = []
        seen_ids = set()
        seen_urls = set()

        target_roles = [r.strip() for r in self.criteria.get("target_roles", ["Software Engineer", "Data Analyst"]) if r.strip()]
        target_locations = [l.strip() for l in self.criteria.get("locations", ["Remote"]) if l.strip()]
        if not target_roles:
            target_roles = ["Software Engineer"]
        if not target_locations:
            target_locations = ["Remote"]

        user_country = infer_user_country(self.criteria, self.profile)
        amazon_locations = list(target_locations)
        if user_country != "global" and user_country not in " ".join(amazon_locations).lower():
            amazon_locations.append(user_country)

        # 1. Amazon Official Jobs API (matching user roles & regions)
        for job in self.company_scraper.fetch_live_amazon_jobs(target_roles, amazon_locations):
            self._add_if_eligible(job, results, seen_ids, seen_urls)

        # 2. Greenhouse, Lever, Arbeitnow & Remotive ATS Boards
        for job in self.global_ats_scraper.get_global_openings():
            self._add_if_eligible(job, results, seen_ids, seen_urls)

        # 3. LinkedIn Live Jobs (direct individual postings only)
        for role in target_roles[:3]:
            for loc in target_locations[:2]:
                for job in self.linkedin_scraper.fetch_jobs(role, loc, limit=4):
                    self._add_if_eligible(job, results, seen_ids, seen_urls)

        results.sort(key=lambda j: (j.posted_at or "", j.match_score), reverse=True)
        return results
