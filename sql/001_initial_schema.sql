-- Shows2me isolated schema. Safe to run alongside unrelated public-schema objects.
create schema if not exists shows2me;
create schema if not exists extensions;
create extension if not exists pgcrypto;
create extension if not exists postgis with schema extensions;
set search_path to public, extensions;
create extension if not exists unaccent;
create extension if not exists pg_trgm;

create table if not exists shows2me.sources (
 id uuid primary key default gen_random_uuid(), source_key text not null unique, name text not null,
 connector_type text not null, base_url text, country_code char(2), enabled boolean not null default false,
 terms_reviewed boolean not null default false, terms_url text, robots_checked_at timestamptz,
 config jsonb not null default '{}'::jsonb, last_run_at timestamptz, last_success_at timestamptz,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists shows2me.venues (
 id uuid primary key default gen_random_uuid(), name text not null, address text, country_code char(2), country_name text,
 admin_level_1 text, admin_level_1_code text, admin_level_2 text, admin_level_2_code text, locality text,
 postal_code text, timezone text, latitude double precision, longitude double precision, location geography(point,4326),
 website_url text, created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 check(latitude is null or latitude between -90 and 90), check(longitude is null or longitude between -180 and 180)
);
create index if not exists venues_location_gix on shows2me.venues using gist(location);
create index if not exists venues_locality_idx on shows2me.venues(country_code,locality);
create table if not exists shows2me.artists (
 id uuid primary key default gen_random_uuid(), name text not null, normalized_name text not null,
 artist_kind text not null default 'unknown' check(artist_kind in ('solo','band','company','dj','orchestra','collective','other','unknown')),
 country_code char(2), website_url text, image_url text, biography text, created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(), unique(normalized_name,country_code)
);
create table if not exists shows2me.events (
 id uuid primary key default gen_random_uuid(), title text not null, normalized_title text not null, description text,
 event_type text not null default 'other', subcategory text, tags text[] not null default '{}', language_code text,
 country_code char(2), artist_level text not null default 'unknown' check(artist_level in ('international','national','local','unknown')),
 status text not null default 'announced' check(status in ('announced','confirmed','postponed','cancelled','completed','unknown')),
 cancelled_at timestamptz, is_free boolean, price_min numeric(12,2), price_max numeric(12,2), currency char(3), min_age integer,
 image_url text, poster_url text, canonical_url text, first_seen_at timestamptz not null default now(),
 last_seen_at timestamptz not null default now(), data_quality_score numeric(5,2),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create index if not exists events_future_country_idx on shows2me.events(country_code,status);
create index if not exists events_title_trgm_idx on shows2me.events using gin(normalized_title gin_trgm_ops);
create table if not exists shows2me.event_occurrences (
 id uuid primary key default gen_random_uuid(), event_id uuid not null references shows2me.events(id) on delete cascade,
 venue_id uuid references shows2me.venues(id) on delete set null, start_at timestamptz, end_at timestamptz, timezone text,
 occurrence_status text not null default 'scheduled' check(occurrence_status in ('scheduled','postponed','cancelled','completed','unknown')),
 ticket_url text, source_timezone text, created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 check(end_at is null or start_at is null or end_at>=start_at)
);
create index if not exists occurrences_start_idx on shows2me.event_occurrences(start_at);
create index if not exists occurrences_event_idx on shows2me.event_occurrences(event_id);
create table if not exists shows2me.event_artists (
 event_id uuid not null references shows2me.events(id) on delete cascade,
 artist_id uuid not null references shows2me.artists(id) on delete cascade, role text not null default 'performer',
 primary key(event_id,artist_id,role)
);
create table if not exists shows2me.event_sources (
 id uuid primary key default gen_random_uuid(), event_id uuid not null references shows2me.events(id) on delete cascade,
 source_id uuid not null references shows2me.sources(id) on delete restrict, external_id text, source_url text not null,
 original_title text, content_hash text not null, raw_payload jsonb not null default '{}'::jsonb,
 raw_captured_at timestamptz not null default now(), first_seen_at timestamptz not null default now(),
 last_seen_at timestamptz not null default now(), unique(source_id,external_id), unique(source_id,content_hash)
);
create index if not exists event_sources_event_idx on shows2me.event_sources(event_id);
create table if not exists shows2me.ingestion_runs (
 id uuid primary key default gen_random_uuid(), source_id uuid references shows2me.sources(id) on delete set null,
 started_at timestamptz not null default now(), finished_at timestamptz,
 status text not null default 'running' check(status in ('running','success','partial','failed')),
 fetched_count integer not null default 0, inserted_count integer not null default 0, updated_count integer not null default 0,
 duplicate_count integer not null default 0, error_count integer not null default 0, error_message text, metadata jsonb not null default '{}'::jsonb
);
create index if not exists ingestion_runs_started_idx on shows2me.ingestion_runs(started_at desc);
create table if not exists shows2me.event_tombstones (
 id uuid primary key default gen_random_uuid(), event_id uuid, source_key text not null, external_id text,
 fingerprint text not null, normalized_title text, event_date date, deleted_at timestamptz not null default now(),
 expires_at timestamptz not null default(now()+interval '365 days'), unique(source_key,fingerprint)
);
create index if not exists tombstones_expiry_idx on shows2me.event_tombstones(expires_at);
create table if not exists shows2me.source_discovery (
 id uuid primary key default gen_random_uuid(), url text not null unique, organization_name text, country_code char(2),
 admin_level_1 text, admin_level_2 text, locality text, source_kind text, detected_formats text[] not null default '{}',
 status text not null default 'discovered' check(status in ('discovered','needs_review','approved','rejected','integrated')),
 discovered_at timestamptz not null default now(), reviewed_at timestamptz, notes text
);
create table if not exists shows2me.settings(key text primary key,value jsonb not null,updated_at timestamptz not null default now());
insert into shows2me.settings(key,value) values
 ('past_event_retention_days','7'::jsonb),('cancelled_event_retention_days','7'::jsonb),
 ('raw_data_retention_days','30'::jsonb),('ingestion_logs_retention_days','90'::jsonb),
 ('tombstone_retention_days','365'::jsonb),('discovery_window_months','18'::jsonb)
on conflict(key) do nothing;
create or replace function shows2me.normalize_title(input_text text)
returns text language sql immutable as $$ select trim(regexp_replace(lower(unaccent(coalesce(input_text,''))),'[^a-z0-9]+',' ','g')); $$;
create or replace function shows2me.run_retention_cleanup()
returns jsonb language plpgsql security definer set search_path=shows2me,public,extensions as $$
declare
 keep_days integer:=coalesce((select (value #>> '{}')::integer from shows2me.settings where key='past_event_retention_days'),7);
 cancel_days integer:=coalesce((select (value #>> '{}')::integer from shows2me.settings where key='cancelled_event_retention_days'),7);
 raw_days integer:=coalesce((select (value #>> '{}')::integer from shows2me.settings where key='raw_data_retention_days'),30);
 log_days integer:=coalesce((select (value #>> '{}')::integer from shows2me.settings where key='ingestion_logs_retention_days'),90);
 tomb_days integer:=coalesce((select (value #>> '{}')::integer from shows2me.settings where key='tombstone_retention_days'),365);
 deleted_occurrences integer:=0; deleted_events integer:=0; deleted_runs integer:=0; cleared_payloads integer:=0;
begin
 insert into shows2me.event_tombstones(event_id,source_key,external_id,fingerprint,normalized_title,event_date,expires_at)
 select distinct e.id,s.source_key,es.external_id,es.content_hash,e.normalized_title,
  (select min((o2.start_at at time zone coalesce(o2.timezone,'UTC'))::date) from shows2me.event_occurrences o2 where o2.event_id=e.id),
  now()+make_interval(days=>tomb_days)
 from shows2me.events e join shows2me.event_sources es on es.event_id=e.id join shows2me.sources s on s.id=es.source_id
 where (e.status='cancelled' and e.cancelled_at is not null and e.cancelled_at<now()-make_interval(days=>cancel_days))
 or (exists(select 1 from shows2me.event_occurrences old_o where old_o.event_id=e.id and coalesce(old_o.end_at,old_o.start_at) is not null
  and coalesce(old_o.end_at,old_o.start_at)<now()-make_interval(days=>keep_days))
 and not exists(select 1 from shows2me.event_occurrences future_o where future_o.event_id=e.id
  and coalesce(future_o.end_at,future_o.start_at)>=now()-make_interval(days=>keep_days)))
 on conflict(source_key,fingerprint) do update set event_id=excluded.event_id,
 expires_at=greatest(shows2me.event_tombstones.expires_at,excluded.expires_at);
 delete from shows2me.event_occurrences where coalesce(end_at,start_at) is not null
  and coalesce(end_at,start_at)<now()-make_interval(days=>keep_days);
 get diagnostics deleted_occurrences=row_count;
 delete from shows2me.events e where (e.status='cancelled' and e.cancelled_at is not null and e.cancelled_at<now()-make_interval(days=>cancel_days))
 or (not exists(select 1 from shows2me.event_occurrences o where o.event_id=e.id)
 and exists(select 1 from shows2me.event_tombstones t where t.event_id=e.id));
 get diagnostics deleted_events=row_count;
 update shows2me.event_sources set raw_payload='{}'::jsonb where raw_captured_at<now()-make_interval(days=>raw_days) and raw_payload<>'{}'::jsonb;
 get diagnostics cleared_payloads=row_count;
 delete from shows2me.ingestion_runs where started_at<now()-make_interval(days=>log_days);
 get diagnostics deleted_runs=row_count;
 delete from shows2me.event_tombstones where expires_at<now();
 return jsonb_build_object('deleted_occurrences',deleted_occurrences,'deleted_events',deleted_events,
  'cleared_raw_payloads',cleared_payloads,'deleted_runs',deleted_runs);
end; $$;
