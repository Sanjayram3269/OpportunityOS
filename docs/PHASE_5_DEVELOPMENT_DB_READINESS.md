# Phase 5 development database readiness

**November 22, 2026 · Decision required before execution**

**Status update · December 3, 2026.** The migration decision recorded here has been executed. A read-only query through the API's database configuration found the live database at `e705_recruiter_intelligence` with 31 public tables and 6,027 data rows. Everything below remains the record of the pre-migration assessment and the approved command plan; it is not an instruction to run those commands again. This update did not re-verify the backup archives, and real-record acceptance and external delivery remain open. [Current results](PHASE_5_TEST_RESULTS.md)

At the time of the assessment, the recovered database was reachable, and the API could start against it. **The live schema was still at Phase 3 and could not serve the full Phase 5 workflow.** Both `e704_applications` and `e705_recruiter_intelligence` were pending. This report records the read-only assessment and proposes the next steps for owner approval.

## Stage 1 · Read-only findings

| Check | Finding |
| --- | --- |
| Connection and identity | The API's existing SQLAlchemy configuration reached `opportunityos` as `opportunityos` on PostgreSQL 17.11. PostgreSQL confirmed a read-only transaction. The earlier connection-timeout entries in the Phase 5 notes describe the state before recovery. |
| Live revision and repository head | Live has one revision, `e703_resume`. The local Alembic graph has one head, `e705_recruiter_intelligence`, whose parent is `e704_applications`. |
| Live compatibility | The 27 public tables exclude all three Phase 4 application tables and Phase 5's `company_research`. The existing `leads` and `messages` tables lack `intelligence` and `review_packet`, respectively. Routes that select those models or tables are incompatible with the current schema. |
| API startup | The FastAPI lifespan started and shut down in an in-process probe using the real database configuration and a read-only connection default. The configured scheduler was already disabled. `GET /health` and `GET /health/ready` returned HTTP 200. The readiness endpoint runs `SELECT 1`, so it establishes connectivity only. |
| Migration permissions | The connected role has `CREATE` on `public` and owner-role privileges for the five relevant existing tables checked. DDL locks and concurrent activity still need preflight review. |
| Application environment | The existing API token, matching Next.js BFF API token, login token, sufficiently long session secret and explicit allowed origins were present in the effective local development and production configurations. The BFF upstream is `http://localhost:8000`. No secret values were reported. |
| Optional credentials | SMTP host, authentication user, password and sender are absent. The AI provider key is also absent. Template drafting, mock delivery and manual handoff do not require either. Private LinkedIn directory and inbox integrations require separate authorization. |
| Backup and data | The November 22 archive still hashes to `94496A5EE35FDFBEA44D04AF171773AA6ED71D8CD11679D804E2B3B0B56FAC6E`. The preceding integrity check matched all 27 public tables and their key sets to this archive. No migration or live writes occurred in this readiness assessment. |
| Repository | The working tree contains existing modified and untracked work, including the reviewed migration files and tests. Review the file hashes again immediately before executing any approved command. |

[Live integrity report](OPPORTUNITYOS_LIVE_DATABASE_INTEGRITY_REPORT.md) · [Previous isolated results](PHASE_5_TEST_RESULTS.md)

### Upgrade review

| Revision | Forward operations | Risk |
| --- | --- | --- |
| `e704_applications` | Creates `application_reviews`, `application_preparations`, and `application_submissions` with their indexes and constraints. No data backfill. | Creating foreign keys takes locks on referenced tables. Cascades apply to later deletes, so acceptance must leave existing records alone. |
| `e705_recruiter_intelligence` | Creates and indexes `company_research` with a company foreign key. Adds nullable JSON columns `leads.intelligence` and `messages.review_packet` without defaults. | `ALTER TABLE` needs an exclusive lock even for nullable additions. Existing records should get null metadata. Confirm that no business-record values change. |

