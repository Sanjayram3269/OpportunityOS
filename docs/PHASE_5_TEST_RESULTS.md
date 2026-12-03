# Phase 5 Test Results

## Isolation and migration

The automated suites ran against a dedicated PostgreSQL database on `127.0.0.1:55439`. The browser used a separate database and a production Next.js build connected to an isolated API with SMTP disabled. The `e704_applications` to `e705_recruiter_intelligence` upgrade preserved previously inserted company, lead and message fixtures and their IDs. The real development connection timed out during PostgreSQL startup in the read-only SQLAlchemy probe, and the Docker Desktop Linux engine returned HTTP 500 for container inspection. The development database was untouched.

## Browser acceptance

The production browser session signed in with a fixture token, added cited research and a synthetic contact, confirmed the source, linked the opportunity, drafted a LinkedIn message from a cited excerpt, completed each approval step, recorded a simulated manual send, scheduled a reminder and recorded an interview invitation. The reminder changed to cancelled and the contact timeline included the evidence and all outreach events. No profile opened in LinkedIn and no real message was sent.

The browser measured 1440, 820 and 390 pixels without horizontal document overflow, and exercised both color schemes. The first screenshots exposed a wrapped Search label and weak dark-mode disclosure-label contrast. Those styles were corrected in the workspace.

[Desktop fixture screenshot](verification/phase5-browser/desktop-research.jpg) · [Mobile fixture screenshot](verification/phase5-browser/mobile-research.jpg)

## Automated verification

| Check | Result |
| --- | --- |
| Full backend regression | 1,398 passed |
| Focused relationship, SMTP and notification regression | 115 passed |
| Full frontend suite | 137 passed across 10 files |
| ESLint | Passed |
| TypeScript and Next.js production build | Passed |

An earlier backend run reported two LibreOffice DOCX rendering failures in the existing résumé suite while the browser test services were active. The final standalone run passed both cases. The final build includes the layout fixes found during browser testing. The browser automation connection closed after the initial responsive check, so the screenshots document the earlier build.

The isolated backend, targeted verification, frontend and production build console logs (`PHASE_5_BACKEND.log`, `PHASE_5_TARGETED.log`, `PHASE_5_FRONTEND.log`, `PHASE_5_BUILD.log`) were captured locally. `.log` files are local-only evidence and are not committed.

## Final acceptance · November 22, 2026

The target in the application settings was `172.18.16.103:5432/opportunityos`. Its configured connection and diagnostic probes for `127.0.0.1:5432` and `[::1]:5432` all timed out. PostgreSQL returned no SQLSTATE, so authentication and server identity could not be established. The development database was not migrated or used for test writes.

The newest archive found, dated November 3, matches the original manifest hash and has the PostgreSQL custom-archive header. The current database was unavailable for record-level comparison. A separate populated `e704_applications` test database was upgraded to `e705_recruiter_intelligence`. A before-and-after comparison found identical IDs and existing column values for companies, leads/contacts, opportunities, applications and outreach drafts. The new company research table, company foreign key, and nullable lead and message metadata columns were verified.

The browser ran against the local production build with a fixture profile, approved résumé claim and campaign. It saved cited research, added and verified a synthetic contact, linked an opportunity, generated and edited a draft with the selected claim, and validated the pending Action Center link, exact approval and manual handoff. It recorded a simulated send, scheduled a reminder, and observed cancellation after a recorded reply. The campaign reflected the new outcome. All six light/dark combinations at 1440, 820 and 390 pixels had zero horizontal document overflow. The browser also verified rejection of unauthenticated access, a disallowed request origin, and a non-allowlisted research destination. Focused backend cases covered approval invalidation, revoked evidence, duplicate-contact suppression and delivery retries.

The SMTP host, authentication user, password and sender were absent from the effective development settings. Mocked delivery and browser handoff were verified. Provider acceptance, mailbox delivery and private integrations remain unverified.

[Desktop dark](verification/phase5-acceptance-browser/workspace-1440-dark.jpg) · [Mobile light](verification/phase5-acceptance-browser/workspace-390-light.jpg) · [Six layout results](verification/phase5-acceptance-browser/results.json)

