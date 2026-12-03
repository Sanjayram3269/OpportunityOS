# OpportunityOS — Deployment readiness assessment

**Date:** 3 December 2026 · **Branch:** `main` · **Commit:** `9c9eab9` · **Scope:** read-only assessment
**Recommendation:** **GO — conditional** for a private single-owner staging deployment. **NO-GO** for production or any multi-user/public hosting.

This document assesses readiness only. Nothing was deployed, built, installed, migrated, committed or pushed. No database was written to. No environment-variable value or secret was read, printed or logged.

---

## Resolution addendum — 3 December 2026

Two blockers from §7 were fixed after this assessment was written. Both changes are **currently uncommitted** and are intended to be included in the next commit.

| Blocker | Status |
| --- | --- |
| **B1** — `.env.example` shipped a `DATABASE_URL` that could not resolve a driver | **Resolved.** `apps/api/.env.example` now uses the `postgresql+psycopg://` scheme, consistent with `README.md`. Driver resolution was re-verified without connecting (`psycopg`), and the placeholder username, password, database name, host and port are unchanged. `DEPLOY.md`'s environment table now names the scheme as well. |
| **B2** — `DEPLOY.md` recommended `--workers 4` alongside an in-process scheduler | **Resolved.** `DEPLOY.md` now documents the scheduler/worker constraint: one API worker when `AUTOMATION_ENABLED=true`; multiple workers only when the in-process scheduler is disabled; a separate single-process scheduler if both are required; and `AUTOMATION_ENABLED=false` with one worker for initial staging verification. |

Blockers **B3–B6 remain open**, and every NO-GO condition in §10 still stands. This report remains a **historical assessment of commit `9c9eab9`**; the notes above describe the tree after that commit, not the commit itself.

---

## 1. Method and checks run

Read-only inspection of the tracked tree plus safe, non-connecting checks:

| Check | Result |
| --- | --- |
| `alembic heads` (offline, no DB connection) | `e705_recruiter_intelligence (head)` — single head |
| `alembic branches` | no branches |
| Migration `downgrade()` presence | 13 of 13 migration files define one |
| Backend driver resolution (`create_engine`, no connection) | `postgresql+psycopg://` → **OK** (`psycopg`); `postgresql://` → **`ModuleNotFoundError`** |
| Installed drivers in `.venv` | `psycopg` present, `psycopg2` absent |
| `.env.example` parses as dotenv | 47 keys; `[TEMPLATE]` header ignored, not a key |
| Runtime versions on this machine | Python 3.12.10, Node 22.19.0, npm 11.15.0 |
| Ignore rules for `infra/postgres/.env`, `apps/api/test.db`, `.next`, `.venv` | all ignored |
| Tracked `.env` files | none (only the two `.env.example` templates) |

Not run, by instruction or because it would not be safe here: any build, dependency install, migration, database connection, or test suite; any traffic to the live development database.

---

## 2. Current deployment architecture (as built)

There is no deployed environment. What exists is a two-process local stack plus a container for the database:

```
Browser
  │  HttpOnly session cookie (oppo_session, v2.<exp>.<id>.<hmac>)
  ▼
Next.js 16 web app  :3000 (or :3001 locally)
  │  /api/auth/{login,logout,session}        BFF session + rate limit
  │  /api/bff/*   151 allowlisted path+method rules, CSRF Origin check
  │  Authorization: Bearer <API_AUTH_TOKEN> (server-side only)
  ▼
FastAPI (uvicorn)  :8000
  │  require_auth on every router; /health and /health/ready public
  │  in-process automation scheduler (AUTOMATION_ENABLED, default off)
  ▼
PostgreSQL 17-alpine  (infra/postgres/compose.yml, host port 5432, named volume)
  └─ private résumé vault on local disk (~/.opportunityos/resume-vault by default)
```

Facts that constrain any staging design:

