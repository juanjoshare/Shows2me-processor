from __future__ import annotations
import feedparser
from dateutil import parser
from .base import SourceConnector
from ..models import EventRecord

class RSSConnector(SourceConnector):
    def fetch(self):
        url = self.config["url"]
        if not self.config.get("terms_reviewed", False):
            raise PermissionError(f"Source {self.source_key}: terms_reviewed must be true")
        if not self.robots_allowed(url):
            raise PermissionError(f"robots.txt disallows or could not be checked for {url}")
        parsed = feedparser.parse(self.get(url).content)
        results = []
        for entry in parsed.entries:
            link = entry.get("link", url)
            title = entry.get("title")
            if not title:
                continue
            event_date = entry.get("event_start") or entry.get("start_date") or entry.get("event_date")
            dt = None
            if event_date:
                try:
                    dt = parser.parse(event_date)
                    if dt.tzinfo is None: dt = None
                except (ValueError, TypeError): pass
            results.append(EventRecord(
                source_key=self.source_key, source_url=link, external_id=entry.get("id") or entry.get("guid"),
                title=title, description=entry.get("summary"), country_code=self.config.get("country_code"),
                start_at=dt, image_url=(entry.get("media_thumbnail") or [{}])[0].get("url") if entry.get("media_thumbnail") else None,
                raw_payload=dict(entry)
            ))
        return results
