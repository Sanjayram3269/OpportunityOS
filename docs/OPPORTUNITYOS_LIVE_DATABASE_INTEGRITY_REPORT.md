# OpportunityOS live database integrity

**November 22, 2026 · 10:30 IST**

**Current-state note · December 3, 2026.** A read-only query through the API's database configuration found `opportunityos` at `e705_recruiter_intelligence` with 31 public tables and 6,027 data rows. The snapshot below records 22 November at `e703_resume` and is left as written. [Current results](PHASE_5_TEST_RESULTS.md)

**VERIFIED — all historical business-record primary keys are preserved, with two explainable additions.** All 21 historical tables are present. The live schema has the six Phase 3 résumé tables and the expected application-to-résumé reference.

## A. Connection verification

The application’s effective SQLAlchemy configuration authenticated to `opportunityos` as `opportunityos` on PostgreSQL 17.11. The server reported `172.19.0.2:5432` from inside Docker. Docker identified `opportunityos-postgres` as healthy, with `postgres_opportunityos_postgres_data` mounted at `/var/lib/postgresql/data`. The live Alembic revision is `e703_resume`.

Counts, key sets and schema metadata were collected in one read-only, repeatable-read snapshot. The connection also required read-only transactions by default. PostgreSQL confirmed that read-only mode was on. The verification transaction ended with a rollback.

## B. Backup verification

| Archive | Calculated SHA-256 | Validation |
| --- | --- | --- |
| `phase3-before-20261103-135412.dump` | `D45F9A7FA22C86DEF7801DA0C413EF7494242F622C226BC1194E3994880D6D1B` | Matches the historical manifest. Offline inspection confirmed the database name, all 21 table counts, and every recorded ID set and fingerprint. |
| `opportunityos-live-20261122-102319.dump` | `94496A5EE35FDFBEA44D04AF171773AA6ED71D8CD11679D804E2B3B0B56FAC6E` | Matches the supplied checksum. Offline inspection matched the live snapshot for all 27 table names, column names, primary-key definitions, counts and key sets. |

The November 3 manifest stores counts and ID arrays for most tables. It stores counts only for `alembic_version` and `discovery_sources`. The corresponding historical keys and the historical revision were read from the verified archive. The manifest’s baseline timestamp is November 3, 2026 at 13:54:12 IST. Both archives are stored in a private backup directory outside the repository; only filenames are shown. [Historical manifest](verification/PHASE_3_DATA_BASELINE.json)

## C. Table comparison

The primary-key definitions shown were identical in the historical archive and live schema. The result labels compare row counts and primary-key sets.

| Table | Primary key | Historical rows | Live rows | Added PKs | Missing PKs | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `actions` | `id` | 5 | 6 | 1 | 0 | NEW RECORDS ADDED |
| `alembic_version` | `version_num` | 1 | 1 | 1 | 1 | BOTH ADDITIONS AND MISSING RECORDS · expected revision transition |
| `application_events` | `id` | 1 | 1 | 0 | 0 | EXACT MATCH |
| `applications` | `id` | 1 | 1 | 0 | 0 | EXACT MATCH |
| `automation_runs` | `id` | 37 | 37 | 0 | 0 | EXACT MATCH |
| `campaign_opportunities` | `id` | 0 | 0 | 0 | 0 | EXACT MATCH |
| `campaigns` | `id` | 0 | 0 | 0 | 0 | EXACT MATCH |
| `companies` | `id` | 589 | 589 | 0 | 0 | EXACT MATCH |
| `discovery_sources` | `key` | 13 | 13 | 0 | 0 | EXACT MATCH |
| `experiences` | `id` | 0 | 0 | 0 | 0 | EXACT MATCH |
| `followups` | `id` | 0 | 0 | 0 | 0 | EXACT MATCH |
| `import_batches` | `id` | 3 | 3 | 0 | 0 | EXACT MATCH |
| `interactions` | `id` | 0 | 0 | 0 | 0 | EXACT MATCH |
| `leads` | `id` | 1 | 1 | 0 | 0 | EXACT MATCH |
| `messages` | `id` | 2 | 2 | 0 | 0 | EXACT MATCH |
| `notifications` | `id` | 224 | 225 | 1 | 0 | NEW RECORDS ADDED |
| `opportunities` | `id` | 1,229 | 1,229 | 0 | 0 | EXACT MATCH |
| `opportunity_evidence` | `id` | 3,898 | 3,898 | 0 | 0 | EXACT MATCH |
| `profiles` | `id` | 1 | 1 | 0 | 0 | EXACT MATCH |
| `projects` | `id` | 0 | 0 | 0 | 0 | EXACT MATCH |
| `skills` | `id` | 0 | 0 | 0 | 0 | EXACT MATCH |

All differing keys fit within the sample limit:

- `actions` added ID `714`, a `COMPLETE_PROFILE` action sourced from `resume_intelligence` for a résumé document.
- `notifications` added ID `1914`, a `RESUME_REVIEW` notification sourced from a résumé document.
- `alembic_version` replaced `e702_discovery` with `e703_resume`. This is the expected migration metadata change.

## D. Schema evolution

The live database has 27 public tables. All 21 baseline tables are present. The six additions are `resume_audit`, `resume_claims`, `resume_documents`, `resume_exports`, `resume_questions`, and `resume_versions`. The only column-name change in a baseline table is the added `applications.resume_version_id`. Its foreign key targets `resume_versions`. These changes match the recorded `e702_discovery` to `e703_resume` migration. [Phase 3 migration](../apps/api/alembic/versions/e703_resume_intelligence.py)

The live migration history ends at Phase 3. The Phase 4 migration defines three application preparation tables, and Phase 5 defines `company_research` and adds review and intelligence columns. Those later changes are outside the verified live revision. [Phase 4 migration](../apps/api/alembic/versions/e704_application_preparation.py) · [Phase 5 migration](../apps/api/alembic/versions/e705_recruiter_intelligence.py)

## E. Overall assessment

**VERIFIED** for historical key preservation. Every historical primary key in the 20 baseline application-data tables remains present. Eighteen baseline tables have identical row counts and key sets. The remaining changes are the two résumé workflow records and the expected Alembic revision replacement. The fresh archive independently agrees with the live key and table inventory.

## F. Remaining risks and scope

- Matching primary keys and row counts cannot establish that non-key values are unchanged. This comparison did not check every row value, schema type, index, privilege or constraint.
- The fresh backup passed checksum and offline archive inspection. Full restore and application behavior after a restore remain untested.
- The report describes the read-only snapshot taken during verification. Subsequent database activity may change that state.
- This verification ended before any Phase 5 acceptance or Phase 6 work. No database records, schema, configuration, or backup files were changed.
