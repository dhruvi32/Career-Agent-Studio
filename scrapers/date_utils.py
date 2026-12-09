"""
Date normalization and sorting utilities for job postings.
Converts varied ATS/board timestamps into a clean YYYY-MM-DD display date
and an ISO-8601 sortable timestamp string.
"""
from datetime import datetime, timedelta, timezone
import re
from typing import Any, Tuple


def parse_posted_date(raw_value: Any, now: datetime = None) -> Tuple[str, str]:
    """
    Returns (posted_date_display, posted_at_iso) where:
      - posted_date_display: 'YYYY-MM-DD' (or 'Recent' if unparseable)
      - posted_at_iso: 'YYYY-MM-DDTHH:MM:SS' for chronological DESC sorting ('' if unknown)
    """
    if now is None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)

    if raw_value is None or raw_value == "":
        return "Recent", ""

    # Numeric epoch (seconds or milliseconds)
    if isinstance(raw_value, (int, float)):
        ts = float(raw_value)
        if ts > 1e12:  # milliseconds (e.g. Lever createdAt)
            ts /= 1000.0
        if ts > 1e8:
            try:
                dt = datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
                return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m-%dT%H:%M:%S")
            except (OSError, OverflowError, ValueError):
                return "Recent", ""
        return "Recent", ""

    s = str(raw_value).strip()
    if not s:
        return "Recent", ""

    low = s.lower()

    # Pure numeric string (epoch)
    if re.fullmatch(r"\d{10,13}", s):
        return parse_posted_date(int(s), now=now)

    # Relative strings: Today, Yesterday, X hours/days/weeks/months ago
    if low in ("today", "today (last 24h)", "just now", "new"):
        return now.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%dT%H:%M:%S")
    if low == "yesterday":
        dt = now - timedelta(days=1)
        return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m-%dT%H:%M:%S")

    rel_m = re.search(r"(\d+)\+?\s*(minute|min|hour|hr|day|week|wk|month|mo)s?\s*ago", low)
    if rel_m:
        qty = int(rel_m.group(1))
        unit = rel_m.group(2)
        if unit in ("minute", "min"):
            dt = now - timedelta(minutes=qty)
        elif unit in ("hour", "hr"):
            dt = now - timedelta(hours=qty)
        elif unit == "day":
            dt = now - timedelta(days=qty)
        elif unit in ("week", "wk"):
            dt = now - timedelta(weeks=qty)
        else:
            dt = now - timedelta(days=qty * 30)
        return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m-%dT%H:%M:%S")

    # ISO 8601 formats (e.g. 2026-12-08T14:22:00-05:00, 2026-12-08T14:22:00Z, 2026-12-08)
    iso_m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}:\d{2}))?", s)
    if iso_m:
        date_part = iso_m.group(1)
        time_part = iso_m.group(2) or "00:00:00"
        try:
            dt = datetime.strptime(f"{date_part}T{time_part}", "%Y-%m-%dT%H:%M:%S")
            return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            pass

    # Common human date formats (e.g. "December 08, 2026", "Dec 8, 2026", "08 Dec 2026")
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", s)
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m-%dT00:00:00")
        except ValueError:
            continue

    return s, ""
