"""
Direct Enterprise Career Portal Connector.
Fetches live individual job openings from official public career APIs
adapted to the user's target roles and preferred regions.
"""
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional
from .base import JobListing
from .date_utils import parse_posted_date


def _infer_amazon_country(locations: Optional[List[str]]) -> str:
    if not locations:
        return ""
    loc_blob = " ".join(locations).lower()
    if any(k in loc_blob for k in ("india", "bengaluru", "bangalore", "pune", "hyderabad", "mumbai", "gurugram", "gurgaon", "chennai", "noida", "delhi", "gujarat", "ahmedabad")):
        return "IND"
    if any(k in loc_blob for k in ("usa", "united states", "seattle", "new york", "nyc", "san francisco", "austin", "boston", "chicago", "california", "texas")):
        return "USA"
    if any(k in loc_blob for k in ("uk", "united kingdom", "london", "manchester")):
        return "GBR"
    if any(k in loc_blob for k in ("canada", "toronto", "vancouver", "montreal")):
        return "CAN"
    if any(k in loc_blob for k in ("germany", "berlin", "munich")):
        return "DEU"
    if any(k in loc_blob for k in ("australia", "sydney", "melbourne")):
        return "AUS"
    return ""


class TargetCompanyScraper:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        }

    def _fetch_single_query(self, query_str: str, country_code: str = "") -> List[JobListing]:
        params = {"base_query": query_str, "result_limit": 15, "sort": "recent"}
        if country_code:
            params["country"] = country_code
        url = f"https://www.amazon.jobs/en/search.json?{urllib.parse.urlencode(params)}"
        query_results: List[JobListing] = []
        try:
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=5) as r:
                data = json.loads(r.read().decode("utf-8", errors="ignore"))
                for j in data.get("jobs", []):
                    jid = str(j.get("id_icims") or "")
                    if not jid:
                        continue
                    title = j.get("title", "")
                    loc = j.get("location", "Global")
                    apply_url = f"https://www.amazon.jobs/en/jobs/{jid}"
                    basic_qual = j.get("basic_qualifications", "") or ""
                    pref_qual = j.get("preferred_qualifications", "") or ""
                    raw_desc = (j.get("description", "") or "").strip()
                    qual_blob = f"{basic_qual} {pref_qual}".strip()
                    desc = f"{raw_desc} {qual_blob}".strip()[:5000] if (raw_desc or qual_blob) else title

                    p_date, p_at = parse_posted_date(j.get("posted_date", "Today") or "Today")
                    query_results.append(JobListing(
                        id=f"AMZN-{jid}",
                        title=title,
                        company="Amazon",
                        location=loc,
                        url=apply_url,
                        source="Amazon Official Jobs Portal",
                        posted_date=p_date,
                        posted_at=p_at,
                        salary_range="Not Disclosed",
                        description=desc or title,
                    ))
        except Exception:
            pass
        return query_results

    def fetch_live_amazon_jobs(
        self,
        target_roles: Optional[List[str]] = None,
        locations: Optional[List[str]] = None,
    ) -> List[JobListing]:
        """Fetches live job postings from Amazon's public jobs API for user roles & regions."""
        queries = [r.strip() for r in (target_roles or ["Software Engineer", "Data Analyst"]) if r.strip()][:4]
        country_code = _infer_amazon_country(locations)

        results: List[JobListing] = []
        seen_ids = set()

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(self._fetch_single_query, q, country_code) for q in queries]
            for future in as_completed(futures):
                try:
                    for job in future.result():
                        if job.id not in seen_ids:
                            seen_ids.add(job.id)
                            results.append(job)
                except Exception:
                    pass

        return results