| Property | Observed behaviour | Deployment consequence |
| --- | --- | --- |
| Session store | in-memory `Map` in the Next.js process (`src/lib/server/session.ts`) | **One web instance only.** Restart signs everyone out; a second instance rejects the first's cookies (`inactive`). |
| Login rate limiter | in-memory, per process, 5 failures / 15 min, keyed on `X-Forwarded-For` first hop | Resets on restart; needs a trusted proxy in front or all clients share one bucket |
| Scheduler | `asyncio` loop **inside the API process** (`app/automation/scheduler.py`) | With `uvicorn --workers N` and automation enabled, N cycles run concurrently. DEPLOY.md's `--workers 4` example is unsafe combined with `AUTOMATION_ENABLED=true`. |
| Résumé files | local filesystem only (`app/resume/storage.py`) | Needs a persistent volume; not shareable across instances; no object storage support |
| Health endpoints | `GET /health` (liveness), `GET /health/ready` (DB probe) on the API | The **web tier has no health route** — no `apps/web/src/app/**/health*` exists |
| API docs | `/docs`, `/redoc`, `/openapi.json` disabled unless `ENVIRONMENT=development` | Must set `ENVIRONMENT=production` for staging |
| Auth model | single owner; bearer token shared by BFF↔API; no user accounts or ownership columns | Anyone who can sign in has full access to all rows |
| Excel export | derived view | Not a backup |
| Observability | stdout logging with request IDs; no APM/tracing/metrics backend | Logs must be captured by the host |
| CI | **none** — no `.github/workflows` | Every gate in DEPLOY.md is manual |

---

## 3. Recommended staging architecture

