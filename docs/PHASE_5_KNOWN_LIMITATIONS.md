# Phase 5 Known Limitations

- The development database timed out during Phase 5 acceptance, so Phase 5 was exercised on a separate loopback database. A read-only check on 3 December 2026 found the recovered instance at `e705_recruiter_intelligence` with 31 public tables and 6,027 data rows. Real-record acceptance on that instance, SMTP delivery and restricted integrations remain unverified.
- Automatic contact discovery requires approved hosts and relevant structured public person data. Coverage varies by publisher. Cited entry and CSV are available when a page exposes insufficient structure. LinkedIn search and private inbox ingestion require authorized provider access.
- DNS verifies MX presence, not mailbox deliverability. Real-provider SMTP acceptance and inbox synchronization require owner configuration and authorized verification.
- Campaigns group individual drafts and responses. The CRM does not perform bulk campaign sends. Contact watch tracks saved evidence and review staleness. Company job board watches use the existing discovery scheduler.
- The standard message packet carries no attachments. Approved résumé claims are available for selected quotations, and the application workspace handles approved résumé attachments.
- The composer uses templates and evidence selection. It does not provide open-ended AI research synthesis or reply suggestions.
- Business-day scheduling excludes weekends. Workspace-specific holiday calendars are not configured.

## Final acceptance audit · November 22, 2026

| Category | Finding and disposition |
| --- | --- |
| Code defects | A draft edit could discard the references to revoked résumé evidence while retaining the text. Editing now fails closed and requires a new draft with current evidence. LinkedIn suppression now recognizes country subdomains and equivalent percent-encoded slugs. The Action Center also now uses a single managed review task with a direct draft link. All three fixes have regression coverage. |
| Configuration | The API is configured for `172.18.16.103:5432/opportunityos`. That endpoint and both loopback addresses timed out before PostgreSQL returned an authentication result. Docker inspection also timed out. No SMTP host, authentication user, password, or sender was configured. |
| Owner action | Restore access to the original database instance or identify its current endpoint. Verify a current private backup and record the live revision, schema and record IDs before applying the migration. |
| Third-party authorization | LinkedIn private directory access and private inbox integration require approved provider access. SMTP acceptance requires an authorized configuration and a designated test recipient. |
| Optional enhancements | Broader structured source coverage, approved outreach attachments, generative suggestions, and holiday-aware scheduling remain optional. Existing manual handoff, cited importing and evidence-based templates are available. |

The newest local PostgreSQL archive found was the November 3 pre-Phase-3 dump. It has the PostgreSQL custom-archive header and matches the hash in the original manifest. The manifest records 589 companies, 1 lead, 1,229 opportunities, 1 application and 2 messages, with IDs captured for each table. Those are historical counts. Current counts, IDs and migration revision could not be queried. [Historical baseline](verification/PHASE_3_DATA_BASELINE.json) The baseline manifest, the private archive and the integrity records are local evidence and are not committed.
