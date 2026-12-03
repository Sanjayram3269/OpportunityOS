# Phase 5 Owner Setup

1. Connect the existing application to its development PostgreSQL database and verify the connection with the application’s SQLAlchemy configuration. Back up the development database and preserve existing records before applying Alembic to it. The Phase 5 migration was verified on a separate loopback PostgreSQL test database.
2. Set `API_AUTH_TOKEN` in `apps/api/.env`. Set the same bearer value in `apps/web/.env.local`, with a separate `BFF_LOGIN_TOKEN` for the web sign-in form and an independent `SESSION_SECRET`. Keep values in server-side configuration.
3. Open the company and recruiter intelligence workspace. Choose a company, save public research evidence, and confirm relevant contact details. Select an opportunity and, if desired, exact claims from an approved résumé. Review and approve one draft at a time.
4. Manual email and LinkedIn handoff need no delivery credentials. After making a separate decision in the external app, record the sent event in OpportunityOS.
5. To enable SMTP, provision a verified sender and authorized SMTP credentials. Set `EMAIL_HOST`, `EMAIL_PORT` (typically STARTTLS port 587), `EMAIL_USERNAME`, `EMAIL_PASSWORD`, `EMAIL_FROM_ADDRESS` and `EMAIL_USE_TLS=true` on the API server. Keep the rolling per-owner limit in `RELATIONSHIP_DAILY_SEND_LIMIT` between 1 and 50. Restart the API after settings changes.
6. Set up any restricted integration with approved scope and documented permissions before using it. LinkedIn and private mailboxes currently use owner-led workflows. No provider credentials were created or rotated during Phase 5.

[SendGrid SMTP setup](https://www.twilio.com/docs/sendgrid/for-developers/sending-email/integrating-with-the-smtp-api) · [Amazon SES SMTP setup](https://docs.aws.amazon.com/ses/latest/dg/send-using-smtp-programmatically.html)

[Resend SMTP setup](https://resend.com/docs/send-with-smtp)

## Development activation gate

As of November 22, 2026, the configured endpoint `172.18.16.103:5432/opportunityos` timed out. Localhost IPv4 and IPv6 probes also timed out. Reestablish the original instance and update the local endpoint only if the original instance is confirmed. Keep passwords and tokens in local server configuration.

Once PostgreSQL is reachable, confirm database identity, capture the current revision and exact ID sets for companies, leads, opportunities, applications and messages, and take and verify a current private backup. The November 3 archive matches its historical manifest. It predates the Phase 4 schema and cannot establish the current baseline. If the live revision is `e704_applications`, check the schema against that revision and apply only `e705_recruiter_intelligence`. If the revision is already `e705_recruiter_intelligence`, verify its table, columns and constraints directly. Investigate an earlier or unexpected revision before making any schema change.

SMTP configuration for this environment is absent. Keep the existing configuration private. External testing requires a provider-authorized setup and a designated test inbox. Manual handoff can be exercised without contacting anyone.

**Status · December 3, 2026.** The connection gate is met: the API reaches the development database, which is at `e705_recruiter_intelligence` with 31 public tables and 6,027 data rows. No migration is pending. SMTP and restricted integrations are unchanged, and real-record acceptance against the migrated schema has not been recorded. [Current results](PHASE_5_TEST_RESULTS.md)
