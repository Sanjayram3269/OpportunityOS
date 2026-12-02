# OpportunityOS internship-first implementation report

2 November 2026. The owner's worldwide discovery, December Chennai, January joining and Summer anywhere-in-India priorities are applied and saved. This is an implementation and verification report, not a declaration that every item in the larger master brief is finished.

## What existed

FastAPI/PostgreSQL/Alembic, a secured Next.js BFF, profile/company/opportunity CRUD, three public discovery adapters, deterministic matching, optional AI, deadline-oriented planning, applications, approval-controlled outreach, follow-ups, notifications, scheduling, history, analytics and export already existed. The old profile preferences were flat strings. Ingestion did not persist most enrichment metadata, and the frontend centered on generic opportunities.

## Implemented and tested

- Typed persistent internship preferences on the existing owner profile. Defaults: internships/research internships, seven technical departments, paid only, minimum INR 10,000/month, unpaid excluded, worldwide discovery, India-resident remote eligibility checks, Chennai first for December, separate January intake, spring, and Summer May–August 2027 across India and worldwide remote. Duration defaults are 8–26 weeks with unknown duration allowed. Preferences can be saved, reset and edited later; legacy profile fields are preserved.
- Searchable eleven-category department taxonomy, parent/child selections, select-all, clear, custom interests, department priority order, skills, company exclusions, education and work preferences. Multiple selections persist. Source descriptions mentioning AI do not automatically become AI engineering roles.
- Editable ordered priority rules with months, arrangement, cities, country and remote eligibility constraints. The default spring rule groups domestic on-site and eligible international remote roles. International on-site opportunities remain discoverable without taking precedence over these priorities.
- Compensation extraction, original text/currency retention and monthly normalization for monthly, weekly, annual, hourly and total project amounts. Hourly conversion requires configured hours; project conversion requires known duration; foreign conversion requires a manually supplied rate. Unknown amounts/frequency/FX never become confirmed qualifying monthly pay. Unpaid, commission-only and equity-only stay excluded in paid-only mode.
- Separate location, work arrangement, remote scope and allowed applicant countries. Explicit country restrictions override worldwide labels. Unknown remote eligibility is excluded from recommendations by default but visible in Explore. Degree, graduation and CGPA mismatches are hard exclusions when source requirements and profile evidence are available. International on-site records flag visa, relocation and local work authorization.
- Structured joining month/start/end/application opening fields separate from application deadline. Explicit season-only records do not receive invented start months. A publication date is no longer a deadline.
- Explainable scores for skills, department, company preference, compensation, timing, location and eligibility; hard exclusions, missing requirements, uncertainty and component breakdowns are returned with records.
- SQL search/filter/sort/pagination, department/specialization multi-selection, pay/minimum stipend, joining, duration, location, arrangement, eligibility, source, score, deadline, saved and recently company-checked filtering. Additional start/opening/deadline range filters are available through the API. Saved searches persist and can be restored.
- Seven dashboard groups generated from saved rules and actual database queries: Chennai December offline; worldwide December remote; January remote/on-site; February–April; Summer India; Summer worldwide remote; other upcoming. January on-site and remote share a dashboard group while retaining distinct ranking tiers.
- Cards/details, original application links, source attribution, verification timestamps, saving, archive/unarchive, interest flags, notes, application preparation and explicit mark-as-applied through the existing application lifecycle. External applications are never submitted by these controls.
- Public Greenhouse company-board integration and bounded official career-page fetching. Saved board tokens and supported company URLs are configurable. Manual URL imports fetch source data; CSV imports are explicitly user supplied, never official verification. URL imports block arbitrary hosts, redirects, credentials and non-HTTPS endpoints; imports are bounded.
- Source execution history reuses AutomationRun. Health uses actual recent outcomes, not adapter registration. Record savepoints, a PostgreSQL advisory ingestion lock and source/URL identity checks protect repeated/concurrent ingestion. Distinct city requisitions sharing a title are retained; cross-source URL duplicates retain evidence from each source.
- Paid internship, January, saved-search, source-detail/compensation-change, eligibility-verification, source-failure and discovery-completion notifications. Existing deadline notifications remain. Added type filters, read, dismissal and 24-hour snooze controls with action errors/loading; ordinary sync does not recreate dismissed records.
- Freelance/contracts have a separate feed. The original workflow overview remains available at `/command-center`.
- Fail-closed auth and CSRF apply to every new API/BFF route. Fixed the missing actual BFF PUT handler exposed by live save testing. SQL bind values no longer log in development. A value-level client bundle scan found no configured secrets.

## Database and API changes

Migration `e701_internship`, following `d6e7f8g9h0i1`, adds 31 structured opportunity/tracking/intelligence fields, profile preference JSON, notification snooze time and discovery/search indexes. It adds no duplicate opportunity/profile/notification table. It does not drop or rewrite existing records. Model metadata for existing email/run-ID uniqueness now matches the original constraints without adding redundant indexes.