| Final check | Actual result |
| --- | --- |
| Full backend regression | 1,400 passed, 2 deprecation warnings |
| Focused relationship, delivery and notification regression | 117 passed |
| Frontend | 137 passed across 10 files |
| TypeScript and ESLint | Passed |
| Next.js production build | Passed |
| Browser | Isolated lifecycle and six viewport/theme combinations passed |
| Additive upgrade rehearsal | All five fixture tables preserved IDs and existing column values |
| Development database and real-record acceptance | Blocked by connection timeout |
| External SMTP | Configuration absent. Mocked behavior only. |

## Populated isolated rehearsal · November 22, 2026

The reviewed `e704` and `e705` hashes matched. A populated isolated database upgraded from `e703_resume` to `e705_recruiter_intelligence` with every existing row count, primary key and existing-column digest preserved across 26 non-Alembic tables. The public table count increased from 27 to 31.

The focused backend suite passed 117 tests, the frontend passed 137, and TypeScript completed. The run stopped at ESLint after exit code 1 with no diagnostic. The full backend regression was halted, and the build and fresh browser checks remain pending for this run. [Isolated acceptance report and logs](PHASE_5_ISOLATED_FINAL_ACCEPTANCE.md)

## Sequential isolated acceptance · November 22, 2026

The replacement run executed the backend regression, frontend checks and browser workflow in sequence. The preliminary ESLint diagnostic used the existing `npm run lint` script and Next.js rules with Node 22.19.0 and npm 11.15.0. No rules or application code changed. The independent run passed in 18.63 seconds with empty stderr and no Windows resource-exhaustion event during the command. The earlier exit without a lint diagnostic did not recur. Its cause remains unconfirmed. In the table below, `stdout`, `stderr` and `.log` captures are local-only evidence: those extensions are excluded from version control, and the JSON execution records beside them remain local files.

| Check | Status | Evidence |
| --- | --- | --- |
| Populated migration and preservation | Passed in the preceding isolated rehearsal. | [Preservation results](verification/phase5-isolated-final/rehearsal.json) |
| Independent ESLint | Passed. Exit 0. | [Execution record](verification/phase5-sequential/eslint-independent.json) · local `eslint-independent.stdout`/`.stderr` |
| Full backend regression | Passed. 1,400 passed, 0 failed, 0 skipped, 2 deprecation warnings. Pytest ran for 255.15 seconds. | local `backend.log` |
| Focused backend and frontend suites | Passed in the preceding run. 117 focused backend tests and 137 frontend tests. The current full backend run includes the focused suite. | local `targeted.log` · local `frontend.log` |
| TypeScript | Passed. Exit 0 in 8.20 seconds. | [Execution record](verification/phase5-sequential/typescript.json) · local `typescript.stdout`/`.stderr` |
| ESLint before production build | Passed. Exit 0 in 29.30 seconds, with empty stderr. | [Execution record](verification/phase5-sequential/eslint.json) · local `eslint.stdout`/`.stderr` |
| Production build | Passed. Exit 0 in 26.02 seconds. Next.js warned about an unrelated parent-directory lockfile. | [Execution record](verification/phase5-sequential/build.json) · local `build.stdout`/`.stderr` |
| Fresh browser workflow | Passed on Edge with fresh synthetic data and fixture-only API, BFF and database endpoints. | [Execution record](verification/phase5-sequential/browser-fresh.json) · local `browser-fresh.stdout`/`.stderr` |
| Failed or blocked checks | None in the completed sequential sequence. An initial Chrome launch stalled before the workflow reached the API. Edge completed the acceptance run. | [Completed Edge run](verification/phase5-sequential/browser-fresh.json) |
| Live migration and real-record smoke check | Not tested. This run had no live database access. | [Readiness and approval gates](PHASE_5_DEVELOPMENT_DB_READINESS.md) |
| Real delivery and external integrations | Not tested. Automation was disabled, SMTP was disabled, and all recorded delivery outcomes were synthetic. | [Owner setup](PHASE_5_OWNER_SETUP.md) |

