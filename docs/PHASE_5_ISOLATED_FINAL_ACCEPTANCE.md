# Phase 5 isolated acceptance report

**November 22, 2026 · Stopped at the lint gate**

The populated migration rehearsal passed. The acceptance run stopped after the frontend command sequence exited during ESLint with code 1. Its log contained the command banner and no lint diagnostic. Windows logged a resource-exhaustion event during the run, but the evidence does not establish why ESLint exited. The full fixture regression was halted, and this run did not reach the production build or fresh browser acceptance.

## Migration review and rehearsal

| Check | Result |
| --- | --- |
| `e704_application_preparation.py` SHA-256 | `3BDB4B1C0D2DEEF9A956A0CD9917D4DB05C64D49B30CF451024C2CE1A1D2F1B2`, matches the reviewed file |
| `e705_recruiter_intelligence.py` SHA-256 | `C33436B227B44E8C3376FE3A270B1BD0DDAD701A0474DC65BCFAF36D81614859`, matches the reviewed file |
| Offline SQL | Rendered the complete `e703_resume` → `e704_applications` → `e705_recruiter_intelligence` chain. It contained four table creations, corresponding indexes, two nullable column additions and Alembic revision updates. |
| Populated rehearsal | Passed on PostgreSQL 18 at `127.0.0.1:55439`, database `opportunityos_phase5_final_upgrade_test`. Revision advanced from `e703_resume` to `e705_recruiter_intelligence`. Public tables increased from 27 to 31. |
| Preservation | Counts, primary keys and existing-column row digests matched across all 26 pre-existing non-Alembic tables. |
| New schema | Verified the four expected tables, their foreign-key targets, and the company research index. The new JSON columns were null on existing lead and message fixtures. |

The six populated tables each had one synthetic row. `applications`, `companies`, `leads`, `messages`, `notifications` and `opportunities` each retained ID `1` and an identical digest of existing values. The other 20 pre-existing non-Alembic tables remained empty. The fixture run establishes behavior on the populated test schema rather than live PostgreSQL 17.11. [Offline preview](verification/phase5-isolated-final/upgrade.sql) · [Preservation comparison](verification/phase5-isolated-final/rehearsal.json) · [Rehearsal log](verification/phase5-isolated-final/rehearsal.log)

## Regression and browser results

| Check | Fresh result |
| --- | --- |
| Focused backend | 117 passed. [Log](verification/phase5-isolated-final/targeted.log) |
| Full backend | Interrupted after the stop condition. The last printed progress marker was 87%. The partial log supplies no final pass count. [Log](verification/phase5-isolated-final/backend.log) |
| Frontend | 137 passed across 10 files. [Log](verification/phase5-isolated-final/frontend.log) |
| TypeScript | `tsc --noEmit` completed successfully and the sequence advanced to ESLint. |
| ESLint | Frontend sequence exited with code 1 at this step, with no diagnostic or completed lint result. [Log](verification/phase5-isolated-final/lint.log) |
| Production build | Pending. The command was gated on a successful lint run. |
| Fresh browser | Pending. The fixture API and BFF were prepared but never started. Previous screenshots and test results remain historical evidence. [Earlier results](PHASE_5_TEST_RESULTS.md) |

The fixture cluster was stopped after the regression was halted. Automation was disabled and SMTP remained unconfigured in the executed fixture processes. The recovered database, configuration and existing backups were outside the execution scope. No external outreach or application submission occurred.

Acceptance remains incomplete. A subsequent approved run should resolve the lint gate, finish the full backend and production build, and capture fresh browser evidence against the approved matrix. Live migration remains a separate approval decision.
