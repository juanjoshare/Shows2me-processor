from __future__ import annotations
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo
import unicodedata
import re
from .base import SourceConnector
from ..models import EventRecord, Venue
from ..normalize import parse_datetime

DEFAULT_DATASET_URL = "https://opendata.euskadi.eus/contenidos/ds_eventos/agenda_cultura_euskadi/es_kultura/adjuntos/kulturklik.json"
KULTURKLIK_BASE_URL = "https://www.kulturklik.euskadi.eus/"

class KulturklikDatasetConnector(SourceConnector):
    def fetch(self):
        events, _ = self.inspect()
        return events

    def inspect(self):
        payload = self.get(self.config.get("dataset_url", DEFAULT_DATASET_URL)).json()
        rows = _records(payload)
        events, missing_title, missing_start = [], 0, 0
        date_nonempty, date_samples = 0, []
        expired, future, ongoing, permanent_like, invalid_urls = 0, 0, 0, 0, 0
        from collections import Counter
        status_counts, type_counts, classification_counts = Counter(), Counter(), Counter()
        classification_samples = []
        long_duration_samples = []
        unknown_samples = []
        rejected_url_samples = []
        classification_by_type = {}
        now = datetime.now(timezone.utc)
        for row in rows:
            props = row.get("properties", row) if isinstance(row, dict) else {}
            if not isinstance(props, dict) or not _first(props, "documentName", "title", "name", "eventName", "izenburua", "titulo"):
                missing_title += 1
                continue
            raw_start = _raw(props, "eventStartDate", "startDate", "eventStart", "start", "hasieraData", "fechaInicio")
            raw_end = _raw(props, "eventEndDate", "endDate", "eventEnd", "end", "amaieraData", "fechaFin")
            if raw_start not in (None, "", [], {}):
                date_nonempty += 1
            if len(date_samples) < 12:
                date_samples.append({
                    "title": str(_first(props, "documentName", "title", "name", "eventName", "izenburua", "titulo"))[:160],
                    "start_value": repr(raw_start)[:300],
                    "start_type": type(raw_start).__name__,
                    "end_value": repr(raw_end)[:300],
                    "end_type": type(raw_end).__name__,
                })
            raw_status = _raw(props, "eventStatus", "status")
            raw_type = _raw(props, "eventType", "eventtheme", "eventCategory", "type", "klikmo", "klikma", "category")
            status_counts[str(raw_status or "(vacío)")[:100]] += 1
            type_counts[str(raw_type or "(vacío)")[:100]] += 1
            if len(classification_samples) < 30:
                classification_samples.append({"title": str(_first(props, "documentName", "title", "name", "eventName", "izenburua", "titulo"))[:160], "eventStatus": raw_status, "eventType": raw_type, "start": raw_start, "end": raw_end})
            if not _parse(raw_start):
                missing_start += 1
                continue
            raw_source = _raw(props, "eventSourceUrl", "friendlyUrl", "physicalUrl", "webpage", "canonicalUrl", "url", "link", "web")
            raw_image = _raw(props, "eventImageUrl", "image", "imageUrl", "poster", "posterUrl", "irudia")
            raw_ticket = _raw(props, "tickets", "ticketUrl", "entradas", "sarrerak")
            for field_name, value in (("source_url", raw_source), ("image_url", raw_image), ("ticket_url", raw_ticket)):
                if value and not _normalize_url(value):
                    invalid_urls += 1
                    if len(rejected_url_samples) < 60:
                        rejected_url_samples.append({"field": field_name, "value": str(value)[:300], "title": str(_first(props, "documentName", "title", "name", "eventName", "izenburua", "titulo"))[:160]})
            event = self._to_event(row)
            if event:
                if ((event.end_at and event.end_at < now) or
                        (not event.end_at and event.start_at and event.start_at < now)):
                    expired += 1
                    continue
                if event.start_at and event.start_at > now:
                    future += 1
                else:
                    ongoing += 1
                duration_days = (event.end_at - event.start_at).days if event.end_at and event.start_at else None
                classification = _classify_event(event.title, raw_type, duration_days)
                classification_counts[classification] += 1
                type_label = str(raw_type or "(vacío)")[:100]
                classification_by_type.setdefault(type_label, {})
                classification_by_type[type_label][classification] = classification_by_type[type_label].get(classification, 0) + 1
                if classification == "unknown" and len(unknown_samples) < 100:
                    unknown_samples.append({
                        "title": event.title[:180], "event_type": raw_type,
                        "start": raw_start, "end": raw_end,
                        "duration_days": duration_days,
                    })
                if duration_days is not None and duration_days >= 365:
                    permanent_like += 1
                    if len(long_duration_samples) < 60:
                        long_duration_samples.append({"title": event.title[:180], "event_type": raw_type, "start": raw_start, "end": raw_end, "duration_days": duration_days, "classification": classification})
                events.append(event)
        first = rows[0] if rows else None
        first_props = first.get("properties", first) if isinstance(first, dict) else None
        return events, {
            "http_status": "ok", "root_type": type(payload).__name__,
            "root_keys": list(payload.keys())[:60] if isinstance(payload, dict) else [],
            "records_found": len(rows),
            "first_record_keys": list(first.keys())[:80] if isinstance(first, dict) else [],
            "first_record_property_keys": list(first_props.keys())[:100] if isinstance(first_props, dict) else [],
            "records_missing_title": missing_title,
            "records_missing_recognized_start_date": missing_start,
            "records_with_nonempty_start_date": date_nonempty,
            "date_samples_first_12": date_samples,
            "events_mapped": len(events) + expired,
            "eligible_events": len(events),
            "expired_events_excluded": expired,
            "future_events": future,
            "ongoing_or_started_events": ongoing,
            "long_duration_candidates_review": permanent_like,
            "invalid_url_fields_rejected": invalid_urls,
            "event_status_counts": dict(status_counts.most_common(30)),
            "event_type_counts": dict(type_counts.most_common(30)),
            "classification_samples_first_30": classification_samples,
            "event_classification_counts": dict(classification_counts),
            "classification_by_source_type": classification_by_type,
            "unknown_samples_first_100": unknown_samples,
            "rejected_url_samples_first_60": rejected_url_samples,
            "long_duration_samples_first_60": long_duration_samples,
        }

    def _to_event(self, row):
        props = row.get("properties", row) if isinstance(row, dict) else {}
        if not isinstance(props, dict):
            return None
        title = _first(props, "documentName", "title", "name", "eventName", "izenburua", "titulo")
        if not title:
            return None
        start = _parse(_first(props, "eventStartDate", "startDate", "eventStart", "start", "hasieraData", "fechaInicio"))
        end = _parse(_first(props, "eventEndDate", "endDate", "eventEnd", "end", "amaieraData", "fechaFin"))
        locality = _first(props, "eventTownName", "municipality", "municipalityName", "town", "udalerria", "locality", "municipio")
        territory = _first(props, "eventTerritoryName", "territory", "adminArea")
        venue_name = _first(props, "eventLocationName", "placename", "eventLocation", "place", "venue", "locationName", "lekua", "lugar")
        address = _first(props, "address", "eventWhere", "streetAddress", "helbidea", "direccion")
        source_url = _normalize_url(_first(props, "eventSourceUrl", "friendlyUrl", "physicalUrl", "webpage", "canonicalUrl", "url", "link", "web")) or self.config.get("dataset_url", DEFAULT_DATASET_URL)
        external_id = _first(props, "documentId", "documentID", "id", "eventId", "identifier", "parentcorec")
        geom = row.get("geometry") or {}
        coords = geom.get("coordinates") or []
        lon = _float(coords[0]) if len(coords) > 1 else _float(_first(props, "lonwgs84", "longitude", "lon", "lng"))
        lat = _float(coords[1]) if len(coords) > 1 else _float(_first(props, "latwgs84", "latitude", "lat"))
        image = _normalize_url(_first(props, "eventImageUrl", "image", "imageUrl", "poster", "posterUrl", "irudia"))
        description = _first(props, "documentDescription", "description", "summary", "deskripzioa", "descripcion")
        category = _first(props, "eventType", "eventtheme", "eventCategory", "type", "klikmo", "klikma", "category")
        price = _first(props, "eventPrice", "price", "precio", "zenbatekoa")
        country_code = _first(props, "countrycode", "countryCode") or "ES"
        country_name = _first(props, "eventCountryName", "countryName", "country") or "España"
        admin_code = _first(props, "territorycode", "territoryCode") or "ES-PV"
        venue = Venue(
            name=str(venue_name or locality or "Lugar no especificado"),
            address=str(address) if address else None,
            country_code=str(country_code).upper(), country_name=str(country_name),
            admin_level_1=str(territory or "País Vasco"), admin_level_1_code=str(admin_code),
            locality=str(locality) if locality else None,
            postal_code=str(_first(props, "postalcode", "postalCode")) if _first(props, "postalcode", "postalCode") else None,
            latitude=lat, longitude=lon, timezone="Europe/Madrid",
            website_url=str(_first(props, "webpage")) if _first(props, "webpage") else None,
        ) if any((venue_name, locality, address, lat is not None, lon is not None)) else None
        return EventRecord(
            source_key=self.source_key, source_url=str(source_url),
            external_id=str(external_id) if external_id else None,
            title=str(title).strip(),
            description=str(description).strip() if description else None,
            event_type=_category(category), subcategory=str(category) if category else None,
            country_code=str(country_code).upper(), language_code=_language(_first(props, "eventLanguages", "language", "languageCode")),
            start_at=start, end_at=end, timezone="Europe/Madrid",
            ticket_url=_normalize_url(_first(props, "tickets", "ticketUrl", "entradas", "sarrerak")),
            image_url=image, poster_url=image, is_free=_is_free(price),
            venue=venue, status=_status(_first(props, "eventStatus", "status")), raw_payload=row,
        )


