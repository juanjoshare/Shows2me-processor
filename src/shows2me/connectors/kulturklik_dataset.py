from __future__ import annotations
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import unicodedata
from .base import SourceConnector
from ..models import EventRecord, Venue
from ..normalize import parse_datetime

DEFAULT_DATASET_URL="https://opendata.euskadi.eus/contenidos/ds_eventos/agenda_cultura_euskadi/es_kultura/adjuntos/kulturklik.json"

class KulturklikDatasetConnector(SourceConnector):
    def fetch(self):
        events, _ = self.inspect()
        return events

    def inspect(self):
        payload=self.get(self.config.get("dataset_url",DEFAULT_DATASET_URL)).json()
        rows=_records(payload)
        events=[]
        missing_title=missing_start=0
        for row in rows:
            props=row.get("properties",row) if isinstance(row,dict) else {}
            if not isinstance(props,dict) or not _first(props,"title","name","eventName","izenburua","titulo"):
                missing_title+=1
                continue
            if not _parse(_first(props,"startDate","eventStartDate","start","hasieraData","fechaInicio")):
                missing_start+=1
                continue
            event=self._to_event(row)
            if event: events.append(event)
        first=rows[0] if rows else None
        first_props=first.get("properties",first) if isinstance(first,dict) else None
        diagnostics={
            "http_status":"ok",
            "root_type":type(payload).__name__,
            "root_keys":list(payload.keys())[:60] if isinstance(payload,dict) else [],
            "records_found":len(rows),
            "first_record_keys":list(first.keys())[:80] if isinstance(first,dict) else [],
            "first_record_property_keys":list(first_props.keys())[:100] if isinstance(first_props,dict) else [],
            "records_missing_title":missing_title,
            "records_missing_recognized_start_date":missing_start,
            "events_mapped":len(events),
        }
        return events, diagnostics

    def _to_event(self,row):
        props=row.get("properties",row) if isinstance(row,dict) else {}
        if not isinstance(props,dict): return None
        title=_first(props,"title","name","eventName","izenburua","titulo")
        if not title: return None
        start=_parse(_first(props,"startDate","eventStartDate","start","hasieraData","fechaInicio"))
        end=_parse(_first(props,"endDate","eventEndDate","end","amaieraData","fechaFin"))
        locality=_first(props,"municipality","municipalityName","town","udalerria","locality","municipio")
        venue_name=_first(props,"place","venue","locationName","lekua","lugar")
        address=_first(props,"address","streetAddress","helbidea","direccion")
        source_url=_first(props,"canonicalUrl","url","link","web","URL kanonikoa") or self.config.get("dataset_url",DEFAULT_DATASET_URL)
        external_id=_first(props,"id","eventId","identifier","link","canonicalUrl")
        geom=row.get("geometry") or {}; coords=geom.get("coordinates") or []
        lon=_float(coords[0]) if len(coords)>1 else _float(_first(props,"longitude","lon","lng"))
        lat=_float(coords[1]) if len(coords)>1 else _float(_first(props,"latitude","lat"))
        image=_first(props,"image","imageUrl","poster","posterUrl","irudia")
        description=_first(props,"description","summary","deskripzioa","descripcion")
        category=_first(props,"eventType","eventCategory","type","klikmo","klikma","category")
        price=_first(props,"price","precio","zenbatekoa")
        venue=Venue(name=venue_name or locality or "Lugar no especificado",address=address,country_code="ES",
          country_name="España",admin_level_1="País Vasco",admin_level_1_code="ES-PV",locality=locality,
          latitude=lat,longitude=lon,timezone="Europe/Madrid") if any((venue_name,locality,address,lat is not None)) else None
        return EventRecord(source_key=self.source_key,source_url=str(source_url),external_id=str(external_id) if external_id else None,
          title=str(title).strip(),description=str(description).strip() if description else None,event_type=_category(category),
          subcategory=str(category) if category else None,country_code="ES",language_code="eu" if _first(props,"language","languageCode") in {"eu","eus","Basque"} else "es",
          start_at=start,end_at=end,timezone="Europe/Madrid",ticket_url=_first(props,"tickets","ticketUrl","entradas","sarrerak"),
          image_url=image,poster_url=image,is_free=(str(price).strip().lower() in {"0","0.0","gratis","free","doan"}) if price is not None else None,
          venue=venue,raw_payload=row)

def _records(p):
    if isinstance(p,list): return p
    if not isinstance(p,dict): return []
    if isinstance(p.get("features"),list): return p["features"]
    for k in ("items","events","data","results","eventos"):
        v=p.get(k)
        if isinstance(v,list): return v
        if isinstance(v,dict):
            nested=_records(v)
            if nested: return nested
    return []
def _first(o,*keys):
    lower={str(k).lower():v for k,v in o.items()}
    for k in keys:
        v=lower.get(k.lower())
        if v not in (None,"",[],{}):
            if isinstance(v,dict): return v.get("name") or v.get("value") or v.get("url")
            return v
    return None
def _parse(v):
    if not v: return None
    dt=parse_datetime(v)
    if dt: return dt
    try:
        dt=datetime.fromisoformat(str(v).replace("Z","+00:00"))
        if dt.tzinfo is None: dt=dt.replace(tzinfo=ZoneInfo("Europe/Madrid"))
        return dt.astimezone(timezone.utc)
    except (ValueError,TypeError): return None
def _float(v):
    try: return float(v) if v not in (None,"") else None
    except (TypeError,ValueError): return None
def _category(v):
    t="".join(c for c in unicodedata.normalize("NFKD",str(v or "").lower()) if not unicodedata.combining(c))
    for terms,cat in [(("mus","concert","kontzertu","music"),"music"),(("teatr","theatr"),"theatre"),
      (("humor","comedy","monologo"),"comedy"),(("dantza","dance","danza"),"dance"),
      (("erakusketa","exhibition","exposicion"),"exhibition"),(("festival","jaialdi"),"festival"),
      (("zinema","cinema","film","cine"),"film")]:
        if any(x in t for x in terms): return cat
    return "other"