Both forward paths are additive. Neither contains a drop, truncate, delete, update, or backfill. Both downgrades drop tables or columns and are excluded from this plan. Alembic uses PostgreSQL transactional DDL. A lock or statement timeout should stop the attempt for inspection. The expected public table count after the chain is 31. [Phase 4 migration](../apps/api/alembic/versions/e704_application_preparation.py) · [Phase 5 migration](../apps/api/alembic/versions/e705_recruiter_intelligence.py)

## Stage 2 · Acceptance matrix

**Write-based testing belongs in a disposable database on a separate PostgreSQL instance.** The live smoke check is limited to authenticated reads. The existing isolated reports record 1,400 backend tests, 117 focused tests and 137 frontend tests. The browser run verified 1,440, 820 and 390 pixels in light and dark. The populated migration rehearsal covered `e704` to `e705`. A populated `e703` to `e705` rehearsal remains part of this plan.

| Area | Existing implementation | Existing coverage | Remaining verification | Writes and isolation |
| --- | --- | --- | --- | --- |
| Company research and citations | Cited observations, revisions, listing refresh and company research view | Backend research and rank test, browser citation persistence | Reopen a cited observation, confirm source text and history, and exercise forbidden source and cross-company association cases | Viewing is read-only. Saving and refreshing write. Use stubbed source responses and isolated fixtures. |
| Contact discovery and verification | Cited manual entry, CSV import, approved-company source parsing, corrections and MX status | Backend tests for bounded official search, conflicts, correction and mocked MX. Browser confirmed contact provenance. | Verify an import, conflict handling, stale evidence and verification transitions with a sample source | Writes contact and history rows. Mock external probes and use isolated fixtures. |
| Ranking and provenance | Rule-based scoring, documented associations and verification evidence | Backend ranking test and browser association | Cross-check score factors, provenance links, dates, and suppression visibility with several controlled records | Ranking is read-only. Association and setup write. Both are fixture-safe. |
| Evidence-based drafting | Templates compose from approved claims and selected research | Isolated browser draft and edit, backend approved-evidence test | Verify a draft without selected claims omits them, and a sourced draft retains the reviewed excerpts | Drafting and editing write. Fixture-safe. |
| Résumé claim validation | Approved-version and claim checks, evidence eligibility and fail-closed editing of revoked evidence | Backend tests for opt-in, revoked claim and blocked handoff | Revoke a claim after approval and verify edits, approval and delivery remain blocked until a new valid draft exists | Writes to claim and draft fixtures only. |
| Exact approvals | Digest covers recipient, channel, body and evidence. Review and delivery are separate confirmations. | Backend recipient-change and edit tests, frontend stale-approval and confirmation tests, browser approval flow | Verify stale digest on edited body, changed destination and changed evidence. Check that no delivery attempt is recorded. | Approval and setup write. Fixture-safe. |
| Email and LinkedIn manual handoff | Copy text, email draft or profile link, and separate manual-send record | Browser exercised LinkedIn handoff. Backend and frontend verified the state transitions. | Check email draft encoding and LinkedIn profile destination without launching external navigation. Verify no sent state before explicit confirmation. | Handoff and sent confirmation write. Fixture-safe with synthetic recipients and no external actions. |
| Simulated delivery and reconciliation | Mockable SMTP, uncertain delivery state, reconciliation and audit trail | SMTP success and failure mocks plus managed-route no-retry assertions. Prior browser recorded a simulated handoff. | Reconcile a mock uncertain attempt as sent and cancelled on separate drafts. Reject replay and stale digest. Inspect the audit trail. | State transitions and audit write. Stub SMTP completely. |
| Suppression and cooldowns | Do-not-contact, canonical LinkedIn identity, cooldown and daily cap | Backend suppression and encoded-alias tests. The uncertain delivery test blocks retry. | Exercise a recent-send cooldown, configured cap, and suppression before and after approval | Controls are checked on delivery. Setup and permitted transitions write. Fixture-safe. |
| Campaigns and follow-ups | Campaign counts, follow-up reminders and cancellation on reply | Isolated browser campaign and cancellation workflow plus backend reminder test | Verify count grouping, weekday due date and cancellation when a reply is recorded | Reports read. Scheduling and reply logging write. Fixture-safe. |
| Action Center | Managed review task with direct draft link and deduplication | Backend test for one managed review item. Browser opened the exact pending-review link. | Check task completion after review and stale or duplicate review entries | Task list reads. Task creation and completion write. Fixture-safe. |
| Authentication and access control | API bearer token, signed web session, BFF route allowlist, origin checks, bounded research sources | Backend authentication, frontend BFF tests, browser unauthorized, cross-origin and non-allowlisted source rejection | Repeat session and denied-origin checks. Test authenticated reads against live after migration, with database read-only mode enforced. | Read gates are safe live. Test state-changing authorization only on fixtures. |
| Responsive UI | Company and contact lists, approval controls, timeline, campaign and follow-up views | Browser verified six viewport/theme combinations and prior styling fixes | Recheck focus order, labels and horizontal overflow across the six combinations on fresh fixtures | Navigation and layout checks read. Setup writes only to fixtures. |