def _classify_event(title, raw_type, duration_days=None):
    """Conservative source-level classification; never drops records."""
    title_text = _fold(title or "")
    type_text = _fold(raw_type or "")
    permanent_markers = (
        "exposicion permanente", "coleccion permanente", "coleccion estable",
        "visita permanente", "visitas permanentes",
    )
    if any(marker in title_text for marker in permanent_markers):
        return "permanent_activity"

    exhibition_markers = ("exposicion", "erakusketa", "exhibition", "muestra")
    if any(marker in title_text or marker in type_text for marker in exhibition_markers):
        if duration_days is not None and duration_days >= 365:
            return "unknown"
        return "temporary_exhibition"

    # Long-running records may represent a programme or a collection of sessions,
    # even when their label contains a point-event keyword.
    if duration_days is not None and duration_days >= 365:
        return "unknown"

    point_markers = (
        "concierto", "musica", "kontzertu", "teatro", "teatre", "danza", "dantza",
        "festival", "jaialdi", "bertsolarismo", "conferencia", "hitzaldi",
        "proyeccion", "zinema", "cine", "curso", "ikastaro", "taller",
        "lantegi", "jornada", "concurso", "feria", "azoka", "monologo",
        "circo", "fiesta",
    )
    text = f"{title_text} {type_text}"
    if any(marker in text for marker in point_markers):
        return "point_event"
    return "unknown"


