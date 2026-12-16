# Shows2me Processor — Event Discovery v0.2

Python worker for discovering, normalizing and ingesting cultural events into the dedicated `shows2me` schema in Supabase PostgreSQL. Spain is the initial market; the data model supports international locations and time zones.

## Included

- RSS/Atom, JSON-LD Event, Ticketmaster Discovery API (optional), and Kulturklik connectors.
- Kulturklik public JSON catalogue adapter and experimental municipal REST adapter.
- Supabase persistence, provenance, conservative deduplication and retention cleanup.
- CLI commands: `doctor`, `preview`, `ingest`, `cleanup`.
- SQL schema, tests and a manually triggered GitHub Actions workflow.

## Safety defaults

All configured sources are disabled by default. The workflow is **manual only**; no scheduled ingestion is enabled. Do not enable a source until its terms, robots policy and data mapping have been reviewed. No CAPTCHA, login, paywall or anti-bot circumvention is implemented.

The Kulturklik dataset connector should first be checked with a preview. Its format and field mapping have not been verified against a live response in this development environment.

## Requirements and local setup

- Python 3.11+
- Supabase PostgreSQL with the migration applied
- A GitHub Actions repository secret named `DATABASE_URL` only if you intend to run the workflow

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[test]"
cp .env.example .env
# Set DATABASE_URL in .env locally; never commit this file.
```

The target database is already provisioned. **Do not rerun the initial migration there.** For a new environment only, review and apply `sql/001_initial_schema.sql` once through the Supabase SQL editor.

## Validate before ingestion

Check the DB connection and expected tables:

```bash
shows2me doctor
```

Preview Kulturklik without writing to Supabase:

```bash
shows2me preview --config config/sources.yaml --source-key kulturklik_open_data_es --limit 10
```

Only after reviewing the preview should an operator deliberately set that source to `enabled: true` and manually run ingestion.

## Environment variables

- `DATABASE_URL`: Supabase PostgreSQL connection string.
- `TICKETMASTER_API_KEY`: optional, only if enabling Ticketmaster API.
- `SHOWS2ME_USER_AGENT`: crawler identification with a valid contact.
- `SHOWS2ME_REQUEST_DELAY_SECONDS`: per-connector request delay.

Do not place credentials in source files, commits, issues or chat. GitHub secrets are configured under **Settings → Secrets and variables → Actions**.

## GitHub Actions

`.github/workflows/daily-ingestion.yml` is manual-only at initial deployment. It runs ingestion and then retention cleanup. Do not add a schedule until the first manual run has been reviewed and the operator explicitly approves automation.

## Retention policy

- Past occurrences: remove 7 days after end (or start if no end).
- Cancelled events: 7 days after confirmed cancellation.
- Raw source payloads: 30 days.
- Ingestion logs: 90 days.
- Tombstones: 365 days.
- Events with unknown dates are not automatically deleted.
- The 18-month discovery window is not a hard limit on future announced events.

## Tests

```bash
pytest
```

## Current limitations

This is an ingestion MVP, not yet a full source-discovery crawler. It does not yet include broad web discovery, LLM enrichment, a source coverage dashboard, or a full national catalogue of local agendas. Validate every connector against its live provider response before enabling it in production.