A private pg_dump backup was created at the path recorded in `PHASE_1_DATABASE_VERIFICATION.json`. Immediately before/after migration, all old table counts and primary-key fingerprints matched. `python -m alembic check` reports **No new upgrade operations detected**.

New endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| GET / PUT | `/preferences` | Read/save typed owner preferences |
| GET | `/departments` | Department taxonomy |
| GET | `/internships` | SQL search and pagination |
| GET | `/internships/dashboard` | Actual statistics and seven rule-derived groups |
| GET / PATCH | `/internships/{id}` | Evidence, score, application context and user tracking |
| POST | `/internships/import-url` | Fetch a supported official listing |
| POST | `/internships/import-csv` | Bounded user-supplied CSV import |
| POST | `/internships/{id}/reverify` | Fetch the supported source again |
| POST | `/notifications/{id}/dismiss` | Dismiss an attention item |
| POST | `/notifications/{id}/snooze` | Snooze 1–720 hours, default 24 |

Existing discovery, applications, notifications and automation APIs are reused. See `PHASE_1_API_INVENTORY.json` for the route inventory.

New frontend routes: `/preferences`, `/internships`, `/internships/{id}`, `/saved`, `/freelance`, `/command-center`; `/` is now the internship dashboard. Existing `/discover` adds manual URL/CSV imports and source outcome indicators; `/notifications` adds filtering, snooze and dismissal. Components: `PreferencesPage`, `InternshipDashboard`, `InternshipsPage`, `InternshipCard`, `InternshipDetails`. No new runtime dependency or replacement stack was introduced.

## Live discovery results

Fetched **20 distinct company-published Greenhouse internships** from Stripe and Rubrik, and **two official company-page internships** from Alehar and Amazon. Stored **22 new records** alongside all **630 existing opportunities**, for **652 total**. A repeated Greenhouse run produced **0 new rows / 20 duplicate refreshes**. Repeated notification sync produced **0 duplicate notifications**. Details are in `PHASE_1_LIVE_DISCOVERY.json`.

