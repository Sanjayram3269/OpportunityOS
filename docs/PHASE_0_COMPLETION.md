# Phase 0 stabilization results

Completed 2 November 2026 against the existing stack and development data.

- Fixed the real database connection: existing Docker user `opportunityos`, database `opportunityos`, PostgreSQL 17.11. Existing Docker credentials passed SCRAM authentication and SQLAlchemy/psycopg queries. Localhost was reaching a separate Windows PostgreSQL 18 installation. Only DATABASE_URL in `apps/api/.env` changed.
- Confirmed 19 existing tables. Before migration: 630 opportunities and 315 companies. Created a private custom-format backup outside the repository. All existing row counts and primary-key fingerprints were identical immediately before and after the additive migration. See `PHASE_1_DATABASE_VERIFICATION.json`.
- Preserved applications, leads, messages, notes and existing profile fields. Discovery subsequently added real records; it did not replace the old dataset.
- Fixed publication-date/deadline confusion, missing-restriction worldwide assumptions, distinct-requisition batch deduplication, ingestion savepoint handling and missing listing metadata persistence.
- Reused fail-closed authentication, BFF allowlisting, application/outreach/follow-up lifecycles and automation records. No external application or communication was submitted.
- Corrected model/index drift without removing existing database constraints. `python -m alembic check` executed against the development schema and reports **No new upgrade operations detected**.
- Disabled SQL value logging and made redirected Windows logging streams tolerate Unicode.
- Tested with a separate temporary PostgreSQL cluster bound to loopback port 55439, database `opportunityos_test`. No tests targeted the development database.

The main application backend starts on port 8000. OpportunityOS frontend uses port 3001 because port 3000 is occupied by another project; that project's process was left running.

Current automated results and reproducible commands are in `PHASE_1_COMPLETION.md`. The audit's remaining limitations are explicit: the application remains single owner, older workflow planning is deadline based, provider access-dependent stubs remain unavailable, and broad unstructured extraction cannot be treated as verified facts.
