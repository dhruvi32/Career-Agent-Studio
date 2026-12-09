"""
Local Embedded SQLite Database for Career Agent Studio.
Uses Python's standard library sqlite3 for ACID persistence, high speed, and zero dependencies.
Includes automatic bidirectional synchronization with applications.json and applications.csv.
"""
import csv
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Union
from scrapers.date_utils import parse_posted_date

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNTIME_BASE = os.path.abspath(os.environ.get("CAREER_AGENT_HOME") or BASE_DIR)
DATA_DIR = os.path.join(RUNTIME_BASE, "data")
DB_PATH = os.path.join(DATA_DIR, "career_vault.db")
JSON_PATH = os.path.join(DATA_DIR, "applications.json")
CSV_PATH = os.path.join(DATA_DIR, "applications.csv")


class CareerDB:
    def __init__(self, db_path: str = DB_PATH, json_path: str = JSON_PATH, csv_path: str = CSV_PATH):
        self.db_path = db_path
        self.json_path = json_path
        self.csv_path = csv_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()
        self._import_from_json_if_empty()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                company TEXT NOT NULL,
                title TEXT NOT NULL,
                location TEXT,
                url TEXT NOT NULL,
                salary TEXT,
                description TEXT,
                match_score INTEGER DEFAULT 0,
                match_reasons TEXT,
                target_track TEXT,
                source TEXT,
                posted_date TEXT,
                posted_at TEXT DEFAULT '',
                discovered_date TEXT,
                is_dismissed INTEGER DEFAULT 0
            )
            """)
            # Backfill columns if upgrading an older DB file
            cursor.execute("PRAGMA table_info(jobs)")
            cols = {row["name"] for row in cursor.fetchall()}
            if "description" not in cols:
                cursor.execute("ALTER TABLE jobs ADD COLUMN description TEXT DEFAULT ''")
            if "posted_at" not in cols:
                cursor.execute("ALTER TABLE jobs ADD COLUMN posted_at TEXT DEFAULT ''")

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                job_id TEXT PRIMARY KEY,
                company TEXT NOT NULL,
                title TEXT NOT NULL,
                location TEXT,
                url TEXT NOT NULL,
                salary TEXT,
                status TEXT NOT NULL DEFAULT 'Identified',
                date_added TEXT,
                last_updated TEXT,
                interview_date TEXT,
                notes TEXT,
                status_history TEXT
            )
            """)
            conn.commit()

    def _import_from_json_if_empty(self):
        """Pre-populates DB from existing applications.json if table is empty."""
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as count FROM applications")
            count = cursor.fetchone()["count"]
        if count == 0 and os.path.exists(self.json_path):
            try:
                with open(self.json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for job_id, app in data.items():
                        self.add_or_update_application(
                            job_id=job_id,
                            company=app.get("company", ""),
                            title=app.get("title", ""),
                            url=app.get("url", ""),
                            location=app.get("location", ""),
                            salary=app.get("salary", ""),
                            status=app.get("status", "Identified"),
                            notes=app.get("notes", ""),
                            status_history=app.get("status_history", []),
                            date_added=app.get("date_added", ""),
                            last_updated=app.get("last_updated", ""),
                        )
            except Exception:
                pass

    # ==========================================
    # Discovered Jobs Operations
    # ==========================================
    def upsert_job(self, job_dict: Dict) -> bool:
        """Inserts or updates a discovered job."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        reasons_str = json.dumps(job_dict.get("match_reasons", []))
        raw_posted_date = job_dict.get("posted_date", "Today")
        posted_at = job_dict.get("posted_at", "")
        if not posted_at:
            norm_date, posted_at = parse_posted_date(raw_posted_date)
            if posted_at and raw_posted_date in ("Today", "Today (Last 24h)", ""):
                raw_posted_date = norm_date
            elif posted_at:
                raw_posted_date = norm_date

        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO jobs (
                job_id, company, title, location, url, salary, description,
                match_score, match_reasons, target_track, source,
                posted_date, posted_at, discovered_date, is_dismissed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            ON CONFLICT(job_id) DO UPDATE SET
                title=excluded.title,
                location=excluded.location,
                url=excluded.url,
                salary=excluded.salary,
                description=excluded.description,
                match_score=excluded.match_score,
                match_reasons=excluded.match_reasons,
                target_track=excluded.target_track,
                posted_date=excluded.posted_date,
                posted_at=excluded.posted_at
            """, (
                job_dict.get("id") or job_dict.get("job_id"),
                job_dict.get("company", ""),
                job_dict.get("title", ""),
                job_dict.get("location", ""),
                job_dict.get("url", ""),
                job_dict.get("salary_range") or job_dict.get("salary", ""),
                job_dict.get("description", ""),
                job_dict.get("match_score", 0),
                reasons_str,
                job_dict.get("target_track", "general"),
                job_dict.get("source", "Live Scraper"),
                raw_posted_date,
                posted_at,
                now_str,
            ))
            conn.commit()
            return True

    def clear_discovered_jobs(self) -> None:
        """Clears non-dismissed discovered jobs before a fresh preference-based rescan."""
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM jobs WHERE is_dismissed = 0")
            conn.commit()

    def purge_ineligible_and_synthetic_jobs(self, criteria: Dict, profile: Optional[Dict] = None) -> int:
        """Removes synthetic LinkedIn search cards and any discovered jobs no longer eligible."""
        from scrapers.base import JobListing
        from scrapers.eligibility import is_job_eligible

        removed = 0
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM jobs WHERE job_id LIKE 'LI-LIVE-%' OR url LIKE '%linkedin.com/jobs/search%'")
            removed += cursor.rowcount

            cursor.execute("SELECT job_id, company, title, location, url, source, posted_date, description FROM jobs WHERE is_dismissed = 0")
            to_delete: List[str] = []
            for row in cursor.fetchall():
                job = JobListing(
                    id=row["job_id"],
                    title=row["title"],
                    company=row["company"],
                    location=row["location"] or "",
                    url=row["url"],
                    source=row["source"] or "",
                    posted_date=row["posted_date"] or "",
                    description=row["description"] or "",
                )
                eligible, _ = is_job_eligible(job, criteria, profile)
                if not eligible:
                    to_delete.append(row["job_id"])

            if to_delete:
                placeholders = ",".join("?" for _ in to_delete)
                cursor.execute(f"DELETE FROM jobs WHERE job_id IN ({placeholders})", to_delete)
                removed += cursor.rowcount
            conn.commit()
        return removed

    def get_available_companies(self) -> List[str]:
        """Returns sorted distinct companies for all non-dismissed jobs."""
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT company FROM jobs WHERE is_dismissed = 0 AND company != '' ORDER BY company ASC")
            return [row["company"] for row in cursor.fetchall()]

    def get_total_discovered_count(self) -> int:
        """Returns total count of non-dismissed discovered jobs."""
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as cnt FROM jobs WHERE is_dismissed = 0")
            return int(cursor.fetchone()["cnt"])

    def get_jobs(
        self,
        min_score: int = 0,
        search: str = "",
        company: Union[str, List[str]] = "",
        location: str = "",
        max_age_days: int = 0,
        sort: str = "newest",
    ) -> List[Dict]:
        """Retrieves discovered active jobs excluding dismissed ones."""
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM jobs WHERE is_dismissed = 0 AND match_score >= ?"
            params: List = [min_score]

            if search:
                query += " AND (title LIKE ? OR company LIKE ? OR location LIKE ? OR description LIKE ?)"
                term = f"%{search}%"
                params.extend([term, term, term, term])
            if company:
                if isinstance(company, (list, tuple, set)):
                    companies = [str(c).strip() for c in company if str(c).strip()]
                else:
                    companies = [c.strip() for c in str(company).split(",") if c.strip()]
                if len(companies) == 1:
                    query += " AND company = ?"
                    params.append(companies[0])
                elif len(companies) > 1:
                    placeholders = ",".join("?" for _ in companies)
                    query += f" AND company IN ({placeholders})"
                    params.extend(companies)
            if location:
                loc_clean = location.strip()
                city_part = loc_clean.split(",")[0].strip()
                aliases = {
                    "bengaluru": ["bengaluru", "bangalore"],
                    "bangalore": ["bengaluru", "bangalore"],
                    "new york": ["new york", "nyc"],
                    "nyc": ["new york", "nyc"],
                    "san francisco": ["san francisco", "sf", "bay area"],
                    "gurugram": ["gurugram", "gurgaon"],
                    "gurgaon": ["gurugram", "gurgaon"],
                }
                terms = list(dict.fromkeys([loc_clean, city_part] + aliases.get(city_part.lower(), [])))
                loc_clauses = " OR ".join("location LIKE ?" for _ in terms)
                query += f" AND ({loc_clauses})"
                params.extend(f"%{t}%" for t in terms)
            if max_age_days and max_age_days > 0:
                cutoff = (datetime.now() - timedelta(days=max_age_days)).strftime("%Y-%m-%dT00:00:00")
                query += " AND (posted_at >= ? OR (posted_at = '' AND discovered_date >= ?))"
                params.extend([cutoff, cutoff[:10]])

            if sort == "match":
                query += " ORDER BY match_score DESC, posted_at DESC, discovered_date DESC"
            else:
                query += " ORDER BY posted_at DESC, match_score DESC, discovered_date DESC"
            cursor.execute(query, params)
            rows = cursor.fetchall()

            result = []
            for r in rows:
                d = dict(r)
                try:
                    d["match_reasons"] = json.loads(d.get("match_reasons") or "[]")
                except Exception:
                    d["match_reasons"] = []
                result.append(d)
            return result

    def dismiss_job(self, job_id: str) -> bool:
        """Hides a job from the fresh jobs feed."""
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE jobs SET is_dismissed = 1 WHERE job_id = ?", (job_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ==========================================
    # Application Tracker Operations
    # ==========================================
    def add_or_update_application(
        self,
        job_id: str,
        company: str,
        title: str,
        url: str,
        location: str = "",
        salary: str = "",
        status: str = "Identified",
        notes: str = "",
        status_history: Optional[List[Dict]] = None,
        date_added: str = "",
        last_updated: str = "",
        interview_date: str = "",
    ) -> Dict:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        date_added = date_added or now_str
        last_updated = last_updated or now_str

        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM applications WHERE job_id = ?", (job_id,))
            existing = cursor.fetchone()

            if existing:
                history = json.loads(existing["status_history"] or "[]")
                if existing["status"] != status:
                    history.append({"status": status, "timestamp": now_str})
                existing_notes = existing["notes"] or ""
                new_notes = existing_notes
                if notes and notes not in existing_notes:
                    new_notes = f"{existing_notes}\n[{now_str}] {notes}".strip()

                cursor.execute("""
                UPDATE applications SET
                    company = ?,
                    title = ?,
                    url = ?,
                    location = ?,
                    salary = ?,
                    status = ?,
                    last_updated = ?,
                    interview_date = ?,
                    notes = ?,
                    status_history = ?
                WHERE job_id = ?
                """, (
                    company or existing["company"],
                    title or existing["title"],
                    url or existing["url"],
                    location or existing["location"],
                    salary or existing["salary"],
                    status,
                    now_str,
                    interview_date or existing["interview_date"],
                    new_notes,
                    json.dumps(history),
                    job_id,
                ))
            else:
                history = status_history or [{"status": status, "timestamp": now_str}]
                initial_note = f"[{now_str}] Added to tracker" + (f": {notes}" if notes else "")
                cursor.execute("""
                INSERT INTO applications (
                    job_id, company, title, location, url, salary,
                    status, date_added, last_updated, interview_date, notes, status_history
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    job_id, company, title, location, url, salary,
                    status, date_added, last_updated, interview_date,
                    initial_note, json.dumps(history),
                ))
            conn.commit()

        self.export_to_json_and_csv()
        return self.get_application(job_id)

    def get_application(self, job_id: str) -> Optional[Dict]:
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM applications WHERE job_id = ?", (job_id,))
            row = cursor.fetchone()
            if not row:
                return None
            d = dict(row)
            try:
                d["status_history"] = json.loads(d.get("status_history") or "[]")
            except Exception:
                d["status_history"] = []
            return d

    def get_all_applications(self, status: str = "", search: str = "") -> List[Dict]:
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM applications WHERE 1=1"
            params: List = []
            if status:
                query += " AND status = ?"
                params.append(status)
            if search:
                query += " AND (title LIKE ? OR company LIKE ? OR notes LIKE ?)"
                term = f"%{search}%"
                params.extend([term, term, term])
            query += " ORDER BY last_updated DESC"
            cursor.execute(query, params)
            rows = cursor.fetchall()
            result = []
            for r in rows:
                d = dict(r)
                try:
                    d["status_history"] = json.loads(d.get("status_history") or "[]")
                except Exception:
                    d["status_history"] = []
                result.append(d)
            return result

    def get_stats(self, threshold: int = 60) -> Dict:
        """Returns analytics for the top dashboard header."""
        with closing(self._get_connection()) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as count FROM jobs WHERE is_dismissed = 0")
            total_discovered = cursor.fetchone()["count"]

            cursor.execute("SELECT COUNT(*) as count FROM jobs WHERE is_dismissed = 0 AND match_score >= ?", (threshold,))
            high_match_count = cursor.fetchone()["count"]

            cursor.execute("SELECT status, COUNT(*) as count FROM applications GROUP BY status")
            app_counts = {r["status"]: r["count"] for r in cursor.fetchall()}

            return {
                "total_discovered": total_discovered,
                "high_matches": high_match_count,
                "identified": app_counts.get("Identified", 0),
                "tailored": app_counts.get("Tailored", 0),
                "applied": app_counts.get("Applied", 0),
                "interviewing": (
                    app_counts.get("Interview Scheduled", 0)
                    + app_counts.get("Screening", 0)
                    + app_counts.get("Technical Interview", 0)
                    + app_counts.get("Final Interview", 0)
                    + app_counts.get("Technical Round", 0)
                ),
                "offers": app_counts.get("Offer", 0),
                "total_pipeline": sum(app_counts.values()),
            }

    def export_to_json_and_csv(self):
        """Continuous two-way synchronization to JSON and CSV."""
        apps = self.get_all_applications()
        data_dict = {a["job_id"]: a for a in apps}
        tmp_json = f"{self.json_path}.tmp"
        try:
            with open(tmp_json, "w", encoding="utf-8") as f:
                json.dump(data_dict, f, indent=2, ensure_ascii=False)
            os.replace(tmp_json, self.json_path)
        except Exception:
            pass

        tmp_csv = f"{self.csv_path}.tmp"
        try:
            fieldnames = [
                "job_id", "company", "title", "status", "location", "salary",
                "url", "interview_date", "date_added", "last_updated", "notes",
            ]
            with open(tmp_csv, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
                writer.writeheader()
                for a in apps:
                    writer.writerow({
                        "job_id": a.get("job_id", ""),
                        "company": a.get("company", ""),
                        "title": a.get("title", ""),
                        "status": a.get("status", ""),
                        "location": a.get("location", ""),
                        "salary": a.get("salary", ""),
                        "url": a.get("url", ""),
                        "interview_date": a.get("interview_date", ""),
                        "date_added": a.get("date_added", ""),
                        "last_updated": a.get("last_updated", ""),
                        "notes": a.get("notes", "").replace("\n", " | "),
                    })
            os.replace(tmp_csv, self.csv_path)
        except Exception:
            pass
