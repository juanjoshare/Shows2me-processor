from shows2me.connectors.kulturklik_dataset import KulturklikDatasetConnector, _records

def _connector():
    connector = object.__new__(KulturklikDatasetConnector)
    connector.config = {"key": "kulturklik_open_data_es", "dataset_url": "https://example.test/events.json"}
    connector.source_key = "kulturklik_open_data_es"
    return connector

def test_records_accepts_geojson():
    payload = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"title": "Concierto", "startDate": "2027-01-02T20:00:00+01:00"}, "geometry": {"type": "Point", "coordinates": [-2.93, 43.26]}}]}
    rows = _records(payload)
    assert len(rows) == 1
    event = _connector()._to_event(rows[0])
    assert event.title == "Concierto"
    assert event.venue.latitude == 43.26
    assert event.venue.longitude == -2.93
    assert event.start_at is not None

def test_records_accepts_nested_items():
    assert _records({"data": {"items": [{"title": "Test"}]}}) == [{"title": "Test"}]

def test_maps_real_kulturklik_field_names():
    row = {
        "documentName": "Concierto de prueba",
        "documentDescription": "Descripción del evento",
        "eventType": "Concierto",
        "eventStartDate": "2027-01-02T20:00:00+01:00",
        "eventEndDate": "2027-01-02T22:00:00+01:00",
        "eventCountryName": "España",
        "eventTerritoryName": "Bizkaia",
        "eventTownName": "Bilbao",
        "eventLocationName": "Kafe Antzokia",
        "eventPrice": "Gratis",
        "eventImageUrl": "https://example.test/poster.jpg",
        "eventSourceUrl": "https://example.test/event",
        "eventStatus": "Publicado",
        "latwgs84": "43.2630", "lonwgs84": "-2.9350",
        "address": "Calle de prueba 1", "municipality": "Bilbao",
        "postalcode": "48001", "territorycode": "ES-BI", "countrycode": "ES",
    }
    event = _connector()._to_event(row)
    assert event.title == "Concierto de prueba"
    assert event.start_at is not None
    assert event.venue.locality == "Bilbao"
    assert event.venue.latitude == 43.263
    assert event.venue.longitude == -2.935
    assert event.venue.postal_code == "48001"
    assert event.image_url.endswith("poster.jpg")
    assert event.source_url == "https://example.test/event"
    assert event.is_free is True

def test_parses_kulturklik_day_month_year_dates():
    from shows2me.connectors.kulturklik_dataset import _parse
    start = _parse("27/11/2017")
    end = _parse("31/12/2027")
    from zoneinfo import ZoneInfo
    assert start is not None
    start_local = start.astimezone(ZoneInfo("Europe/Madrid"))
    assert start_local.year == 2017 and start_local.month == 11 and start_local.day == 27
    assert start_local.hour == 0
    assert end is not None
    end_local = end.astimezone(ZoneInfo("Europe/Madrid"))
    assert end_local.year == 2027 and end_local.month == 12 and end_local.day == 31
    assert end_local.hour == 0

def test_normalizes_relative_kulturklik_urls():
    from shows2me.connectors.kulturklik_dataset import _normalize_url
    assert _normalize_url("/contenidos/evento/poster.jpg") == "https://www.kulturklik.euskadi.eus/contenidos/evento/poster.jpg"
    assert _normalize_url("https://example.test/event") == "https://example.test/event"
    assert _normalize_url("contenidos/evento/poster.jpg") is None
    assert _normalize_url("javascript:alert(1)") is None

def test_expired_events_are_excluded_from_preview():
    from datetime import datetime, timezone
    connector = _connector()
    old = {
        "documentName": "Evento pasado",
        "eventStartDate": "01/01/2020",
        "eventEndDate": "02/01/2020",
        "eventTownName": "Bilbao",
        "eventSourceUrl": "/eu/news/123",
        "eventImageUrl": "/contenidos/evento/poster.jpg",
    }
    active = {
        "documentName": "Exposición vigente",
        "eventStartDate": "01/01/2020",
        "eventEndDate": "31/12/2030",
        "eventTownName": "Bilbao",
        "eventSourceUrl": "/eu/news/456",
        "eventImageUrl": "/contenidos/evento/active.jpg",
    }
    connector.get = lambda url: type("Response", (), {"json": lambda self: [old, active]})()
    events, diagnostics = connector.inspect()
    assert len(events) == 1
    assert events[0].title == "Exposición vigente"
    assert events[0].source_url.startswith("https://")
    assert events[0].image_url.startswith("https://")
    assert diagnostics["expired_events_excluded"] == 1
    assert diagnostics["eligible_events"] == 1


def test_inspect_reports_raw_status_type_and_rejected_urls():
    connector = _connector()
    connector.get = lambda url: type("Response", (), {"json": lambda self: [
        {
            "documentName": "Exposición histórica",
            "eventType": "Exposición",
            "eventStatus": "Publicado",
            "eventStartDate": "01/01/2020",
            "eventEndDate": "31/12/2030",
            "eventSourceUrl": "javascript:alert(1)",
            "eventImageUrl": "relative/poster.jpg",
        },
        {
            "documentName": "Concierto futuro",
            "eventType": "Música",
            "eventStatus": "Publicado",
            "eventStartDate": "31/12/2030",
            "eventEndDate": "31/12/2030",
        },
    ]})()
    events, diagnostics = connector.inspect()
    assert len(events) == 2
    assert diagnostics["event_status_counts"]["Publicado"] == 2
    assert diagnostics["event_type_counts"]["Exposición"] == 1
    assert diagnostics["event_type_counts"]["Música"] == 1
    assert diagnostics["invalid_url_fields_rejected"] == 2
    assert len(diagnostics["classification_samples_first_30"]) == 2


