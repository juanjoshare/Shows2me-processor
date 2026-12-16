from __future__ import annotations
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from .base import SourceConnector
from ..models import EventRecord, Venue
from ..normalize import parse_datetime

class KulturklikConnector(SourceConnector):
    """Configurable Euskadi cultural events API adapter."""
    def fetch(self):
        query = self.config.get("query", {})
        municipalities = query.get("municipalities", [])
        if not municipalities:
            raise RuntimeError("Kulturklik requires query.municipalities province/municipality IDs")
        days = int(query.get("days_ahead", 45))
        results = []
        base = self.config.get("base_url", "https://api.euskadi.eus/culture/events/v1.0").rstrip("/")
        for offset in range(days):
            d = date.today() + timedelta(days=offset)
            for place in municipalities:
                url = f"{base}/events/byDate/{d.year}/{d.month}/{d.day}/byMunicipality/{place['province']}/{place['municipality']}"
                page = 1
                while True:
                    payload = self.get(url, params={"_page": page}).json()
                    items = payload.get("items") or payload.get("events") or payload.get("data") or []
                    if isinstance(items, dict): items = items.get("items", [])
                    for item in items: results.append(self._to_event(item))
                    if page >= int(payload.get("totalPages", 1)): break
                    page += 1
        return results

    def _to_event(self, item):
        title = item.get("title") or item.get("name") or item.get("eventName") or "Untitled event"
        raw = item.get("startDate") or item.get("date") or item.get("start")
        start = parse_datetime(raw)
        if start is None and raw:
            try:
                dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                if dt.tzinfo is None: dt = dt.replace(tzinfo=ZoneInfo("Europe/Madrid"))
                start = dt.astimezone(timezone.utc)
            except (ValueError, TypeError): pass
        venue_name = item.get("place") or item.get("venue") or item.get("locationName")
        locality = item.get("municipality") or item.get("town")
        if isinstance(locality, dict): locality = locality.get("name")
        return EventRecord(source_key=self.source_key, source_url=item.get("url") or item.get("web") or "https://www.kulturklik.euskadi.eus/",
            external_id=str(item.get("id") or item.get("eventId") or "") or None, title=title,
            description=item.get("description") or item.get("summary"), country_code="ES", start_at=start,
            image_url=item.get("image") or item.get("imageUrl"),
            venue=Venue(name=venue_name, country_code="ES", country_name="España", locality=locality), raw_payload=item)