Browser assertions covered saved company citations, contact import and verification, ranking and provenance, research and opt-in résumé claims, exact approval, stale-digest rejection and revoked-claim edit and delivery rejection. They also covered both manual handoffs, encoded email draft content, simulated sent and cancelled reconciliation, replay rejection, contact suppression, cooldowns and the daily outreach cap. Campaign reporting, weekday reminders and cancellation after reply, Action Center review links, unauthorized access, origin checks and a denied research destination passed.

All six light and dark combinations at 1,440, 820 and 390 pixels passed with zero document overflow and correct keyboard order from company search to its Search button. [Responsive results](verification/phase5-sequential/browser/results.json) · [Desktop light](verification/phase5-sequential/browser/workspace-1440-light.jpg) · [Desktop dark](verification/phase5-sequential/browser/workspace-1440-dark.jpg) · [Tablet light](verification/phase5-sequential/browser/workspace-820-light.jpg) · [Tablet dark](verification/phase5-sequential/browser/workspace-820-dark.jpg) · [Mobile light](verification/phase5-sequential/browser/workspace-390-light.jpg) · [Mobile dark](verification/phase5-sequential/browser/workspace-390-dark.jpg)

## Current-state regression · December 3, 2026

A full local regression ran against `main` at commit `f4b33e2`, after the live database had been recovered and migrated to the head revision. The counts below replace the earlier ones as the current baseline; the dated sections above stay as the record of their own runs.

| Check | Result |
| --- | --- |
| Full backend regression, authoritative run | 1,408 passed, 0 failed, 2 deprecation warnings, on a disposable PostgreSQL 18 cluster at `127.0.0.1:55439` |
| Full backend regression, Docker-hosted diagnostic run | 1,407 passed, 1 failed: the fixture-port guard in `test_source_workspace.py`, which asserts port 55439 and cannot pass on the development instance |
| Frontend | 139 passed across 10 files |
| ESLint, `tsc --noEmit`, production build | Passed, exit 0; the build emitted 33 of 33 pages |
| Alembic | Single head `e705_recruiter_intelligence`; the live database is at that head; `alembic check` reported no new upgrade operations |
| Live database | `opportunityos` on PostgreSQL 17.11: 31 public tables, 6,027 data rows plus the `alembic_version` row; unchanged after the suites |
| Local startup and authenticated smoke check | API `/health/ready` 200 with `database: connected`; web app 200 on port 3001; sign-in succeeded, the session reported authenticated, and the BFF opportunity list returned 200 with 1,229 items; the session cookie was HttpOnly and SameSite=Lax |

The backend suite created, wiped and re-migrated its own `opportunityos_test` database on the isolated cluster and refused the development database. One earlier frontend run hit a transient Vitest V8 worker crash; the canonical `npm test` run then passed 139 of 139 and it did not recur.

### Five-template DOCX batch · December 3, 2026

The product exports one approved version at a time through `POST /versions/{id}/export`; it has no batch endpoint or batch UI. Acceptance reused that renderer through `scripts/phase3_export_qa.py`, which walks the five templates in order and stops at the first failure. Output went to a disposable temporary directory, not to the repository.

| Check | Result |
| --- | --- |
| Templates | minimal, technical, research, aiml, software |
| Batch outputs | 10 of 10 files from the simple and rich fixtures passed ZIP validity, A4 geometry, Arial 11 pt body, 11.3 mm and 13.4 mm margins, one page, LibreOffice and pypdf verification, no leftover placeholders or duplicated sections, and distinct section orders |
| Focused suites | Five-template product test 5 passed; full `test_resume_intelligence.py` 60 passed; `test_export.py` with `test_application_workspace.py` 61 passed |

Behaviour the acceptance loop does not guarantee: it is fail-fast, so one failing template leaves the remaining ones unrendered; the API export endpoint adds a new `resume_exports` row per call and is not idempotent; and rerunning the loop produced content-identical DOCX files whose SHA-256 values differed because ZIP entry timestamps change. An identity-only version renders no headings, an empty item list renders a valid one-page DOCX (API approval rejects zero included items before that point), and an unrecognised template category is dropped rather than rejected. Missing item `text` raises `KeyError`, which no current request path reaches.
