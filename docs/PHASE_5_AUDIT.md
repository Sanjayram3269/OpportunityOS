# Phase 5 audit

Companies, Leads, Opportunities, Applications, Campaigns, Messages, Interactions, FollowUps and Notifications already model the workflow. Lead is the contact record. The outreach service supports draft lifecycle and an SMTP provider. The BFF uses an authenticated server session, CSRF validation and explicit method/path rules. Phase 4 keeps submissions manual and does not require a separate CRM.

Missing pieces are source-backed research and contact verification, relationship stages, contact-to-opportunity evidence and approval bound to immutable message material. Legacy email delivery resolves the latest lead email at send time, which can differ from the address the owner reviewed.

Add a company research snapshot table and nullable intelligence metadata on existing leads and messages. Use existing Interactions for evidence, associations and relationship history. Implement exact approval, separate send confirmation, durable delivery claims and owner-reported LinkedIn/email handoffs. Add a unified Research and Relationships workspace linked to canonical records. Test with isolated fixtures and a mock provider. Restricted professional networks remain manual unless authorized separately.

## Activation audit

- The real application loads its PostgreSQL URL through `app.db.session`. Its read-only SQLAlchemy probe timed out during startup before the server returned a SQLSTATE. Docker Desktop’s Linux engine returned HTTP 500 to container inspection. This prevented identifying or querying the development data through that runtime.
- The isolated PostgreSQL server hosted separate automated test and browser databases, with the previous migration applied and verified before Phase 5 upgrade.
- The FastAPI bearer variable is `API_AUTH_TOKEN` in the API environment. The web sign-in page uses the separate `BFF_LOGIN_TOKEN` in the Next.js server environment. The browser receives a signed session cookie. No existing credential values were read into reports or disclosed.
