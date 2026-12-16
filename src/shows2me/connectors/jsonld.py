from __future__ import annotations
import json
from bs4 import BeautifulSoup
from .base import SourceConnector
from ..models import EventRecord, Venue
from ..normalize import parse_datetime

class JSONLDConnector(SourceConnector):
    def fetch(self):
        if not self.config.get("terms_reviewed", False):
            raise PermissionError(f"Source {self.source_key}: terms_reviewed must be true")
        results = []
        for url in self.config.get("urls", []):
            if not self.robots_allowed(url): continue
            soup = BeautifulSoup(self.get(url).text, "html.parser")
            for tag in soup.select('script[type="application/ld+json"]'):
                try: data = json.loads(tag.string or tag.get_text())
                except json.JSONDecodeError: continue
                for item in self._flatten(data):
                    typ = item.get("@type", [])
                    if isinstance(typ, str): typ = [typ]
                    if any(t.lower() == "event" for t in typ): results.append(self._to_event(item, url))
        return results

    def _flatten(self, data):
        if isinstance(data, list):
            for x in data: yield from self._flatten(x)
        elif isinstance(data, dict):
            if "@graph" in data: yield from self._flatten(data["@graph"])
            else: yield data

    def _to_event(self, item, page_url):
        loc = item.get("location") or {}; addr = loc.get("address") or {}
        if isinstance(addr, str): addr = {"streetAddress": addr}
        geo = loc.get("geo") or {}; offers = item.get("offers") or {}
        if isinstance(offers, list): offers = offers[0] if offers else {}
        image = item.get("image")
        if isinstance(image, list): image = image[0] if image else None
        if isinstance(image, dict): image = image.get("url")
        performers = item.get("performer") or []
        if isinstance(performers, dict): performers = [performers]
        venue = Venue(name=loc.get("name"), address=addr.get("streetAddress"), country_code=self.config.get("country_code"),
            country_name=addr.get("addressCountry"), admin_level_1=addr.get("addressRegion"), locality=addr.get("addressLocality"),
            postal_code=addr.get("postalCode"), latitude=_float(geo.get("latitude")), longitude=_float(geo.get("longitude")),
            website_url=loc.get("url")) if loc else None
        return EventRecord(source_key=self.source_key, source_url=item.get("url") or page_url,
            external_id=str(item.get("identifier") or item.get("@id") or "") or None, title=item.get("name") or "Untitled event",
            description=item.get("description"), event_type=_category(item.get("eventType") or item.get("genre")),
            country_code=self.config.get("country_code"), start_at=parse_datetime(item.get("startDate")),
            end_at=parse_datetime(item.get("endDate")), image_url=image, ticket_url=offers.get("url"),
            is_free=(offers.get("price") == 0 or str(offers.get("price")).lower() == "0"),
            currency=offers.get("priceCurrency"), venue=venue,
            artist_names=[p.get("name") for p in performers if isinstance(p, dict) and p.get("name")], raw_payload=item)

def _float(v):
    try: return float(v) if v is not None else None
    except (TypeError, ValueError): return None

def _category(v):
    text = str(v or "other").lower()
    for key in ("music", "theatre", "theater", "comedy", "dance", "festival", "exhibition", "film", "circus"):
        if key in text: return {"theatre":"theatre", "theater":"theatre"}.get(key, key)
    return "other"
