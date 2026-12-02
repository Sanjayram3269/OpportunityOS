# OpportunityOS foundation audit

Audit date: 2 November 2026. The personal priorities supplied with this task override the generic defaults in the implementation brief. This report describes inspected code, distinguishing original behavior from changes made during this task.

## Architecture and inventory

The existing stack is preserved: Python FastAPI/Pydantic, synchronous SQLAlchemy/psycopg, PostgreSQL and Alembic; Next.js 16.4/React 19/TypeScript with Tailwind and Vitest. Browser requests use the Next.js `/api/bff` allowlist proxy and signed HttpOnly session cookies. FastAPI requires the server-side bearer token. The application is single owner, not a multi-tenant service.

Inspected the README, deployment/audit evidence, source tree, models, nine migrations including the new additive migration, API route modules, discovery adapters, domain services, automation, frontend pages, BFF, tests and configuration. Secrets were inspected in process only where needed for connection verification, not copied into this report. The complete route inventory is in `PHASE_1_API_INVENTORY.json` (paths include module router prefixes).

Original tables: profiles, skills, projects, experiences, companies, leads, opportunities, opportunity_evidence, campaigns, campaign_opportunities, messages, interactions, followups, applications, application_events, actions, notifications, automation_runs, and alembic_version. Existing foreign keys and lifecycle records are retained.

## Findings

| Area | Classification before this task | Evidence and outcome |
| --- | --- | --- |
| Backend and database startup | BROKEN | `.env` credentials reached the Windows PostgreSQL 18 listener on localhost instead of Docker PostgreSQL 17. Docker credentials were already correct. Verified the Docker instance with the actual SQLAlchemy driver and changed only `.env` DATABASE_URL. |
| Existing development data | IMPLEMENTED | Read-only inventory found 630 opportunities, 315 companies, one profile, one lead, two messages, five actions, nine notifications and nine execution records. No application records. |
| Frontend | IMPLEMENTED | Next.js pages for workflow overview, opportunities, discovery, profile, planning, companies, leads, campaigns, outreach, follow-ups, automation, attention, analytics and export. New internship routes extend these pages. |
| API CRUD | IMPLEMENTED | Existing profile/company/lead/opportunity services and Pydantic schemas. Existing collection APIs often load entire collections; new discovery search paginates in SQL. |
| Remotive, Arbeitnow, Himalayas | IMPLEMENTED | Actual public-feed adapters and adapter tests; real availability is separate from the existence of an adapter. |
| LinkedIn, Handshake, JobStep | NOT IMPLEMENTED | Authorization-dependent stubs, explicitly marked unavailable. No unauthorized scraping added. |
| Persisted listing intelligence | PARTIALLY IMPLEMENTED | Enrichment existed for preview, but ingestion discarded location, salary metadata and important restrictions. Now retained in canonical opportunity fields/evidence. |
| Compensation/date accuracy | BROKEN | Remotive publication date was stored as deadline. Missing Himalayas restrictions were labeled worldwide. Fixed; regression expectations now require unknown states. |
| Deduplication | PARTIALLY IMPLEMENTED | Existing external-ID/URL checks and batch title fallback. Batch fallback incorrectly collapsed distinct requisitions sharing a title. Corrected to use title/location fallback only without stable IDs or URLs. Cross-source URL matches now retain both source references. |
| Transaction handling | PARTIALLY IMPLEMENTED | Company resolution committed in the middle of ingestion; one record error could poison the batch transaction. Uses savepoints/flushes and a PostgreSQL ingestion lock now. |
| Preferences | PARTIALLY IMPLEMENTED | Flat profile strings for city, role type, annual compensation and availability. No typed internship taxonomy, monthly stipend preferences, or editable seasonal ranking rules. Added without deleting old profile fields. |
| Matching | IMPLEMENTED | Deterministic legacy six-component scorer and optional AI insight layer. Added conservative internship-specific eligibility/pay/timing scoring with exclusions and explanations. |
| Planning | PARTIALLY IMPLEMENTED | Legacy planning uses deadline urgency and a fixed May–June deadline bucket named Summer 2027. It does not prove an internship starts in summer. New internship dashboard uses explicit joining fields and source-declared season; legacy workflow view is retained separately. |
| Application lifecycle | IMPLEMENTED | One application per opportunity, explicit state transitions and event history. New details page reuses these APIs for preparation and marking an already-submitted application. |
| Outreach lifecycle | IMPLEMENTED | Draft, submit, approval, readiness and explicit send workflow; no automatic sending introduced. |
| Email delivery | NEEDS VERIFICATION | SMTP integration exists; external delivery not exercised. No messages were sent during this task. |
| Follow-ups | IMPLEMENTED | Persisted schedule and validated lifecycle transitions, with scheduler due processing. Covered by existing isolated tests. |
| Notifications | PARTIALLY IMPLEMENTED | Persistent read state and deduplication existed. Added internship/January/eligibility/source events, dismissal, snooze and type filtering; dismissed notifications no longer regenerate on ordinary sync. |
| Scheduler and history | IMPLEMENTED | Configurable orchestration and persisted AutomationRun records. Manual source executions now also use this history model. Live scheduler remains disabled in local settings. |
| Source health | BROKEN | Health formerly meant only that adapters were registered. Now uses recent persisted source results and reports not-run/failure states. |
| Authentication/authorization | IMPLEMENTED | Fail-closed API token, session cookie HMAC/expiry, Origin checks and method/path allowlist. New endpoints use the same boundary. No account access was broadened. |
| Database/model consistency | BROKEN | `alembic check` exposed redundant profile-email index metadata and run-ID unique-index/constraint disagreement. Aligned models with the existing unique constraints; check now reports no differences. |
| Logging | PARTIALLY IMPLEMENTED | Development SQL echo could log profile/notes bind values; disabled SQL echo and hid bind parameters. Added Windows-safe logging stream handling. |
| Test isolation | IMPLEMENTED | Existing suite redirects to a dedicated test database before engine creation. Tightened database-name validation and disabled real outbound HTTP transports during automated tests. |
| Multi-user production operation | NOT IMPLEMENTED | Existing single-owner authentication has no user tenancy or per-user row isolation. Not presented as a public multi-user launch. |
| Large-volume legacy screens | PARTIALLY IMPLEMENTED | Legacy ranked/planning views still use collection-wide calculations and some per-row reads. New internship search joins company data and limits rows in SQL; preference recomputation batches 250 rows. |

## Verification limits

External email, LinkedIn, Handshake and JobStep were not exercised. AI provider credentials are optional and deterministic internship matching does not require them. Full authenticated browser visual review depends on a local browser sign-in; live HTTP login, BFF, API and database checks are recorded separately. The old screenshot/test reports are historical evidence and were not reused as current test results.

The strict original master brief includes broader classification/import/provider coverage than a bounded deterministic extractor can guarantee. Unknown dates, authorization, pay, skills and eligibility remain visibly unknown. No fabricated listings, compensation, start dates, deadlines or recruiter details were added.
