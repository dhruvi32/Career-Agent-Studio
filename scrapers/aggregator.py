"""
Master Job Aggregator.
Combines live job openings tailored to any user's target roles, preferred locations,
and target companies from official ATS boards, remote boards, Amazon Jobs, and LinkedIn.
"""
from typing import Dict, List
from .base import JobListing
from .linkedin_scraper import LinkedInScraper
from .company_boards import TargetCompanyScraper
from .ats_global_scraper import GlobalATSScraper


class JobAggregator:
    def __init__(self, criteria: Dict):
        if "search_criteria" in criteria and isinstance(criteria["search_criteria"], dict):
            merged = dict(criteria)
            merged.update(criteria["search_criteria"])
            self.criteria = merged
        else:
            self.criteria = criteria
        self.linkedin_scraper = LinkedInScraper()
        self.company_scraper = TargetCompanyScraper()
        self.global_ats_scraper = GlobalATSScraper(self.criteria)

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

        # 1. Amazon Official Jobs API (matching user roles & regions)
        for job in self.company_scraper.fetch_live_amazon_jobs(target_roles, target_locations):
            if job.id not in seen_ids and job.url not in seen_urls:
                seen_ids.add(job.id)
                seen_urls.add(job.url)
                results.append(job)

        # 2. Greenhouse, Lever, Arbeitnow & Remotive ATS Boards
        for job in self.global_ats_scraper.get_global_openings():
            if job.id not in seen_ids and job.url not in seen_urls:
                seen_ids.add(job.id)
                seen_urls.add(job.url)
                results.append(job)

        # 3. LinkedIn Live Jobs & 1-Click Pre-Filtered Searches
        for role in target_roles[:3]:
            for loc in target_locations[:2]:
                for job in self.linkedin_scraper.fetch_jobs(role, loc, limit=4):
                    if job.id not in seen_ids and job.url not in seen_urls:
                        seen_ids.add(job.id)
                        seen_urls.add(job.url)
                        results.append(job)

        return results
