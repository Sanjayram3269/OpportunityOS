# Phase 3 foundation audit

Date: 3 November 2026. Scope: local OpportunityOS repository and development environment.

The existing FastAPI/PostgreSQL backend, authenticated Next.js BFF, canonical Profile, Skill, Project, Experience, Opportunity, Application, Action and Notification records were retained. There was no private document vault or claim-level resume/version workflow. Phase 3 extends those systems; it does not introduce a second candidate profile, application sender, discovery engine or AI provider stack.

The working tree already contained substantial Phase 1/2 work. It was preserved. No commit, push, public deployment, application submission, recruiter message or scheduler configuration change was performed.

## Database and authentication

The application’s SQLAlchemy/psycopg engine successfully ran a read-only identity query: database `opportunityos`, role `opportunityos`, PostgreSQL 17.11. Credentials were neither printed nor rotated. Phase 3 did not modify `apps/api/.env` or `apps/web/.env.local`.

`API_AUTH_TOKEN` protects FastAPI and is attached by the BFF on the server. `BFF_LOGIN_TOKEN`, configured in `apps/web/.env.local`, is the credential expected by the frontend sign-in form. `SESSION_SECRET` signs the server-issued session cookie. They are separate purposes; no actual credential values are included in these reports.

The isolated test PostgreSQL cluster runs on loopback port 55439. Pytest refuses the development database, creates/migrates its dedicated `_test` database, and resets only that test schema. The final regression used this isolation. A separate `opportunityos_resume_browser_test` database was provisioned for browser acceptance; its frontend could not be started because automatic approval review rejected the startup command. No synthetic resume/profile was loaded into the live development application.

## Preservation evidence

A private custom-format `pg_dump` was taken before the migration. The manifest is `verification/PHASE_3_DATA_BASELINE.json`; the binary backup remains outside the repository. Its actual baseline contains **1,229 opportunities**.

`verification/PHASE_3_DATA_INTEGRITY.json` confirms every baseline ID remains. `verification/PHASE_3_ROW_INTEGRITY.json` compares PostgreSQL COPY values directly against the private backup without restoring a database: **20 original data tables checked, zero missing original rows, zero changed original column values**. The expected Alembic revision change is excluded. This also verifies preservation of profile, application, company and opportunity data rather than merely comparing totals. The baseline manifest, the integrity records and the private archive are local evidence; they are retained on this machine and are not committed.

## Available personal evidence

The authorized GitHub connection identified the public account `Sanjayram3269`. Only public repository material was inspected. In the live app, the public StreamLab repository was analyzed at commit `e53f027bfbf1b94c8ce789d534cba2760fee8dac`. Seven source-linked observations remain `REQUIRES_CONFIRMATION`; none was approved as a personal qualification, reconciled into the profile or exported.

No actual resume file was provided. Parsing/export acceptance therefore uses clearly labelled synthetic fixtures in the isolated test database and verification artifacts. No claim is made about accuracy on the user’s real resume.

## Local processing capabilities

PDF/DOCX parsing and PDF export are available. LibreOffice 26.2.6 was obtained from the official Document Foundation distribution, verified against its published SHA-256 and administratively extracted into the private user tool cache for DOCX pagination. There is no installed Tesseract or ClamAV scanner; these capabilities are reported as unavailable, with controlled fallbacks. Optional external AI is disabled by default and was not used with personal evidence.

See the architecture, security review, test results and known limitations for the exact acceptance boundary.
