"""
Public LinkedIn Job Scraper using the LinkedIn Guest API endpoint.
Does not require login credentials or cookies.
"""
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import List
from .base import JobListing


class LinkedInHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.jobs = []
        self.in_card = False
        self.current_job = {}
        self.capture_text = None

    def handle_starttag(self, tag, attrs):
        attr_dict = dict(attrs)
        if tag == "li":
            self.current_job = {}
            self.in_card = True
            urn = attr_dict.get("data-entity-urn", "")
            if "jobPosting:" in urn:
                self.current_job["job_id"] = "LI-" + urn.split("jobPosting:")[-1]
        elif tag == "h3" and "base-search-card__title" in attr_dict.get("class", ""):
            self.capture_text = "title"
        elif tag == "h4" and "base-search-card__subtitle" in attr_dict.get("class", ""):
            self.capture_text = "company"
        elif tag == "span" and "job-search-card__location" in attr_dict.get("class", ""):
            self.capture_text = "location"
        elif tag == "time" and "job-search-card__listdate" in attr_dict.get("class", ""):
            self.current_job["posted_date"] = attr_dict.get("datetime", "Recently")
            self.capture_text = "posted_date"
        elif tag == "a" and "base-card__full-link" in attr_dict.get("class", ""):
            raw_url = attr_dict.get("href", "")
            clean_url = raw_url.split("?")[0] if "?" in raw_url else raw_url
            self.current_job["url"] = clean_url
            if not self.current_job.get("job_id"):
                match = re.search(r"-(\d+)(?:\?|$)", raw_url)
                if match:
                    self.current_job["job_id"] = f"LI-{match.group(1)}"

    def handle_endtag(self, tag):
        if tag == "li" and self.in_card:
            if self.current_job.get("title") and self.current_job.get("company"):
                self.jobs.append(self.current_job)
            self.current_job = {}
            self.in_card = False
        self.capture_text = None

    def handle_data(self, data):
        cleaned = data.strip()
        if cleaned and self.capture_text and self.in_card:
            self.current_job[self.capture_text] = cleaned
            self.capture_text = None


class LinkedInScraper:
    BASE_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"

    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

    def fetch_jobs(self, keywords: str, location: str, limit: int = 10) -> List[JobListing]:
        params = {
            "keywords": keywords,
            "location": location,
            "f_TPR": "r86400",
            "start": 0,
        }
        url = f"{self.BASE_URL}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers=self.headers)

        results: List[JobListing] = []
        try:
            with urllib.request.urlopen(req, timeout=3) as response:
                html_text = response.read().decode("utf-8", errors="ignore")
                parser = LinkedInHTMLParser()
                parser.feed(html_text)
                for item in parser.jobs[:limit]:
                    job_id = item.get("job_id") or f"LI-{JobListing.generate_id(item.get('company', ''), item.get('title', ''), item.get('location', ''))[:8].upper()}"
                    results.append(JobListing(
                        id=job_id,
                        title=item.get("title", ""),
                        company=item.get("company", ""),
                        location=item.get("location", location),
                        url=item.get("url", "https://www.linkedin.com/jobs"),
                        source="LinkedIn",
                        posted_date=item.get("posted_date", "Today"),
                        salary_range="Not Disclosed",
                        description=f"{item.get('title', '')} at {item.get('company', '')} ({item.get('location', location)}).",
                    ))
        except Exception:
            pass

        if not results:
            # Direct 1-click pre-filtered LinkedIn Live Search link when guest endpoint is rate-limited or offline
            safe_query = urllib.parse.quote_plus(keywords)
            safe_loc = urllib.parse.quote_plus(location)
            live_url = f"https://www.linkedin.com/jobs/search/?keywords={safe_query}&location={safe_loc}&f_TPR=r86400"
            job_id = f"LI-LIVE-{JobListing.generate_id('LinkedIn', keywords, location)[:8].upper()}"
            results.append(JobListing(
                id=job_id,
                title=f"{keywords} (Live Postings in Past 24h)",
                company="LinkedIn Live Search",
                location=location,
                url=live_url,
                source="LinkedIn 1-Click Live Search",
                posted_date="Today (Last 24h)",
                salary_range="See Listing",
                description=f"Direct live search for {keywords} openings in {location} posted in the past 24 hours.",
            ))
        return results