## Stage 3 · Proposed commands and approval gates

The commands below are for the **next approved stage**. Start with the isolated rehearsal and regression. Keep the developer API and automation quiescent for any later live migration window. Test on synthetic data, and record simulated results only in the fixture database.

### 1. Verify the review inputs and preview SQL

Run from the repository on PowerShell 7.4 or later. The Alembic range uses offline SQL generation and shows both required transitions without connecting to PostgreSQL.

```powershell
Set-Location 'apps/api'
$archive = Join-Path $env:USERPROFILE '.codex\backups\opportunityos\opportunityos-live-20261122-102319.dump'
$expected = '94496A5EE35FDFBEA44D04AF171773AA6ED71D8CD11679D804E2B3B0B56FAC6E'
if ((Get-FileHash -LiteralPath $archive).Hash -ne $expected) { throw 'Original backup checksum changed' }
Get-FileHash alembic/versions/e704_application_preparation.py,alembic/versions/e705_recruiter_intelligence.py
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m alembic upgrade 'e703_resume:e705_recruiter_intelligence' --sql
if ($LASTEXITCODE) { throw 'Offline Alembic preview failed' }
```

Reviewed SHA-256 values are `3BDB4B1C0D2DEEF9A956A0CD9917D4DB05C64D49B30CF451024C2CE1A1D2F1B2` for `e704` and `C33436B227B44E8C3376FE3A270B1BD0DDAD701A0474DC65BCFAF36D81614859` for `e705`. Stop and review again if either differs.

### 2. Run isolated acceptance

The test harness drops and recreates the selected test schema. A separate database name on the live server is insufficient here. The existing dedicated loopback fixture cluster and portable PostgreSQL tools are available locally. Use a fresh PowerShell process for these commands so the test database override cannot reach a later production command. The commands below start at the repository root.

