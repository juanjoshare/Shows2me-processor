from __future__ import annotations
import hashlib, re, unicodedata
from datetime import datetime, timezone
from dateutil import parser

def normalize_text(value: str | None) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()

def parse_datetime(value) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        dt = value if isinstance(value, datetime) else parser.parse(str(value))
        if dt.tzinfo is None:
            return None
        return dt.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None

def event_fingerprint(title: str, start_at: datetime | None, locality: str | None = None) -> str:
    day = start_at.date().isoformat() if start_at else "unknown-date"
    raw = "|".join((normalize_text(title), day, normalize_text(locality)))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
