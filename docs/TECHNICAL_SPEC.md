# Shows2me Event Discovery — Technical Specification v0.2

## Goal
Discover and consolidate cultural events and live entertainment, initially in Spain, using an international data model.

## Architecture
A Python worker runs connectors and normalizes records before persisting them to Supabase PostgreSQL. GitHub Actions is the initial execution host. Supabase provides PostgreSQL and PostGIS. Connectors are isolated behind a common interface.

## Data model
The `shows2me` schema contains:
- `sources`: source registry and connector configuration.
- `events`: canonical event records.
- `event_occurrences`: individual sessions and dates.
- `venues`: venues and geospatial coordinates.
- `artists`, `event_artists`: performers and event relationships.
- `event_sources`: provenance, external IDs, source URLs and raw payload.
- `ingestion_runs`: execution metrics and errors.
- `event_tombstones`: temporary fingerprints preventing immediate re-import.
- `source_discovery`: candidate sources awaiting review.
- `settings`: retention policy.

## Internationalization
Country codes use ISO 3166-1 alpha-2, currencies ISO 4217, and time zones IANA identifiers. Administrative levels are stored as flexible names/codes rather than assuming every country has the same hierarchy. Coordinates use WGS84/PostGIS.

## Connector policy
RSS/Atom and JSON-LD parse public structured feeds/pages. Ticketmaster uses its official Discovery API when an API key is configured. Kulturklik has a public JSON dataset adapter and an experimental municipality API adapter. All sources are disabled by default. Review terms and robots policy before activation; do not bypass authentication, CAPTCHA, paywalls or anti-bot controls.

## Data lifecycle
Past occurrences are retained for seven days after their end (or start if no end). Cancelled events are retained seven days after confirmed cancellation. Raw payloads are cleared after 30 days, ingestion logs after 90 days, and tombstones after 365 days. Unknown-date events are not automatically deleted. The 18-month discovery window is not a hard cap on storing events announced further ahead.

## Known gaps
This MVP does not yet provide broad automated source discovery, LLM enrichment, national coverage guarantees, a source coverage dashboard, or a human duplicate-review UI. Live provider responses and legal/technical terms must be validated before production activation.