```powershell
Set-Location 'apps/api'
$pg = Join-Path $env:LOCALAPPDATA 'OpportunityOS-isolated-pg18\package\native\bin\pg_ctl.exe'
$cluster = Join-Path $env:LOCALAPPDATA 'Temp\opportunityos-phase4-isolated'
if (!(Test-Path -LiteralPath "$cluster/PG_VERSION") -or
    (Get-NetTCPConnection -State Listen -LocalPort 55439 -ErrorAction SilentlyContinue)) {
  throw 'The dedicated fixture cluster or port could not be verified'
}
& $pg -D $cluster -l "$cluster/acceptance.log" -o '-h 127.0.0.1 -p 55439' -w start
if ($LASTEXITCODE) { throw 'Fixture cluster startup failed' }
try {
  $env:DATABASE_URL = 'postgresql+psycopg://phase4_test@127.0.0.1:55439/phase4_isolated'
  $env:OPPORTUNITYOS_TEST_DB = 'opportunityos_phase5_final_acceptance_test'
  .\.venv\Scripts\python.exe -m pytest -q tests/test_relationship_workspace.py tests/test_email_delivery.py tests/test_notifications.py
  if ($LASTEXITCODE) { throw 'Focused fixture checks failed' }
  .\.venv\Scripts\python.exe -m pytest -q
  if ($LASTEXITCODE) { throw 'Full fixture regression failed' }
} finally {
  Remove-Item Env:DATABASE_URL,Env:OPPORTUNITYOS_TEST_DB -ErrorAction SilentlyContinue
  & $pg -D $cluster -m fast -w stop
}
```

For the populated migration rehearsal, use a separate synthetic fixture database on that same loopback instance. Migrate it to `e703_resume`, seed linked company, lead, opportunity, application, message and notification rows, capture their IDs and existing values, run the exact target upgrade against that fixture, and compare. For browser testing, start a separate fixture API and BFF under fixture-only configuration with automation off and SMTP disabled. Use the matrix above as the browser checklist. The previous browser evidence documents the baseline, while the next run must use fresh fixtures instead of replaying recent state. [Previous browser evidence](verification/phase5-acceptance-browser/results.json) The frontend commands below start at the repository root.

```powershell
Set-Location 'apps/web'
npm test -- --maxWorkers=1
if ($LASTEXITCODE) { throw 'Frontend tests failed' }
npx --no-install tsc --noEmit
if ($LASTEXITCODE) { throw 'TypeScript failed' }
npm run lint
if ($LASTEXITCODE) { throw 'Lint failed' }
npm run build
if ($LASTEXITCODE) { throw 'Production build failed' }
```

### 3. Capture a pre-upgrade snapshot and a new private archive

After explicit owner approval for live work, use a separate PowerShell process with the existing API environment. Verify revision and mount before backing up. Write the archive to a **new** filename so the existing November 22 archive remains untouched. PowerShell 7.4 or later is required here to preserve native binary output. The commands below start at the repository root. Check the new archive's structure locally with the existing offline reader or a compatible `pg_restore --list` before proceeding. A checksum alone is insufficient.

```powershell
Set-Location 'apps/api'
if ($PSVersionTable.PSVersion -lt [version]'7.4') { throw 'PowerShell 7.4 or later required' }
docker inspect --format '{{.State.Health.Status}} {{range .Mounts}}{{.Name}} {{.Destination}}{{end}}' opportunityos-postgres
docker exec opportunityos-postgres psql -X -U opportunityos -d opportunityos -v ON_ERROR_STOP=1 -Atc 'BEGIN READ ONLY; SELECT current_database(), current_setting(''server_version''), version_num FROM public.alembic_version; ROLLBACK;'
$folder = Join-Path $env:USERPROFILE '.codex\backups\opportunityos'
$nextArchive = Join-Path $folder ('pre-e705-' + [guid]::NewGuid().ToString('N') + '.dump')
if (Test-Path -LiteralPath $nextArchive) { throw 'Backup destination already exists' }
docker exec opportunityos-postgres pg_dump -U opportunityos -d opportunityos --format=custom > $nextArchive
if ($LASTEXITCODE -or (Get-Item -LiteralPath $nextArchive).Length -eq 0) { throw 'Backup command failed' }
Get-FileHash -LiteralPath $nextArchive -Algorithm SHA256
```

Use the following read-only command before and after migration. Save its output locally under two new filenames. Compare the `preserved_tables` maps exactly. The digest covers each existing row projected onto baseline columns, so it also detects changed non-key values. Verify that `revision` advances as expected and that the four added tables have the expected definitions. The original November 22 file remains the historical reference for the earlier verification.

