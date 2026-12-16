# Shows2me Processor

Backend event-discovery and ingestion pipeline for Shows2me.

## Project contents

The v0.2 implementation is maintained as the `shows2me-event-discovery` Python package. It includes:
- Event source discovery and connector configuration.
- RSS/Atom, JSON-LD, Ticketmaster API/web and experimental Kulturklik connectors.
- Event normalization, persistence and retention cleanup for Supabase PostgreSQL.
- SQL schema, tests and a scheduled GitHub Actions workflow.

## Important deployment notes

- The Kulturklik full-catalogue connector is disabled by default. Review its terms and run a preview before enabling it.
- Configure `DATABASE_URL` as a GitHub Actions repository secret before enabling ingestion or cleanup workflows.
- Do not commit credentials or paste them into issues or chat.
- No ingestion has been run against the production Supabase database as part of repository initialization.

See the project documentation and `shows2me-event-discovery` package for setup and operational instructions.
