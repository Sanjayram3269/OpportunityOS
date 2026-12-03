# OpportunityOS

OpportunityOS is a self-hosted workspace for managing an internship, research, and freelance search. It brings discovery, eligibility checks, application preparation, outreach, and follow-ups into a single workflow.

**Personal outcome:** I used OpportunityOS in my own search and landed **10+ opportunities** as of 13 November 2026. The outcome is self-reported.

**Stack:** Next.js · React · TypeScript · Python · FastAPI · PostgreSQL · SQLAlchemy · Alembic · Docker Compose

![OpportunityOS internship dashboard](docs/evidence/phase2/acceptance/dashboard-light-1440.jpg)

## How it works

1. **Set your preferences.** Choose joining windows, locations, work arrangements, departments, and a minimum stipend. The default dashboard prioritizes Chennai on-site internships for December 2026, remote roles open to India-based applicants, January and spring 2027 starts, and summer opportunities across India. The paid-only minimum defaults to ₹10,000 per month.
2. **Find and verify opportunities.** Search and save listings, check company watchlists, and import records from URLs or CSV. Review source evidence for pay, joining dates, and applicant eligibility. The app distinguishes worldwide, India-eligible, and country-restricted remote roles. Unclear requirements stay visible as unknown.
3. **Decide what to pursue.** Compare opportunities using explainable match scores, skill gaps, deadlines, and eligibility requirements. Use planning views and the Action Center to prioritize what to do next. Freelance and contract roles have their own workspace.
4. **Prepare an application.** Upload a résumé, review extracted claims alongside their evidence, and approve selected updates to your profile. Tailor a version to a saved opportunity, inspect every proposed edit, and attach the approved version to an application. Preview and export it as PDF or DOCX.
5. **Research companies and prepare outreach.** Save cited company research, review public professional contacts, and compare their relevance to a specific opportunity. Draft an email or LinkedIn note using selected claims from an approved résumé. Review the exact recipient, channel, content, and evidence before confirming delivery or starting a manual handoff.
6. **Track the outcome.** Record application stages and responses, organize messages in campaigns, and schedule follow-up reminders. Notifications and the Action Center surface pending work. Analytics and Excel export help review the pipeline.

## Discovery and source quality

| Source | How it is used |
| --- | --- |
| Remotive, Arbeitnow, Himalayas | Public feeds with persisted source health, rate budgets, and cooldowns |
| Greenhouse, Lever, Ashby, SmartRecruiters | Configured public company boards |
| Official career pages and We Work Remotely | Configured company pages and the approved public We Work Remotely RSS feed |
| URL, CSV, and manual entry | Preview, correct, and confirm imports before saving |
| Workable | Employer token required |
| LinkedIn, Handshake, JobStep | Automated access requires the provider's permission |

The ingestion pipeline maps listings into a shared opportunity model and links them to company records. Source snapshots preserve the evidence behind extracted facts, and uncertain duplicates go into a review queue. Operators can see per-source runs, request budgets, and watchlist schedules. [Discovery verification](docs/PHASE_2_FINAL_ACCEPTANCE.md)

## Resume Workspace

The Resume Workspace keeps the original PDF or DOCX private and links extracted claims to their source text. Review and correct claims, resolve conflicts with your saved profile, and explicitly approve the updates you want to apply. You can add manual evidence and review observations from selected public GitHub repositories before using them.

When you tailor a résumé, the workspace compares confirmed skills with an opportunity, highlights gaps, and lets you accept, reject, or edit each proposed change. Five templates — minimal, technical, research, AIML, and software — support PDF previews, one-page A4 PDF and DOCX exports, and an explicit option for two pages when content overflows. Approved versions retain their evidence links and can be compared, restored into a new draft, or attached to an application.

Core parsing and tailoring run locally. Optional external AI requires server configuration and consent for the specific document and destination. LibreOffice checks DOCX pagination. OCR and malware scanning use optional local tools. [Resume Workspace guide](docs/PHASE_3_ARCHITECTURE.md)

![Resume Workspace with source evidence and review status](docs/verification/phase3-browser/workspace-final.jpg)

## Company and recruiter intelligence

The relationship workspace keeps company evidence, professional contacts, verification history, opportunity links, and outreach in one place. Add cited observations or import professional contacts from an evidence-backed CSV. Supported official pages can contribute structured public contact records. Each recommendation explains why a contact is relevant and shows the uncertainty around their connection to the opening.

Review an editable message against its exact approved destination, text, and evidence. Send through a configured TLS SMTP provider or hand off a LinkedIn or email draft yourself and record the outcome. The workspace enforces do-not-contact rules and cooldowns, records delivery uncertainty, and cancels pending follow-ups when a reply is recorded. [Research, provider access, and operating limits](docs/PHASE_5_KNOWN_LIMITATIONS.md)