```powershell
$env:PGOPTIONS = '-c default_transaction_read_only=on -c statement_timeout=15000'
@'
import hashlib, json
from psycopg import sql
from sqlalchemy import inspect, text
from app.db.session import engine

new_tables = {"application_reviews", "application_preparations",
              "application_submissions", "company_research"}
extras = {"leads": "intelligence", "messages": "review_packet"}
with engine.connect() as c:
    c.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    assert c.execute(text("SELECT current_database(), current_user, current_setting('server_version'), current_setting('transaction_read_only')")).one() == ("opportunityos", "opportunityos", "17.11", "on")
    revision = list(c.execute(text("SELECT version_num FROM public.alembic_version")).scalars())
    assert revision in (["e703_resume"], ["e705_recruiter_intelligence"])
    schema = inspect(c)
    names = set(schema.get_table_names(schema="public"))
    assert len(names) == (27 if revision == ["e703_resume"] else 31)
    assert (names & new_tables) == (set() if revision == ["e703_resume"] else new_tables)
    preserved = {}
    for name in sorted(names - new_tables - {"alembic_version"}):
        pk = schema.get_pk_constraint(name, schema="public")["constrained_columns"]
        assert pk
        expr = sql.SQL("to_jsonb(t)") if name not in extras else sql.SQL("to_jsonb(t) - {}").format(sql.Literal(extras[name]))
        query = sql.SQL("SELECT {}::text FROM {} AS t ORDER BY {}").format(
            sql.SQL("({})").format(expr), sql.Identifier("public", name),
            sql.SQL(", ").join(map(sql.Identifier, pk)))
        with c.connection.driver_connection.cursor() as cur:
            cur.execute(query)
            digest = hashlib.sha256()
            count = 0
            for (row,) in cur:
                digest.update(row.encode() + b"\n")
                count += 1
        preserved[name] = {"count": count, "pk": pk, "sha256": digest.hexdigest()}
    print(json.dumps({"revision": revision, "preserved_tables": preserved}, sort_keys=True))
    c.rollback()
'@ | .\.venv\Scripts\python.exe -
if ($LASTEXITCODE) { throw 'Read-only preservation snapshot failed' }
Remove-Item Env:PGOPTIONS
```

### 4. Apply only the approved migration chain, then verify

Proceed only with explicit authorization for **both** revisions and after a successful populated rehearsal, backup verification and baseline snapshot. Use the existing API settings without any test database override in the shell. Immediately recheck live identity, revision, mount and backup checksum before executing this command. Quiesce application writers during the preservation comparison. Stop if the target has drifted, locks time out, or any data difference appears. Keep both backups and use only the read-only investigation path while diagnosing a failure. The commands below start at the repository root.

```powershell
Set-Location 'apps/api'
if (Test-Path Env:DATABASE_URL) { throw 'Use a fresh shell without a database override' }
$env:PGOPTIONS = '-c lock_timeout=5000 -c statement_timeout=60000'
try {
  .\.venv\Scripts\python.exe -m alembic upgrade e705_recruiter_intelligence
  if ($LASTEXITCODE) { throw 'Migration failed. Inspect the live revision before retrying.' }
} finally {
  Remove-Item Env:PGOPTIONS
}
```

Rerun the preservation snapshot. Count and digest maps must match before proceeding. Verify the expected new columns, indexes and foreign keys against the reviewed DDL. For the final smoke, start the API with an enforced read-only connection default and confirm automation is off. Check `GET /health/ready`, authenticated `GET /relationships`, and authenticated reads for a company, contact and opportunity already present. Keep test sessions, lifecycle mutations and sample records confined to the isolated system.

## Required owner action

Review this plan and explicitly approve the two pending migrations before live execution. If a near-term integration test is desired later, provider credentials and explicit external-action authorization are separate requirements. The manual and mocked acceptance plan needs neither. The readiness assessment ended with this report.