def _fold(value):
    return "".join(char for char in unicodedata.normalize("NFKD", str(value or "").lower()) if not unicodedata.combining(char))


def _records(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    if isinstance(payload.get("features"), list):
        return payload["features"]
    for key in ("items", "events", "data", "results", "eventos"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            nested = _records(value)
            if nested:
                return nested
    return []

def _raw(obj, *keys):
    lower = {str(key).lower(): value for key, value in obj.items()}
    for key in keys:
        value = lower.get(key.lower())
        if value not in (None, "", [], {}):
            return value
    return None

def _first(obj, *keys):
    lower = {str(key).lower(): value for key, value in obj.items()}
    for key in keys:
        value = lower.get(key.lower())
        if value not in (None, "", [], {}):
            if isinstance(value, dict):
                return value.get("name") or value.get("value") or value.get("url")
            return value
    return None

def _parse(value):
    if not value:
        return None
    dt = parse_datetime(value)
    if dt:
        return dt
    text = str(value).strip()
    for date_format in ("%d/%m/%Y", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S"):
        try:
            dt = datetime.strptime(text, date_format)
            dt = dt.replace(tzinfo=ZoneInfo("Europe/Madrid"))
            return dt.astimezone(timezone.utc)
        except ValueError:
            pass
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ZoneInfo("Europe/Madrid"))
        return dt.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None

def _float(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None

def _is_free(value):
    if value is None:
        return None
    return str(value).strip().lower() in {"0", "0.0", "gratis", "free", "doan", "sarrera doan", "entrada gratuita"}

def _language(value):
    if not value:
        return "es"
    text = str(value).strip().lower()
    if text in {"eu", "eus", "basque", "euskera", "euskara"}:
        return "eu"
    if text in {"es", "spa", "spanish", "castellano", "español"}:
        return "es"
    return None

def _status(value):
    text = str(value or "").strip().lower()
    if any(token in text for token in ("cancel", "bertan behera", "anulado")):
        return "cancelled"
    return "announced"

def _category(value):
    text = "".join(c for c in unicodedata.normalize("NFKD", str(value or "").lower()) if not unicodedata.combining(c))
    for terms, category in [
        (("mus", "concert", "kontzertu"), "music"), (("teatr", "theatr"), "theatre"),
        (("humor", "comedy", "monologo"), "comedy"), (("dantza", "dance", "danza"), "dance"),
        (("erakusketa", "exhibition", "exposicion"), "exhibition"), (("festival", "jaialdi"), "festival"),
        (("zinema", "cinema", "film", "cine"), "film"), (("circo", "circus", "zirk"), "circus"),
        (("famil", "haur", "infantil"), "family"), (("feria", "azoka", "mercado"), "fair"),
    ]:
        if any(term in text for term in terms):
            return category
    return "other"

def _normalize_url(value):
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    parsed = urlparse(text)
    if parsed.scheme and parsed.netloc:
        return text if parsed.scheme.lower() in {"http", "https"} else None
    if text.startswith("//"):
        return "https:" + text
    if text.startswith("/"):
        return urljoin(KULTURKLIK_BASE_URL, text)

    # Kulturklik sometimes emits this exact image-path shape with separators
    # missing. Rebuild only the observed 16-digit event-id pattern; reject
    # arbitrary relative paths rather than guessing their structure.
    match = re.fullmatch(r"contenidosevento(\\d{16})es_defimages(.+)", text, flags=re.IGNORECASE)
    if match:
        event_id, filename = match.groups()
        if filename and not any(token in filename for token in ("/", "\\\\", "..", "?", "#")):
            return urljoin(
                KULTURKLIK_BASE_URL,
                f"/contenidos/evento/{event_id}/es_def/images/{filename}",
            )
    return None

def _valid_http_url(value):
    parsed = urlparse(str(value or ""))
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