## Architecture and access

```text
Browser → Next.js web app and API proxy → FastAPI → PostgreSQL
                                              └── Private résumé storage
```

- **Web application** — Responsive Next.js and TypeScript interface with a server-side API proxy, signed HttpOnly sessions, explicit route and method allowlists, and origin checks on writes.
- **API and data** — FastAPI, Pydantic, SQLAlchemy, and Alembic support discovery, matching, documents, and the application lifecycle. PostgreSQL stores records and workflow history.
- **Automation** — Configurable jobs handle discovery, matching, planning, reminders, and notifications. Run history records outcomes. Application submission and outreach approval remain user actions.
- **Access model** — The app is single-owner. Each authenticated session has owner access. Keep credentials in server-side environment files and use HTTPS when hosting remotely. [Hosting guide](DEPLOY.md)

## Run locally

You need Python 3.12+, Node.js 20.9+, and Docker with Compose. Use the repository root as the starting directory for each step. The commands below are for PowerShell.

**1. Start PostgreSQL**

Create `infra/postgres/.env` with `POSTGRES_PASSWORD` set to your database password. Set `POSTGRES_PORT` if the default port, 5432, is occupied. The Compose defaults use `opportunityos` for the database and role. For an existing instance, use its connection settings and credentials.

```powershell
Set-Location infra/postgres
docker compose up -d
```

**2. Start the API**

Copy `apps/api/.env.example` to `apps/api/.env` for a fresh setup. Set `DATABASE_URL` to your PostgreSQL connection using the `postgresql+psycopg://` scheme, and set a private `API_AUTH_TOKEN`.

```powershell
Set-Location apps/api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**3. Start the web application**

Copy `apps/web/.env.example` to `apps/web/.env.local` for a fresh setup. Configure the server-side variables below.

| Variable | Value |
| --- | --- |
| `API_BASE_URL` | `http://127.0.0.1:8000` |
| `API_AUTH_TOKEN` | The same API bearer token configured in `apps/api/.env` |
| `BFF_LOGIN_TOKEN` | A separate private token for the web sign-in form |
| `SESSION_SECRET` | An independent signing secret of at least 32 characters |
| `BFF_ALLOWED_ORIGINS` | `http://localhost:3001` for this setup |

```powershell
Set-Location apps/web
npm ci
npm run dev -- --port 3001
```

Open [OpportunityOS sign-in](http://localhost:3001/login) and enter your `BFF_LOGIN_TOKEN`. API readiness is available at [the health endpoint](http://127.0.0.1:8000/health/ready). If you use a different web port or hostname, set `BFF_ALLOWED_ORIGINS` to the exact origin you open in the browser.

## Verification

The latest full local regression ran on **3 December 2026** against `main` at commit `f4b33e2`. **1,408 backend tests** passed on a disposable PostgreSQL 18 cluster, and **139 frontend tests** passed across 10 files. ESLint, `tsc --noEmit` and the Next.js production build also passed. Alembic reports one head, `e705_recruiter_intelligence`, with no pending schema changes. The live database sits at that revision with **31 public tables** and **6,027 data rows** plus the Alembic revision row, including **1,229 opportunity records**, and the run left it unchanged.

Browser checks covered **96** combinations of viewport, theme, and Resume Workspace section. Ten PDF and DOCX exports from synthetic test documents passed pagination and text validation across all five templates. Exports are generated one approved version at a time; there is no batch-export endpoint or batch UI. The QA loop over the templates runs sequentially and stops at the first failure, and reruns produce identical content in DOCX files whose ZIP timestamps differ. The isolated browser upload-to-export run remained blocked when automatic approval review rejected the QA frontend startup. The API and component tests covered that workflow, and personal extraction accuracy requires review with a real résumé.

These checks cover the local stack only. No deployment, SMTP delivery, automated outreach, private LinkedIn action, or application submission was exercised, and none of them is validated.

Run backend tests from `apps/api` with `DATABASE_URL` pointed at a **disposable PostgreSQL instance**. The test harness creates or resets its dedicated test schema. Use `.\.venv\Scripts\python.exe -m pytest -ra -q`. From `apps/web`, run `npm test`, `npm run lint`, `npx tsc --noEmit`, and `npm run build`.

[Current regression results](docs/PHASE_5_TEST_RESULTS.md) · [Phase 3 test results and evidence](docs/PHASE_3_TEST_RESULTS.md) · [Security review](docs/PHASE_3_SECURITY_REVIEW.md) · [Operating limits](docs/PHASE_3_KNOWN_LIMITATIONS.md) · [Implementation report](docs/PHASE_3_COMPLETION.md)

Built by [Sanjayram P.](https://github.com/Sanjayram3269).
