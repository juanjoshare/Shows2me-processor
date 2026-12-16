from shows2me.connectors.kulturklik_dataset import KulturklikDatasetConnector, _records

def test_records_accepts_geojson():
    payload={"type":"FeatureCollection","features":[{"type":"Feature","properties":{"title":"Concierto","startDate":"2027-01-02T20:00:00+01:00"},"geometry":{"type":"Point","coordinates":[-2.93,43.26]}}]}
    rows=_records(payload)
    assert len(rows)==1
    connector=object.__new__(KulturklikDatasetConnector)
    connector.config={"key":"kulturklik_open_data_es","dataset_url":"https://example.test/events.json"}
    event=connector._to_event(rows[0])
    assert event.title=="Concierto"
    assert event.venue.latitude==43.26
    assert event.venue.longitude==-2.93
    assert event.start_at is not None

def test_records_accepts_nested_items():
    assert _records({"data":{"items":[{"title":"Test"}]}})==[{"title":"Test"}]
