from datetime import datetime, timezone
from shows2me.normalize import normalize_text, parse_datetime, event_fingerprint

def test_normalize_text():
    assert normalize_text("Concierto: Música & Danza") == "concierto musica danza"

def test_parse_datetime_requires_timezone():
    assert parse_datetime("2026-01-01T20:00:00") is None
    assert parse_datetime("2026-01-01T20:00:00+01:00") == datetime(2026,1,1,19,0,tzinfo=timezone.utc)

def test_fingerprint_stable():
    assert event_fingerprint("Música", None, "Bilbao") == event_fingerprint("Musica", None, "Bilbao")
