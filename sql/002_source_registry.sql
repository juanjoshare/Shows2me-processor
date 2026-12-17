-- Source registry is the runtime configuration store.
-- Apply once in Supabase SQL Editor after 001_initial_schema.sql.
alter table shows2me.sources
  add column if not exists approved boolean not null default false,
  add column if not exists approved_at timestamptz,
  add column if not exists terms_reviewed_at timestamptz,
  add column if not exists last_checked_at timestamptz,
  add column if not exists last_fetch_status text,
  add column if not exists last_fetch_error text;

create index if not exists sources_ingestion_enabled_idx
  on shows2me.sources(enabled, approved, terms_reviewed)
  where enabled = true and approved = true and terms_reviewed = true;

comment on table shows2me.sources is
  'Runtime source registry. Connector settings live in config JSONB; enable and approve sources here.';
comment on column shows2me.sources.approved is
  'Explicit human approval for production ingestion. Defaults false; never inferred from discovery.';
comment on column shows2me.sources.config is
  'Connector-specific JSON configuration. Never store credentials here; use GitHub Actions secrets.';