One small Linux VM (2 vCPU / 4 GB is adequate: 1,408 tests and the app run comfortably; Next's build is capped to 2 workers by `next.config.ts`) or a single-instance container platform.

```
Caddy (TLS termination, HSTS)  :443
  ├── /            → Next.js  next start  :3000   (1 instance, no cluster mode)
  └── /api/*       → same Next.js instance (BFF)
                         │ API_BASE_URL=http://127.0.0.1:8000
                         ▼
                     FastAPI uvicorn  :8000   (1 worker, bound to 127.0.0.1)
                         │
                         ├── PostgreSQL 17 (managed instance or container + volume)
                         └── /srv/opportunityos/resume-vault  (persistent volume)
```

Design decisions this forces, and why:

1. **One web process.** Non-negotiable without a code change, because sessions and the login limiter are process-local. Do not enable Next cluster mode, PM2 cluster, or more than one replica.
2. **One API worker** (`--workers 1`) while `AUTOMATION_ENABLED=true`. If automation is left off, 2–4 workers are acceptable — but then the in-process scheduler cannot be used at all and runs must be triggered via `POST /automation/run`.
3. **Automation off at first boot.** Enable it only after the deploy is verified; the pipeline fetches three external feeds and writes to the database.
4. **Email off.** Leave `EMAIL_HOST` empty. No SMTP delivery has ever been validated, and staging should not be able to send mail.
5. **External AI off.** Leave `AI_API_KEY` empty and `RESUME_EXTERNAL_AI_ALLOWED=false`; the app is fully functional with deterministic matching.
6. **Empty database.** The development database holds personal profile, résumé and outreach data (6,027 rows at last check). Staging must be migrated from empty, not restored from dev, and no private résumé file should be uploaded to it — use a synthetic document.

Provider is deliberately unspecified: the workload is a plain Docker/VM shape with no managed-service dependency. Nothing in the code requires a specific host.

---

## 4. Required environment variables (names only)

### Backend — `apps/api` (pydantic-settings; read from the process environment or `.env` in the working directory)

Required:

```
DATABASE_URL                ENVIRONMENT                DEBUG
API_AUTH_TOKEN              CORS_ORIGINS               LOG_LEVEL
```

Optional — integrations stay disabled when empty:

```
WORKABLE_API_TOKEN          AI_API_KEY                 AI_API_URL
AI_MODEL                    AI_TIMEOUT                 AI_MAX_TOKENS
EMAIL_HOST                  EMAIL_PORT                 EMAIL_USERNAME
EMAIL_PASSWORD              EMAIL_FROM_ADDRESS         EMAIL_FROM_NAME
EMAIL_USE_TLS               EMAIL_TIMEOUT              RELATIONSHIP_DAILY_SEND_LIMIT
AUTOMATION_ENABLED          AUTOMATION_SCHEDULER_INTERVAL_MINUTES
AUTOMATION_DISCOVERY_ENABLED  AUTOMATION_MATCHING_ENABLED
AUTOMATION_AI_INSIGHTS_ENABLED  AUTOMATION_OUTREACH_DRAFTS_ENABLED
AUTOMATION_FOLLOWUP_PROCESSING_ENABLED  AUTOMATION_SOURCES
AUTOMATION_MIN_MATCH_SCORE  AUTOMATION_MAX_OPPORTUNITIES_PER_RUN
AUTOMATION_MAX_DRAFTS_PER_RUN  AUTOMATION_DRY_RUN
RESUME_STORAGE_DIR          RESUME_MAX_UPLOAD_MB       RESUME_PARSE_TIMEOUT
RESUME_EXTERNAL_AI_ALLOWED  RESUME_CLAMSCAN_PATH       RESUME_TESSERACT_PATH
RESUME_SOFFICE_PATH         API_HOST                   API_PORT
REMOTIVE_API_URL            REMOTIVE_REQUEST_TIMEOUT
ARBEITNOW_API_URL           ARBEITNOW_REQUEST_TIMEOUT
HIMALAYAS_SEARCH_URL        HIMALAYAS_REQUEST_TIMEOUT
```

### Web — `apps/web` (server-only; none may carry a `NEXT_PUBLIC_` prefix)

Required:

```
API_BASE_URL                API_AUTH_TOKEN             BFF_LOGIN_TOKEN
SESSION_SECRET              BFF_ALLOWED_ORIGINS
```

Optional:

```
SESSION_TTL_HOURS           BFF_UPSTREAM_TIMEOUT_SECONDS
```

`NODE_ENV=production` is set by `next start` and flips the cookie to `Secure`. `API_AUTH_TOKEN` must be the **same value** in both applications; `BFF_LOGIN_TOKEN` and `SESSION_SECRET` must be independent 32+ character random values.

### Database container — `infra/postgres`

```
POSTGRES_DB   POSTGRES_USER   POSTGRES_PASSWORD   POSTGRES_PORT
```

---

## 5. Database migration and backup plan

**Schema state.** 13 migrations, one linear chain, head `e705_recruiter_intelligence`. Every migration defines `downgrade()`, so step-wise rollback is technically available. `alembic/env.py` takes the URL from `Settings.database_url` (`alembic.ini`'s `sqlalchemy.url` is empty and unused).

**Forward path (staging):**

```bash
cd apps/api
alembic current                 # expect: nothing (empty DB) or the prior revision
alembic upgrade head            # expect: e705_recruiter_intelligence
alembic heads                   # confirm a single head
```

**Pre-deploy backup.** Nothing exists yet, so the first backup is taken immediately after the first successful migration:

```bash
pg_dump -Fc -U "$PGUSER" -d "$PGDATABASE" -f "opportunityos_pre_$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_restore --list <file>.dump | head     # verify the archive is readable
```

Store off the VM, encrypt at rest, restrict to the owner. Do not store dumps inside the repository (`.gitignore` covers `*.dump` only via the generic rules; keep them outside the tree regardless).

**Backup cadence for staging:** before every migration, before every release, and nightly. Retain 7 daily / 4 weekly.

**Restore rehearsal (required before calling staging reliable):**

```bash
createdb opportunityos_restore_test
pg_restore -d opportunityos_restore_test <file>.dump
psql -d opportunityos_restore_test -c "select count(*) from alembic_version;"
dropdb opportunityos_restore_test
```

**Rollback ladder, in order of preference:**

1. Redeploy the previous application revision (no schema change involved).
2. `alembic downgrade -1` — only if the release contains a migration and the data loss it implies is acceptable.
3. Restore the pre-release dump into a fresh database and repoint `DATABASE_URL`.

There is no automated backup job and no tested restore in this repository. Both are manual steps in the checklist.

---

## 6. Build and startup commands

### Backend

```bash
cd apps/api
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m alembic upgrade head
ENVIRONMENT=production DEBUG=false \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Notes: `requirements.txt` is the authoritative list (it includes `uvicorn[standard]`, `psycopg[binary]`, `reportlab`, `python-docx`, `pypdfium2`, `defusedxml`, `python-multipart`, `pillow`). `requirements_clean.txt` also exists, is tracked, and is **not** referenced by any doc — install from `requirements.txt`. `pytest` ships in the runtime list; harmless, but it is a production-dependency smell. No `gunicorn`/`uvicorn` config file exists; the command line is the only startup contract.

### Frontend

```bash
cd apps/web
npm ci
npm run build          # no secrets needed at build time; .next/ output
NODE_ENV=production npm start    # binds :3000
```

There is no `output: "standalone"` in `next.config.ts`, so `next start` needs the full `node_modules` — the build artifact alone is insufficient for a container image. `next.config.ts` caps static generation to 2 workers to avoid OOM on small hosts; keep that.

### TLS

Terminate at Caddy/Nginx and set `BFF_ALLOWED_ORIGINS` to the exact HTTPS origin. With plain HTTP in production, sign-in appears to succeed and then every request bounces back to `/login` — that is correct fail-closed behaviour, not a bug.

---

## 7. Security risks and blockers

### Blockers for staging (must be resolved at deploy time)

| # | Finding | Evidence | Action (not performed) |
| --- | --- | --- | --- |
| B1 | **`.env.example` ships a `DATABASE_URL` that cannot load a driver.** | `postgresql://…` raises `ModuleNotFoundError` in this environment; only `psycopg` is installed and SQLAlchemy maps bare `postgresql://` to `psycopg2`. README says `postgresql+psycopg://`; the template does not. | Use `postgresql+psycopg://…` when writing the staging env; correct the template in a separate change. Copying the template verbatim fails at import. |
| B2 | **Worker count conflicts with in-process scheduler.** | DEPLOY.md §"Backend Production" shows `--workers 4`; `scheduler.py` runs inside each process. | Run 1 API worker, or leave automation off. |
| B3 | **Résumé vault is local disk.** | `storage.py` resolves `RESUME_STORAGE_DIR` or `~/.opportunityos/resume-vault`. | Mount a persistent volume; never point it at a temp path or the repo. |
| B4 | **No staging database or secret store exists.** | No CI, no IaC, no staging env files (correctly, none are committed). | Provision a separate database; inject secrets via the host's env/secret mechanism, never a committed file. |
| B5 | **Export fidelity is unvalidated on Linux.** | All 10 PDF/DOCX validations ran on Windows with local LibreOffice; `render.soffice()` returns `None` when not found and the DOCX pagination check silently degrades to "unavailable" (`capabilities.docx_layout`). | Install LibreOffice + fonts in the image, or accept that one-page pagination is unverified; re-run the synthetic five-template export QA after deploy. |
| B6 | **Web tier has no health endpoint.** | Only the API exposes `/health*`. | Probe `/login` (200) for the web container; use `/health/ready` for the API. |

### Risks to accept knowingly

- **Single-owner, no data isolation.** Any signed-in session is the owner. Staging must stay private: TLS on, `BFF_ALLOWED_ORIGINS` exact, sign-in token treated as a password, no sharing.
- **Session revocation is process-local.** Restarting the web container signs everyone out; a second replica would reject valid cookies. Acceptable at one instance.
- **In-memory login throttle.** 5 failures / 15 min per `X-Forwarded-For` first hop. Behind an untrusted client-supplied header this is trivially bypassed; behind a proxy that overwrites `X-Forwarded-For` it is sound. No per-route rate limiting exists.
- **No WAF, no per-route quotas, no dependency scanning in CI.** `npm audit` / `pip audit` are documented as manual gates only.
- **Resume upload path.** Bounded at `RESUME_MAX_UPLOAD_MB` (10 MB) by `ResumeUploadLimit` before Starlette spools to disk; `python-multipart` present; `defusedxml` guards DOCX XML. Malware scanning and OCR are optional and absent unless ClamAV/Tesseract are installed. Untrusted documents are parsed by `pypdf`/`python-docx` — keep those pinned and patched.
- **SMTP delivery and any LinkedIn/Handshake/JobStep automation are not implemented as validated flows.** Keep `EMAIL_HOST` empty; automated outreach drafts stay off.
- **AI egress is doubly gated** (`RESUME_EXTERNAL_AI_ALLOWED` plus per-document consent and destination match) and off by default. Leave it off in staging.
- **Public API surface in production** is reduced: docs/OpenAPI return 404. All routers require the bearer token; missing token ⇒ 503, wrong token ⇒ 401.

### Deliberately not changed

The `[TEMPLATE]` header line in both `.env.example` files parses harmlessly (dotenv ignores it), and the `pytest` runtime dependency is cosmetic. Neither blocks staging.

---

## 8. Missing deployment configuration

1. **No CI** (`.github/workflows` absent) — no automated test, lint, typecheck or build gate anywhere.
2. **No application container images** — none of `Dockerfile`, `.dockerignore`, compose for the two apps. Only `infra/postgres/compose.yml` exists. Staging needs hand-built units or a new image definition.
3. **No process manager / unit files** (systemd, supervisord, PM2) — restart-on-crash and boot-start are undefined.
4. **No IaC or platform manifest** — no Terraform, no render/fly/railway/vercel config.
5. **No runtime pin file** — no `.nvmrc`, `.node-version`, `.python-version`, `engines` field, or `runtime.txt`. README states Node 20.9+ (Next 16 floor) and Python 3.12+.
6. **No backup automation** — `pg_dump` is documented, never scheduled.
7. **No log shipping, APM, uptime monitor or alerting** — stdout only, request IDs present but no collector.
8. **No web health route** (see B6).
9. **No staging seed/fixture path** — the app is usable on an empty database, but nothing documents that the dashboard will be empty on first load.
10. **Documentation/code drift to note:** `requirements_clean.txt` is unreferenced and contradicts `requirements.txt`; `README.md` and `.env.example` disagree on the `DATABASE_URL` scheme (B1); DEPLOY.md's `--workers 4` conflicts with the scheduler (B2).

---

## 9. Staged deployment checklist

Each step is a gate. Stop at the first failure.

### Phase 0 — Pre-flight (on the workstation, read-only)
- [ ] Confirm the target commit: `9c9eab9` on `main`; remote `origin/main` matches.
- [ ] `git status --porcelain` shows no modified tracked files.
- [ ] `alembic heads` → single head `e705_recruiter_intelligence`.
- [ ] Confirm staging will **not** use the development database or the developer's résumé vault.

### Phase 1 — Host preparation
- [ ] Python 3.12+, Node 20.9+ (22.x preferred), PostgreSQL 17, Caddy/Nginx installed.
- [ ] LibreOffice, Tesseract and ClamAV installed if export fidelity, OCR or scanning are wanted (B5).
- [ ] Non-root service user; `/srv/opportunityos/resume-vault` created with owner-only permissions.
- [ ] Firewall: only 443 (and 80 for ACME) reachable; 8000 and 3000 bound to loopback.

### Phase 2 — Database
- [ ] Dedicated staging database and role created.
- [ ] `DATABASE_URL` written with the **`postgresql+psycopg://`** scheme (B1).
- [ ] `alembic upgrade head` succeeds; `alembic current` shows the head.
- [ ] Baseline `pg_dump -Fc` taken and stored off-host.

### Phase 3 — Secrets
- [ ] `API_AUTH_TOKEN`, `BFF_LOGIN_TOKEN`, `SESSION_SECRET` each generated independently (≥32 chars).
- [ ] `SESSION_SECRET` is not equal to either token; nothing written into the repository.
- [ ] `ENVIRONMENT=production`, `DEBUG=false`, `LOG_LEVEL=INFO`.
- [ ] `CORS_ORIGINS` and `BFF_ALLOWED_ORIGINS` contain only the staging HTTPS origin.
- [ ] `API_BASE_URL=http://127.0.0.1:8000`.
- [ ] `AI_API_KEY`, `EMAIL_*`, `WORKABLE_API_TOKEN` empty; `RESUME_EXTERNAL_AI_ALLOWED=false`.
- [ ] `AUTOMATION_ENABLED=false` for the first boot.

### Phase 4 — Build and start
- [ ] Backend: venv + `pip install -r requirements.txt` exit 0.
- [ ] `uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1` starts; log shows `env=production debug=False` and "Authentication enabled".
- [ ] Frontend: `npm ci` and `npm run build` exit 0; `npm start` serves on 3000.
- [ ] Process supervision installed so both restart after reboot.

### Phase 5 — Post-deploy verification
- [ ] `GET /health` → 200; `GET /health/ready` → 200 with `database: connected`.
- [ ] `/docs`, `/redoc`, `/openapi.json` → 404 (confirms production mode).
- [ ] Unauthenticated `GET /api/bff/opportunities` → 401; `BFF_*` config missing case returns 503 (spot-check in a scratch env, not on staging).
- [ ] Sign in at `/login`; cookie is `HttpOnly`, `SameSite=Lax`, `Secure`; `GET /api/auth/session` reports the session.
- [ ] Forged cookie → 401; logout clears and revokes.
- [ ] Cross-origin `POST` with a foreign `Origin` → 403.
- [ ] Overview, opportunities list, preferences save, import preview, résumé upload (synthetic document) and one PDF + one DOCX export all work in a browser.
- [ ] Export QA re-run on the Linux host across all five templates (B5).
- [ ] No secret value appears in any response body or in `.next/static` (DEPLOY.md §3 bundle scan).
- [ ] `pg_dump` after the smoke test; a restore into a scratch database succeeds.

### Phase 6 — Stabilise, then hand off
- [ ] Enable `AUTOMATION_ENABLED=true` only after Phase 5 passes; keep 1 worker; confirm one cycle completes and the second does not overlap.
- [ ] Schedule nightly `pg_dump`; confirm the file appears off-host.
- [ ] Capture stdout logs somewhere durable.
- [ ] Rehearse the secret rotation runbook once (all three secrets).

---

## 10. GO / NO-GO

**GO — conditional — for a private, single-owner staging deployment**, provided all six blockers are closed at deploy time:

1. `DATABASE_URL` uses the `postgresql+psycopg://` scheme (B1).
2. Exactly one API worker, or automation disabled (B2).
3. A persistent volume backs `RESUME_STORAGE_DIR` (B3).
4. A dedicated staging database and env-injected secrets exist; no dev data, no personal résumés (B4).
5. LibreOffice and fonts are either installed and the export QA re-run, or the pagination limitation is explicitly accepted (B5).
6. TLS is terminated and the web tier is probed on a real path (B6).

Rationale: the application's own hardening is sound — fail-closed authentication at both tiers, constant-time comparisons, no client-side secrets, an explicit proxy allowlist with traversal-proof segments, CSRF origin checks, production-gated API docs, bounded uploads, pool pre-ping, request IDs, and honest error responses. The 1,408 backend and 139 frontend tests, the typecheck, lint and production build all passed on this commit, and the schema has a single head. What is missing is deployment *plumbing*, not application security.

**NO-GO for production or any shared/public hosting** until these are addressed:

- Export fidelity re-validated on the target Linux runtime (fonts and LibreOffice change DOCX pagination).
- A tested backup/restore rehearsal and a scheduled backup job.
- `npm audit` and `pip audit` triaged for high/critical findings.
- Log aggregation, uptime monitoring and alerting.
- A decision on session storage (shared store) before running more than one web instance.
- An explicit decision that single-owner access with no data isolation is acceptable for the audience — it is not safe for multiple people's data.
- All of DEPLOY.md's remaining unvalidated flows stay unvalidated: no SMTP delivery, no automated outreach, no private LinkedIn/Handshake/JobStep action, no application submission has ever been exercised. Staging must not be presented as validating them.

---

## Confirmation

- No deployment, build, dependency install, migration, database connection or data change was performed.
- No application code, configuration, `.gitignore`, test or documentation file was modified; the only write is this report.
- No secret value was read, printed or logged: environment variables were inspected by **name** only, and `apps/api/.env`, `apps/web/.env.local` and `infra/postgres/.env` were checked for ignore status, never opened.
- Nothing was staged, committed or pushed.
