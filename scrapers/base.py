"""
Base models and utilities for job scrapers.
"""
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional
import hashlib


@dataclass
class JobListing:
    id: str
    title: str
    company: str
    location: str
    url: str
    source: str
    posted_date: str
    posted_at: str = ""
    description: str = ""
    salary_range: str = "Not Disclosed"
    match_score: int = 0
    match_reasons: Optional[List[str]] = None
    target_track: str = "general"

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def generate_id(cls, company: str, title: str, location: str) -> str:
        raw = f"{company.strip().lower()}_{title.strip().lower()}_{location.strip().lower()}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]
