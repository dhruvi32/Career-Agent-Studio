"""
Global Multi-Industry Company Career Scraper.
Aggregates live open roles matching any user's target roles across:
- Greenhouse public board APIs
- Lever public board APIs
- Arbeitnow public tech/business board API
- Remotive public remote job board API
"""
import html
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Pattern
from .base import JobListing
from .date_utils import parse_posted_date

_ROLE_STOP_WORDS = {
    "senior", "sr", "junior", "jr", "lead", "principal", "staff", "associate",
    "intern", "entry", "level", "mid", "i", "ii", "iii", "iv", "and", "or",
    "of", "for", "the", "in", "to", "with", "specialist",
}

DEFAULT_GREENHOUSE_BOARDS = [
    "stripe", "mongodb", "datadog", "okta", "elastic", "inmobi", "gitlab",
    "cloudflare", "airbnb", "pinterest", "reddit", "twilio", "coinbase", "canonical",
    "figma", "notion", "vercel", "linear", "databricks",
]

DEFAULT_LEVER_BOARDS = ["spotify", "netflix", "palantir"]


def _strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = html.unescape(raw_html)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _build_role_pattern(target_roles: List[str]) -> Pattern[str]:
    phrases: List[str] = []
    keywords: List[str] = []
    for role in target_roles:
        clean = role.strip()
        if not clean:
            continue
        phrases.append(re.escape(clean))
        for tok in re.split(r"[\s/,&-]+", clean.lower()):
            if len(tok) >= 2 and tok not in _ROLE_STOP_WORDS:
                keywords.append(re.escape(tok))

    if not phrases and not keywords:
        return re.compile(r".*")

    all_terms = list(dict.fromkeys(phrases + keywords))
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(all_terms) + r")(?![A-Za-z0-9])", re.IGNORECASE)


