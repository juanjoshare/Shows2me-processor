from __future__ import annotations
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .normalize import normalize_text, event_fingerprint
from .models import EventRecord

class Store:
    def __init__(self, dsn: str):
        self.conn = psycopg.connect(dsn, row_factory=dict_row)
        self.conn.execute("set search_path to shows2me, public, extensions")
        self.conn.commit()

    def close(self): self.conn.close()

    def doctor(self):
        row = self.conn.execute("""select current_database() as database_name,current_user as database_user,
          to_regclass('shows2me.events') is not null as events_table,
          to_regclass('shows2me.event_occurrences') is not null as occurrences_table,
          to_regclass('shows2me.sources') is not null as sources_table,
          to_regclass('shows2me.event_tombstones') is not null as tombstones_table,
          exists(select 1 from information_schema.columns where table_schema='shows2me'
            and table_name='sources' and column_name='approved') as source_approval_column""").fetchone()
        counts = self.conn.execute("""select (select count(*) from shows2me.sources) as sources,
          (select count(*) from shows2me.events) as events,
          (select count(*) from shows2me.event_occurrences) as occurrences""").fetchone()
        return {**dict(row), **dict(counts)}

    def sync_source_catalog(self, configs):
        """Bootstrap/update connector metadata from YAML without overwriting DB approval switches."""
        inserted=0; updated=0
        for config in configs:
            row=self.conn.execute("""insert into shows2me.sources
              (source_key,name,connector_type,base_url,country_code,enabled,terms_reviewed,config,approved)
              values (%s,%s,%s,%s,%s,false,false,%s,false)
              on conflict(source_key) do update set name=excluded.name,connector_type=excluded.connector_type,
                base_url=excluded.base_url,country_code=excluded.country_code,config=excluded.config,updated_at=now()
              returning (xmax=0) as inserted""",
              (config['key'],config.get('name',config['key']),config['connector'],
               config.get('base_url') or config.get('url') or config.get('dataset_url'),
               config.get('country_code'),Jsonb(config))).fetchone()
            if row['inserted']: inserted+=1
            else: updated+=1
        self.conn.commit()
        return {"inserted":inserted,"updated_metadata":updated,"approval_flags_preserved":True}

    def list_ingestion_sources(self):
        rows=self.conn.execute("""select source_key,name,connector_type,base_url,country_code,enabled,approved,
          terms_reviewed,config,last_checked_at from shows2me.sources
          where enabled=true and approved=true and terms_reviewed=true
          order by source_key""").fetchall()
        result=[]
        for row in rows:
            cfg=dict(row['config'] or {})
            cfg.update({"key":row['source_key'],"name":row['name'],"connector":row['connector_type'],
              "base_url":row['base_url'] or cfg.get('base_url'),"country_code":row['country_code'],
              "enabled":row['enabled'],"approved":row['approved'],"terms_reviewed":row['terms_reviewed']})
            result.append(cfg)
        return result

    def ensure_source(self, config):
        row = self.conn.execute("""insert into shows2me.sources(source_key,name,connector_type,base_url,country_code,enabled,terms_reviewed,approved,config)
          values (%s,%s,%s,%s,%s,false,false,false,%s)
          on conflict(source_key) do update set name=excluded.name,connector_type=excluded.connector_type,
          base_url=excluded.base_url,country_code=excluded.country_code,config=excluded.config,updated_at=now()
          returning id""",
          (config['key'],config.get('name',config['key']),config['connector'],config.get('base_url') or config.get('url'),
           config.get('country_code'),Jsonb(config))).fetchone()
        self.conn.commit(); return row['id']

    def start_run(self, source_id):
        row=self.conn.execute("insert into shows2me.ingestion_runs(source_id) values (%s) returning id",(source_id,)).fetchone()
        self.conn.commit(); return row['id']

    def finish_run(self, run_id, *, status, fetched=0, inserted=0, updated=0, duplicates=0, errors=0, error_message=None):
        self.conn.execute("""update shows2me.ingestion_runs set finished_at=now(),status=%s,fetched_count=%s,
          inserted_count=%s,updated_count=%s,duplicate_count=%s,error_count=%s,error_message=%s where id=%s""",
          (status,fetched,inserted,updated,duplicates,errors,error_message,run_id))
        self.conn.commit()

    def mark_source_result(self, source_key, status, error=None):
        self.conn.execute("""update shows2me.sources set last_checked_at=now(),last_run_at=now(),
          last_success_at=case when %s='success' then now() else last_success_at end,
          last_fetch_status=%s,last_fetch_error=%s,updated_at=now() where source_key=%s""",
          (status,status,error[:2000] if error else None,source_key))
        self.conn.commit()

    def ingest(self,event:EventRecord):
        with self.conn.transaction(): return self._ingest(event)

    def _ingest(self,event):
        source=self.conn.execute("select id from shows2me.sources where source_key=%s",(event.source_key,)).fetchone()
        if not source: raise RuntimeError(f"Unknown source {event.source_key}")
        source_id=source['id']; title_norm=normalize_text(event.title)
        locality=event.venue.locality if event.venue else None
        fingerprint=event_fingerprint(event.title,event.start_at,locality)
        tomb=self.conn.execute("""select 1 from shows2me.event_tombstones where source_key=%s and expires_at>now()
          and (fingerprint=%s or (%s is not null and external_id=%s))""",
          (event.source_key,fingerprint,event.external_id,event.external_id)).fetchone()
        if tomb: return "duplicate"
        existing=None
        if event.external_id:
            existing=self.conn.execute("select event_id from shows2me.event_sources where source_id=%s and external_id=%s",
              (source_id,event.external_id)).fetchone()
        if not existing:
            existing=self.conn.execute("select event_id from shows2me.event_sources where source_id=%s and content_hash=%s",
              (source_id,fingerprint)).fetchone()
        event_id=existing['event_id'] if existing else None
        action="updated" if event_id else "inserted"
        if not event_id and event.start_at:
            match=self.conn.execute("""select e.id from shows2me.events e join shows2me.event_occurrences o on o.event_id=e.id
              where e.normalized_title=%s and coalesce(e.country_code,'')=coalesce(%s,'')
              and (o.start_at at time zone 'UTC')::date=(%s::timestamptz at time zone 'UTC')::date
              and (%s is null or exists(select 1 from shows2me.event_occurrences oo join shows2me.venues vv on vv.id=oo.venue_id
                where oo.event_id=e.id and lower(coalesce(vv.locality,''))=lower(%s))) order by e.created_at limit 1""",
              (title_norm,event.country_code,event.start_at,locality,locality)).fetchone()
            if match: event_id=match['id']; action="updated"
        if not event_id:
            row=self.conn.execute("""insert into shows2me.events(title,normalized_title,description,event_type,subcategory,tags,
              language_code,country_code,artist_level,status,cancelled_at,is_free,price_min,price_max,currency,image_url,poster_url,canonical_url)
              values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,case when %s='cancelled' then now() else null end,%s,%s,%s,%s,%s,%s,%s) returning id""",
              (event.title,title_norm,event.description,event.event_type,event.subcategory,event.tags,event.language_code,event.country_code,
               event.artist_level,event.status,event.status,event.is_free,event.price_min,event.price_max,event.currency,event.image_url,
               event.poster_url,event.source_url)).fetchone(); event_id=row['id']
        else:
            self.conn.execute("""update shows2me.events set title=%s,normalized_title=%s,description=coalesce(%s,description),
              event_type=case when %s='other' then event_type else %s end,image_url=coalesce(%s,image_url),
              poster_url=coalesce(%s,poster_url),status=case when status='cancelled' then status else %s end,
              cancelled_at=case when %s='cancelled' then coalesce(cancelled_at,now()) else cancelled_at end,
              canonical_url=coalesce(%s,canonical_url),last_seen_at=now(),updated_at=now() where id=%s""",
              (event.title,title_norm,event.description,event.event_type,event.event_type,event.image_url,event.poster_url,
               event.status,event.status,event.source_url,event_id))
        venue_id=self._upsert_venue(event)
        if event.start_at:
            occ=self.conn.execute("""select id from shows2me.event_occurrences where event_id=%s and start_at=%s
              and venue_id is not distinct from %s limit 1""",(event_id,event.start_at,venue_id)).fetchone()
            if occ:
                self.conn.execute("""update shows2me.event_occurrences set end_at=coalesce(%s,end_at),ticket_url=coalesce(%s,ticket_url),
                  occurrence_status='scheduled',updated_at=now() where id=%s""",(event.end_at,event.ticket_url,occ['id']))
            else:
                self.conn.execute("""insert into shows2me.event_occurrences(event_id,venue_id,start_at,end_at,timezone,ticket_url)
                  values (%s,%s,%s,%s,%s,%s)""",(event_id,venue_id,event.start_at,event.end_at,event.timezone,event.ticket_url))
        if event.external_id:
            self.conn.execute("""insert into shows2me.event_sources(event_id,source_id,external_id,source_url,original_title,content_hash,raw_payload)
              values (%s,%s,%s,%s,%s,%s,%s) on conflict(source_id,external_id) do update set event_id=excluded.event_id,
              source_url=excluded.source_url,original_title=excluded.original_title,content_hash=excluded.content_hash,
              raw_payload=excluded.raw_payload,last_seen_at=now()""",
              (event_id,source_id,event.external_id,event.source_url,event.title,fingerprint,Jsonb(event.raw_payload or {})))
        else:
            self.conn.execute("""insert into shows2me.event_sources(event_id,source_id,external_id,source_url,original_title,content_hash,raw_payload)
              values (%s,%s,null,%s,%s,%s,%s) on conflict(source_id,content_hash) do update set event_id=excluded.event_id,
              last_seen_at=now(),raw_payload=excluded.raw_payload""",
              (event_id,source_id,event.source_url,event.title,fingerprint,Jsonb(event.raw_payload or {})))
        self.conn.execute("update shows2me.events set last_seen_at=now(),updated_at=now() where id=%s",(event_id,))
        for name in event.artist_names:
            norm=normalize_text(name)
            artist=self.conn.execute("""insert into shows2me.artists(name,normalized_name,country_code) values (%s,%s,%s)
              on conflict(normalized_name,country_code) do update set name=excluded.name,updated_at=now() returning id""",
              (name,norm,event.country_code)).fetchone()
            self.conn.execute("insert into shows2me.event_artists(event_id,artist_id) values (%s,%s) on conflict do nothing",
              (event_id,artist['id']))
        return action

    def _upsert_venue(self,event):
        v=event.venue
        if not v or not v.name: return None
        row=self.conn.execute("""select id from shows2me.venues where lower(name)=lower(%s)
          and coalesce(locality,'')=coalesce(%s,'') and coalesce(country_code,'')=coalesce(%s,'') limit 1""",
          (v.name,v.locality,v.country_code or event.country_code)).fetchone()
        if row:
            self.conn.execute("""update shows2me.venues set address=coalesce(%s,address),latitude=coalesce(%s,latitude),
              longitude=coalesce(%s,longitude),location=case when %s is not null and %s is not null
              then st_setsrid(st_makepoint(%s,%s),4326)::geography else location end,updated_at=now() where id=%s""",
              (v.address,v.latitude,v.longitude,v.latitude,v.longitude,v.longitude,v.latitude,row['id']))
            return row['id']
        row=self.conn.execute("""insert into shows2me.venues(name,address,country_code,country_name,admin_level_1,admin_level_1_code,
          admin_level_2,admin_level_2_code,locality,postal_code,timezone,latitude,longitude,location,website_url)
          values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
          case when %s is not null and %s is not null then st_setsrid(st_makepoint(%s,%s),4326)::geography else null end,%s) returning id""",
          (v.name,v.address,v.country_code or event.country_code,v.country_name,v.admin_level_1,v.admin_level_1_code,v.admin_level_2,
           v.admin_level_2_code,v.locality,v.postal_code,v.timezone,v.latitude,v.longitude,v.latitude,v.longitude,v.longitude,v.latitude,v.website_url)).fetchone()
        return row['id']

    def cleanup(self,dry_run=True):
        if dry_run:
            return dict(self.conn.execute("""select
              (select count(*) from shows2me.event_occurrences where coalesce(end_at,start_at)<now()-interval '7 days') as past_occurrences,
              (select count(*) from shows2me.events e where not exists(select 1 from shows2me.event_occurrences o where o.event_id=e.id)
               and exists(select 1 from shows2me.event_tombstones t where t.event_id=e.id)) as eligible_events""").fetchone())
        result=self.conn.execute("select shows2me.run_retention_cleanup() as result").fetchone()['result']
        self.conn.commit(); return result