One opportunity currently qualifies for the strict pay/location recommendations: [Alehar — Intern, AI & Software Engineering](https://www.alehar.com/about/careers/tech-intern), Bengaluru, INR 30,000/month, duration advertised as 2–4 months. Joining date is not disclosed, so it appears under Other Upcoming rather than December or January. Academic eligibility remains for review.

[Amazon Support Engineer Intern 2027](https://www.amazon.jobs/en-gb/jobs/10498163/support-engineer-intern-2027) mentions Bengaluru and Chennai but does not disclose an exact joining month or stipend. [Stripe's Bengaluru software internship](https://stripe.com/careers/listing/software-engineer-intern/8031833) is also a real official listing, but the source does not establish December/January joining or a qualifying stipend. These remain explorable, not represented as confirmed paid December matches.

No fetched source confirms a qualifying December or January start. Empty groups are accurate, not populated with sample listings. The 45 active internship records include older records needing verification; the default recommendation feed does not treat those as verified paid roles.

## Verification executed

| Check | Actual result |
| --- | --- |
| Full backend regression suite | **1,292 passed**, one existing warning |
| New internship backend scenarios | 60 additional tests within that total |
| Frontend Vitest | **104 passed**, six suites |
| ESLint | Passed, zero lint errors/warnings |
| TypeScript `tsc --noEmit` | Passed |
| Next.js production build | Passed |
| Live HTTP login → BFF → API → PostgreSQL | **22/22 checks passed**, including preference PUT and CSRF |
| Live source fetch and idempotence | Executed, real company sources; 22 new records, zero repeat inserts |
| Notification sync idempotence | Executed, zero repeat notifications |
| Development schema drift | `alembic check` passed |
| Client bundle secret-value scan | 29 JS files scanned; zero configured secret values |
| Database connection recovery helper | Executed in read-only check mode; application driver connects to the preserved development DB |

Tests ran on a separate temporary PostgreSQL cluster at loopback port 55439 using `opportunityos_test`. They did not run on `opportunityos`. The test harness now blocks real outbound HTTP so adapter fixtures cannot consume provider limits or ingest changing external records during tests. Current output: `phase1-backend-test.txt`, `PHASE_1_HTTP_VERIFICATION.json`, `PHASE_1_CLIENT_SECRET_SCAN.json`.

Next.js emits a non-failing warning about a package-lock outside the Git repository, and Vitest emits an existing Vite config-loader warning. Neither is a lint/type/build failure.

## Exact local commands

From `C:\Users\SANJAYRAM\OpportunityOS\apps\api`:

```powershell
.\.venv\Scripts\python.exe scripts/check_local_database.py
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

From `C:\Users\SANJAYRAM\OpportunityOS\apps\web`:

```powershell
npm run dev -- --port 3001
# Or use the verified production build:
npm run build
npm run start -- --port 3001
```

From the repository root, with both servers running:

```powershell
apps/api/.venv/Scripts/python.exe docs/phase1_live_smoke.py
```

For frontend verification, from `apps/web`:

```powershell
npm run lint
npx tsc --noEmit
npm test
npm run build
```

For backend tests, provide a non-development PostgreSQL instance with an administrative database account able to create a disposable test database. The harness creates/wipes only the validated database name ending in `_test` and refuses a development/test-name collision. This session used an independently initialized temporary cluster, not the Docker development database:

```powershell
# Run from apps/api. This address is valid only while this session's test cluster is running.
$env:DATABASE_URL = 'postgresql+psycopg://phase1_test@127.0.0.1:55439/opportunityos_phase1_sandbox'
.\.venv\Scripts\python.exe -m pytest -q --disable-warnings
Remove-Item Env:DATABASE_URL
```

Do not point a destructive test harness at a development database or volume. No database reset command is needed to run the application.

## First use and preferences

1. Open [OpportunityOS](http://localhost:3001) and sign in with the existing local sign-in token. It remains in `apps/web/.env.local`; it was not printed or changed.
2. Open Preferences. Your supplied priorities are already saved. Add/confirm your skills, academic details and authorization; edit departments, stipend, joining months, arrangements, durations and ranking rules as needed. Save applies the changes and recalculates internship scores.
3. Open Discover. Run Official company boards or Official career pages. The source result and history show actual outcomes. Supported URLs and company boards are editable in Preferences.
4. Open Internship discovery. The default view applies strict preferences. Enable Explore to inspect unknown compensation/eligibility records. A failed hard condition is shown on the record.
5. Open details, review source/evidence and eligibility, save it, add notes or prepare an application. Use Open original application to apply yourself; Mark as applied changes only the internal tracker.
6. Use Saved internships and Attention for follow-up. Source executions appear in Automation history. Scheduled discovery remains opt-in via existing server settings; no external message/application is sent by a discovery cycle.

## Connection repair and data preservation

The Docker PostgreSQL 17 credentials were already correct; the Windows PostgreSQL 18 service intercepted localhost connections. DATABASE_URL now targets Docker Desktop's verified current WSL address. No passwords, containers, volumes or existing data were reset. Docker's WSL address can change on restart. If the check fails after a restart:

```powershell
# From apps/api: recovers only existing Docker credentials in memory,
# verifies SQLAlchemy identity first, and updates only DATABASE_URL.
.\.venv\Scripts\python.exe scripts/check_local_database.py --repair
```

The helper stops if it cannot verify the expected Docker database; it never guesses/reset passwords or changes Windows services. Restart the API after a successful repair. Port 3000 belongs to another app and was not stopped.

## Explicit limitations and remaining Phase 2 work

**Implemented but not externally verified:** live SMTP delivery and optional AI insights. These require the owner's appropriate provider configuration if wanted; core discovery and matching require neither. The legacy public feed adapters are covered by tests; this task's fresh live ingestion used the new official sources.

**Partially implemented:** conservative extraction from variable company descriptions; full combinations of degree equivalences, graduation ranges, shifts, research/contract internship subtypes and international work authorization require richer source schemas and owner evidence. Undisclosed facts stay unknown. Positive and excluded industry preferences use existing Company.industry evidence; missing industries remain unknown. Saved-search alerts obey hard preferences and deduplicate across repeated syncs. Source changes update one attention record per opportunity and record change evidence, rather than keeping full historical copies of every source page. Foreign FX rates are manual and have no automatic refresh service. Detailed hourly workload and project duration cannot be guessed. Arbitrary company URL import is intentionally not a universal scraper: it supports Greenhouse and the named company hosts. Company logo/overview enrichment and comprehensive contact verification are not implemented.

**Legacy compatibility:** older `/planning` and `/command-center` summer buckets remain deadline-based workflow views. The internship dashboard and its group definitions use actual joining evidence. Existing generic collection/ranking APIs retain their previous scaling limitations; new internship pages paginate in SQL. A bulk rescore on preference save is synchronous, although bounded in memory; move it to a durable worker for a large multi-user deployment.

**Not implemented:** authorized LinkedIn/Handshake/JobStep integration, arbitrary institution/career-portal discovery, multi-tenant accounts/RLS, durable distributed job scheduling, source-level rate-limit/caching controls and comprehensive source staleness/closure reconciliation. Do not treat this single-owner release as a completed public multi-user production launch.

**Browser verification:** the live frontend opens and the real HTTP/BFF workflow passes. A browser tab was opened at the local sign-in screen and the owner was asked to sign in for a final authenticated visual review. No authenticated dashboard screenshot or manual mobile viewport review is claimed. Component/UI tests exercise the real preference, search, detail and dashboard components.

The larger master brief's entire definition-of-done is therefore **not marked complete**. The personal-priority workflow, safe data migration, real-source ingestion and the listed checks are implemented and verified; the above gaps are explicit rather than represented by sample data or fabricated integration success.
