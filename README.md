# Shows2me Processor — Event Discovery v0.3

Python worker for discovering, normalizing and ingesting cultural events into the dedicated `shows2me` schema in Supabase PostgreSQL. Spain is the initial market; the data model supports international locations and time zones.

## Included

- RSS/Atom, JSON-LD Event, Ticketmaster Discovery API (optional), and Kulturklik connectors.
- Kulturklik public JSON catalogue adapter and experimental municipal REST adapter.
- Supabase persistence, provenance, conservative deduplication and retention cleanup.
- CLI commands: `doctor`, `preview`, `ingest`, `cleanup`.
- SQL schema, tests and a daily GitHub Actions workflow.

## Ingestion approval gate

A source is eligible for automatic database ingestion only when all three flags are explicitly true in `config/sources.yaml`:

```yaml
enabled: true
approved: true
terms_reviewed: true
```

If any flag is absent or false, the source is skipped. This is a fail-closed gate. New discoveries must first be reviewed for live access, data mapping, geographic/category coverage, licence and terms. Do not mark a source approved merely because its URL is public.

All current source entries are deliberately disabled and unapproved. Placeholder example URLs are not real sources. Therefore scheduled runs will not import any events until a source has been validated and deliberately approved.

## Safety

- No CAPTCHA, login, paywall or anti-bot circumvention.
- Use APIs, open data, RSS/Atom, JSON-LD and public pages only where permitted.
- Preserve source URLs and provenance.
- Run tests before every scheduled database ingestion.
- Retention cleanup follows the configured policy: past occurrences after 7 days, cancelled events 7 days after confirmed cancellation, raw payloads 30 days, logs 90 days, tombstones 365 days.
- Review workflow logs and ingestion summaries after enabling the first source.

## Requirements and local setup

- Python 3.11+
- Supabase PostgreSQL with the migration already applied
- GitHub Actions repository secret `DATABASE_URL`

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[test]"
cp .env.example .env
# Set DATABASE_URL in .env locally; never commit this file.
```

The target database is already provisioned. **Do not rerun the initial migration there.** For a new environment only, review and apply `sql/001_initial_schema.sql` once through the Supabase SQL editor.

## Validate a source

Check the DB connection and schema:

```bash
shows2me doctor
```

Preview Kulturklik without writing to Supabase:

```bash
shows2me preview --config config/sources.yaml --source-key kulturklik_open_data_es --limit 10
```

Only after a live preview and licence/terms review should an operator set all three approval flags to true.

## GitHub Actions

- Daily scheduled workflow at 03:00 UTC: tests, ingestion of approved sources, then retention cleanup.
- Manual workflow dispatch: database doctor, source preview, ingestion, and cleanup can be run independently.
- Scheduled runs do not ingest unapproved or merely discovered sources.

Configure secrets under **Settings → Secrets and variables → Actions**. Never commit credentials or paste them into chat.

## Environment variables

- `DATABASE_URL`: Supabase PostgreSQL connection string.
- `TICKETMASTER_API_KEY`: optional, only if enabling Ticketmaster API.
- `SHOWS2ME_USER_AGENT`: crawler identification with a valid contact.
- `SHOWS2ME_REQUEST_DELAY_SECONDS`: per-connector request delay.

## Tests

```bash
pytest
```

## Current limitations

This is an ingestion MVP, not yet a full source-discovery crawler. The research automation prepares source and event candidates; it does not directly write to Supabase. Candidate sources must be integrated into the processor and pass the approval gate. Validate every connector against its live provider response before enabling it in production.
