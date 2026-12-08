#!/usr/bin/env python3
"""
Job Application Lifecycle Tracker (CLI & Storage Helper).
Tracks applications locally with atomic writes and backup recovery.
"""
import csv
import json
import os
import shutil
import sys
from datetime import datetime
from typing import Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
APPLICATIONS_FILE = os.path.join(DATA_DIR, "applications.json")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")

VALID_STATUSES = [
    "Identified",
    "Tailored",
    "Applied",
    "Outreach Sent",
    "Referral Requested",
    "Screening",
    "Interview Scheduled",
    "Technical Interview",
    "Final Interview",
    "Offer",
    "Rejected",
    "Withdrawn",
    "Archived",
]


class ApplicationTracker:
    def __init__(self, storage_file: str = APPLICATIONS_FILE):
        self.storage_file = storage_file
        os.makedirs(os.path.dirname(self.storage_file), exist_ok=True)
        self.applications = self._load()

    def _load(self) -> Dict[str, Dict]:
        if not os.path.exists(self.storage_file):
            return {}
        try:
            with open(self.storage_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            bak_file = f"{self.storage_file}.bak"
            if os.path.exists(bak_file):
                try:
                    with open(bak_file, "r", encoding="utf-8") as bf:
                        return json.load(bf)
                except Exception:
                    pass
            return {}

    def _save(self):
        tmp_file = f"{self.storage_file}.tmp"
        bak_file = f"{self.storage_file}.bak"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(self.applications, f, indent=2, ensure_ascii=False)
        if os.path.exists(self.storage_file):
            try:
                shutil.copy2(self.storage_file, bak_file)
            except Exception:
                pass
        os.replace(tmp_file, self.storage_file)

    def add_or_update_job(
        self,
        job_id: str,
        company: str,
        title: str,
        url: str = "",
        salary: str = "",
        location: str = "",
        status: str = "Identified",
        notes: str = "",
    ) -> Dict:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        if job_id in self.applications:
            app = self.applications[job_id]
            app["company"] = company or app.get("company", "")
            app["title"] = title or app.get("title", "")
            if url:
                app["url"] = url
            if salary:
                app["salary"] = salary
            if location:
                app["location"] = location
            if notes:
                app["notes"] = f"{app.get('notes', '')}\n[{now_str}] {notes}".strip()
            app["last_updated"] = now_str
        else:
            if status not in VALID_STATUSES:
                status = "Identified"
            app = {
                "job_id": job_id,
                "company": company,
                "title": title,
                "url": url,
                "salary": salary,
                "location": location,
                "status": status,
                "date_added": now_str,
                "last_updated": now_str,
                "status_history": [{"status": status, "timestamp": now_str}],
                "notes": f"[{now_str}] Added to tracker" + (f": {notes}" if notes else ""),
            }
            self.applications[job_id] = app
        self._save()
        return app

    def update_status(self, job_id: str, new_status: str, notes: str = "") -> Optional[Dict]:
        if job_id not in self.applications:
            matching = [jid for jid in self.applications if job_id.lower() in jid.lower()]
            if len(matching) == 1:
                job_id = matching[0]
            else:
                return None

        normalized = next((s for s in VALID_STATUSES if s.lower() == new_status.strip().lower()), new_status.strip().title())
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        app = self.applications[job_id]
        old_status = app.get("status", "Unknown")
        app["status"] = normalized
        app["last_updated"] = now_str
        app.setdefault("status_history", []).append({"status": normalized, "timestamp": now_str})
        entry = f"[{now_str}] Status changed: '{old_status}' -> '{normalized}'"
        if notes:
            entry += f" | {notes}"
        app["notes"] = f"{app.get('notes', '')}\n{entry}".strip()
        self._save()
        return app

    def get_application(self, job_id: str) -> Optional[Dict]:
        return self.applications.get(job_id)

    def list_applications(self, status_filter: Optional[str] = None) -> List[Dict]:
        apps = list(self.applications.values())
        if status_filter:
            apps = [a for a in apps if a.get("status", "").lower() == status_filter.lower()]
        apps.sort(key=lambda x: x.get("last_updated", ""), reverse=True)
        return apps

    def export_csv(self, output_path: Optional[str] = None) -> str:
        csv_path = output_path or os.path.join(DATA_DIR, "applications.csv")
        os.makedirs(os.path.dirname(csv_path), exist_ok=True)
        apps = self.list_applications()
        fieldnames = ["job_id", "company", "title", "status", "location", "salary", "url", "date_added", "last_updated", "notes"]
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for a in apps:
                writer.writerow({k: str(a.get(k, "")).replace("\n", " | ") for k in fieldnames})
        return csv_path


if __name__ == "__main__":
    tracker = ApplicationTracker()
    if len(sys.argv) >= 2 and sys.argv[1] == "list":
        for a in tracker.list_applications():
            print(f"{a['job_id']} | {a['company']} | {a['title']} | {a['status']}")
    elif len(sys.argv) >= 4 and sys.argv[1] == "update":
        res = tracker.update_status(sys.argv[2], sys.argv[3], " ".join(sys.argv[4:]))
        print("Updated:" if res else "Not found:", res)
    else:
        print("Usage: python3 tracker.py list | update <JOB_ID> <STATUS> [notes]")
