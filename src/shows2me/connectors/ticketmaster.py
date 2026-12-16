from __future__ import annotations
import os
from .base import SourceConnector
from ..models import EventRecord, Venue
from ..normalize import parse_datetime

class TicketmasterAPIConnector(SourceConnector):
    endpoint = "https://app.ticketmaster.com/discovery/v2/events.json"
    def fetch(self):
        key=os.getenv(self.config.get("api_key_env","TICKETMASTER_API_KEY"))
        if not key: raise RuntimeError("Ticketmaster API key is missing")
        params=dict(self.config.get("params",{})); params.update({"apikey":key,"countryCode":self.config.get("country_code","ES"),"page":0})
        results=[]
        while True:
            data=self.get(self.endpoint,params=params).json()
            for item in data.get("_embedded",{}).get("events",[]): results.append(self._to_event(item))
            page=data.get("page",{})
            if params["page"]+1>=page.get("totalPages",1): break
            params["page"]+=1
        return results
    def _to_event(self,item):
        emb=item.get("_embedded",{}); vd=(emb.get("venues") or [{}])[0]
        country=vd.get("country",{}); loc=vd.get("location",{})
        venue=Venue(name=vd.get("name"),address=(vd.get("address") or {}).get("line1"),
          country_code=country.get("countryCode") or self.config.get("country_code"),country_name=country.get("name"),
          admin_level_1=(vd.get("state") or {}).get("name"),locality=(vd.get("city") or {}).get("name"),
          postal_code=vd.get("postalCode"),latitude=_float(loc.get("latitude")),longitude=_float(loc.get("longitude")),
          timezone=vd.get("timezone"),website_url=vd.get("url"))
        artists=[x.get("name") for x in emb.get("attractions",[]) if x.get("name")]
        dates=item.get("dates",{}).get("start",{})
        start=parse_datetime(dates.get("dateTime") or dates.get("localDate"))
        price=(item.get("priceRanges") or [{}])[0]
        images=item.get("images") or []
        return EventRecord(source_key=self.source_key,source_url=item.get("url"),external_id=item.get("id"),title=item.get("name") or "Untitled event",
          description=item.get("info") or item.get("pleaseNote"),event_type=_classify(item.get("classifications",[])),
          country_code=self.config.get("country_code","ES"),start_at=start,timezone=dates.get("timezone"),
          ticket_url=item.get("url"),image_url=(images[0].get("url") if images else None),
          price_min=_float(price.get("min")),price_max=_float(price.get("max")),currency=price.get("currency"),
          venue=venue,artist_names=artists,raw_payload=item)

def _float(v):
    try: return float(v) if v is not None else None
    except (TypeError,ValueError): return None
def _classify(items):
    if not items: return "other"
    c=(items[0].get("segment") or {}).get("name","").lower()
    return {"music":"music","arts & theatre":"theatre","sports":"other","film":"film"}.get(c,"other")