class GlobalATSScraper:
    def __init__(self, criteria: Dict):
        if "search_criteria" in criteria and isinstance(criteria["search_criteria"], dict):
            merged = dict(criteria)
            merged.update(criteria["search_criteria"])
            self.criteria = merged
        else:
            self.criteria = criteria
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        }
        self.target_roles = self.criteria.get("target_roles") or ["Software Engineer", "Data Analyst"]
        self.role_pattern = _build_role_pattern(self.target_roles)

    def _target_board_slugs(self, defaults: List[str]) -> List[str]:
        slugs: List[str] = []
        for comp in self.criteria.get("target_companies", []):
            slug = re.sub(r"[^a-z0-9]", "", comp.lower())
            if slug and slug not in slugs and len(slug) >= 3:
                slugs.append(slug)
        for d in defaults:
            if d not in slugs:
                slugs.append(d)
        return slugs[:24]

    def _fetch_single_greenhouse_board(self, board: str) -> List[JobListing]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
        board_results: List[JobListing] = []
        try:
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=5) as response:
                data = json.loads(response.read().decode("utf-8", errors="ignore"))
                for job in data.get("jobs", []):
                    title = job.get("title", "")
                    if not self.role_pattern.search(title):
                        continue
                    raw_id = str(job.get("id"))
                    apply_url = job.get("absolute_url")
                    if not apply_url:
                        continue
                    location_str = (job.get("location") or {}).get("name", "Remote / Global")
                    raw_content = job.get("content", "")
                    desc = _strip_html(raw_content)[:5000] if raw_content else f"{title} at {board.title()}."
                    p_date, p_at = parse_posted_date(job.get("updated_at") or job.get("first_published"))
                    board_results.append(JobListing(
                        id=f"GH-{board.upper()[:4]}-{raw_id}",
                        title=title,
                        company=board.title(),
                        location=location_str,
                        url=apply_url,
                        source="Greenhouse Official ATS",
                        posted_date=p_date,
                        posted_at=p_at,
                        salary_range="Not Disclosed",
                        description=desc or title,
                    ))
        except Exception:
            pass
        return board_results

    def fetch_live_greenhouse_jobs(self) -> List[JobListing]:
        target_boards = self._target_board_slugs(DEFAULT_GREENHOUSE_BOARDS)
        results: List[JobListing] = []
        seen_urls = set()

        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(self._fetch_single_greenhouse_board, b) for b in target_boards]
            for future in as_completed(futures):
                try:
                    for job in future.result():
                        if job.url not in seen_urls:
                            seen_urls.add(job.url)
                            results.append(job)
                except Exception:
                    pass
        return results

    def fetch_live_lever_jobs(self) -> List[JobListing]:
        target_lever = self._target_board_slugs(DEFAULT_LEVER_BOARDS)[:8]
        results: List[JobListing] = []
        seen_urls = set()

        for comp in target_lever:
            url = f"https://api.lever.co/v0/postings/{comp}?mode=json"
            try:
                req = urllib.request.Request(url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=4) as response:
                    postings = json.loads(response.read().decode("utf-8", errors="ignore"))
                    if not isinstance(postings, list):
                        continue
                    for post in postings:
                        title = post.get("text", "")
                        if not self.role_pattern.search(title):
                            continue
                        apply_url = post.get("hostedUrl", "")
                        post_id = post.get("id", "")
                        if not apply_url or apply_url in seen_urls:
                            continue
                        seen_urls.add(apply_url)
                        categories = post.get("categories", {})
                        location_str = categories.get("location", "Remote / Global")
                        desc = (post.get("descriptionPlain", "") or _strip_html(post.get("description", "")) or title)[:5000]
                        p_date, p_at = parse_posted_date(post.get("createdAt"))
                        results.append(JobListing(
                            id=f"LEV-{comp.upper()[:4]}-{post_id[:8]}",
                            title=title,
                            company=comp.title(),
                            location=location_str,
                            url=apply_url,
                            source="Lever Official ATS",
                            posted_date=p_date,
                            posted_at=p_at,
                            salary_range="Not Disclosed",
                            description=desc,
                        ))
            except Exception:
                continue
        return results

    def fetch_live_arbeitnow_jobs(self) -> List[JobListing]:
        url = "https://www.arbeitnow.com/api/job-board-api"
        results: List[JobListing] = []
        try:
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=4) as response:
                data = json.loads(response.read().decode("utf-8", errors="ignore"))
                for item in data.get("data", [])[:50]:
                    title = item.get("title", "")
                    if not self.role_pattern.search(title):
                        continue
                    slug = item.get("slug", "")
                    job_url = item.get("url", "")
                    company = item.get("company_name", "Hiring Company")
                    raw_loc = (item.get("location") or "").strip()
                    if item.get("remote"):
                        location = f"Remote ({raw_loc})" if raw_loc and "remote" not in raw_loc.lower() else (raw_loc or "Remote")
                    else:
                        location = raw_loc or "Remote"
                    desc = _strip_html(item.get("description", ""))[:5000] or f"{title} at {company}"
                    p_date, p_at = parse_posted_date(item.get("created_at"))
                    results.append(JobListing(
                        id=f"ABN-{slug[:16].upper()}",
                        title=title,
                        company=company,
                        location=location,
                        url=job_url,
                        source="Arbeitnow Verified Board",
                        posted_date=p_date,
                        posted_at=p_at,
                        salary_range="Not Disclosed",
                        description=desc,
                    ))
        except Exception:
            pass
        return results

    def fetch_live_remotive_jobs(self) -> List[JobListing]:
        """Queries Remotive public remote jobs API for the user's primary target role."""
        results: List[JobListing] = []
        if not self.target_roles:
            return results
        query = urllib.parse.quote_plus(self.target_roles[0])
        url = f"https://remotive.com/api/remote-jobs?search={query}&limit=15"
        try:
            req = urllib.request.Request(url, headers=self.headers)
            with urllib.request.urlopen(req, timeout=4) as response:
                data = json.loads(response.read().decode("utf-8", errors="ignore"))
                for item in data.get("jobs", [])[:15]:
                    title = item.get("title", "")
                    if not title:
                        continue
                    jid = str(item.get("id", ""))
                    company = item.get("company_name", "Remote Company")
                    job_url = item.get("url", "")
                    if not job_url:
                        continue
                    loc = item.get("candidate_required_location", "Remote") or "Remote"
                    salary = item.get("salary", "") or "Not Disclosed"
                    desc = _strip_html(item.get("description", ""))[:5000] or title
                    p_date, p_at = parse_posted_date(item.get("publication_date"))
                    results.append(JobListing(
                        id=f"REM-{jid}",
                        title=title,
                        company=company,
                        location=f"Remote ({loc})" if "remote" not in loc.lower() else loc,
                        url=job_url,
                        source="Remotive Remote Board",
                        posted_date=p_date,
                        posted_at=p_at,
                        salary_range=salary,
                        description=desc,
                    ))
        except Exception:
            pass
        return results

    def get_global_openings(self) -> List[JobListing]:
        all_jobs: List[JobListing] = []
        seen_urls = set()

        for fetcher in (
            self.fetch_live_greenhouse_jobs,
            self.fetch_live_lever_jobs,
            self.fetch_live_arbeitnow_jobs,
            self.fetch_live_remotive_jobs,
        ):
            for j in fetcher():
                if j.url not in seen_urls:
                    seen_urls.add(j.url)
                    all_jobs.append(j)
        return all_jobs