def test_classifies_permanent_and_temporary_cultural_activities():
    from shows2me.connectors.kulturklik_dataset import _classify_event
    assert _classify_event("Exposición permanente del Centro del Traje", "Exposición", 3000) == "permanent_activity"
    assert _classify_event("Exposición temporal de fotografía", "Exposición", 90) == "temporary_exhibition"
    assert _classify_event("Concierto de verano", "Concierto", 1) == "point_event"
    assert _classify_event("Actividad cultural de larga duración", "Otros", 500) == "unknown"
    assert _classify_event("Exposición histórica", "Exposición", 500) == "unknown"
    # Generic venue names do not prove an activity is permanent.
    assert _classify_event("Actividad en el museo", "Otros", 30) == "unknown"
    assert _classify_event("Centro de interpretación: visita guiada", "Otros", 30) == "unknown"
    # Unrecognised recurring programmes remain reviewable, not point events.
    assert _classify_event("Programa cultural de temporada", "Otros", 180) == "unknown"
    # Long-duration records stay unknown even if a generic event keyword appears.
    assert _classify_event("Festival de actividades anuales", "Festival", 500) == "unknown"
    assert _classify_event("Exposición permanente del museo", "Exposición", 500) == "permanent_activity"


def test_inspect_includes_classification_and_long_duration_samples():
    connector = _connector()
    rows = [
        {"documentName": "Exposición permanente del Centro del Traje", "eventType": "Exposición", "eventStartDate": "01/01/2020", "eventEndDate": "31/12/2030"},
        {"documentName": "Concierto de prueba", "eventType": "Concierto", "eventStartDate": "01/01/2030", "eventEndDate": "01/01/2030"},
    ]
    connector.get = lambda url: type("Response", (), {"json": lambda self: rows})()
    events, diagnostics = connector.inspect()
    assert len(events) == 2
    assert diagnostics["event_classification_counts"]["permanent_activity"] == 1
    assert diagnostics["event_classification_counts"]["point_event"] == 1
    assert diagnostics["long_duration_samples_first_60"][0]["classification"] == "permanent_activity"


def test_inspect_exposes_unknown_classification_and_rejected_url_samples():
    connector = _connector()
    rows = [
        {
            "documentName": "Programa cultural de temporada",
            "eventType": "Otros",
            "eventStartDate": "01/01/2025",
            "eventEndDate": "31/12/2030",
            "eventSourceUrl": "javascript:alert(1)",
        },
        {
            "documentName": "Concierto futuro",
            "eventType": "Concierto",
            "eventStartDate": "01/01/2030",
            "eventEndDate": "01/01/2030",
        },
    ]
    connector.get = lambda url: type("Response", (), {"json": lambda self: rows})()
    events, diagnostics = connector.inspect()
    assert len(events) == 2
    assert diagnostics["event_classification_counts"]["unknown"] == 1
    assert diagnostics["classification_by_source_type"]["Otros"]["unknown"] == 1
    assert diagnostics["unknown_samples_first_100"][0]["title"] == "Programa cultural de temporada"
    assert diagnostics["rejected_url_samples_first_60"][0]["field"] == "source_url"
    assert diagnostics["rejected_url_samples_first_60"][0]["value"] == "javascript:alert(1)"

def test_repairs_only_observed_malformed_kulturklik_image_paths():
    from shows2me.connectors.kulturklik_dataset import _normalize_url
    malformed = "contenidosevento2024022611302489es_defimagesM5Museovascodelferrocarrilazpeitia.jpg"
    assert _normalize_url(malformed) == (
        "https://www.kulturklik.euskadi.eus/contenidos/evento/"
        "2024022611302489/es_def/images/M5Museovascodelferrocarrilazpeitia.jpg"
    )
    assert _normalize_url("contenidos/evento/poster.jpg") is None
    assert _normalize_url("contenidosevento2024022611302489es_defimages../poster.jpg") is None


def test_inspect_counts_repaired_kulturklik_image_as_valid():
    connector = _connector()
    row = {
        "documentName": "Concierto futuro",
        "eventType": "Concierto",
        "eventStartDate": "31/12/2030",
        "eventEndDate": "31/12/2030",
        "eventImageUrl": "contenidosevento2024022611302489es_defimagesM5Museovascodelferrocarrilazpeitia.jpg",
    }
    connector.get = lambda url: type("Response", (), {"json": lambda self: [row]})()
    events, diagnostics = connector.inspect()
    assert len(events) == 1
    assert events[0].image_url.endswith("/es_def/images/M5Museovascodelferrocarrilazpeitia.jpg")
    assert diagnostics["invalid_url_fields_rejected"] == 0
