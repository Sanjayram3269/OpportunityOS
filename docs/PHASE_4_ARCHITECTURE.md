# Phase 4 architecture

The Application Workspace extends the existing tracker. Opportunity detail passes the canonical opportunity ID to the workspace. An explicit preparation request opens the existing application or creates one under a lock on the canonical opportunity. Applications without a preparation record remain usable.

- `application_preparations` stores the editable form, letter, proposal, selected résumé export, interview rounds and archival state.
- `application_reviews` stores the exact approved packet, SHA-256 digest, owner identity and approval time.
- `application_submissions` links one manual handoff and its idempotency key to an approved review. The user-reported receipt is associated with that handoff.

A packet includes canonical listing facts, provenance, extracted requirements, eligibility checks, prepared fields, and the approved résumé version and exact export hash. The owner can review the saved packet before requesting approval. The API recomputes its digest for review, approval and handoff. A material edit invalidates approval. The handoff binds the portal link to the approved snapshot. The application remains in its prior tracking stage until the owner records a portal receipt.

Form import accepts pasted fields, structured CSV and bounded PDF or DOCX. CSV headers are label, kind, required and options. Separate options with vertical bars. Candidate fields remain editable. Document import runs through the existing private parser and removes the temporary file after parsing. The owner can inspect the source portal, copy prepared values and download approved attachments.

The local generator ranks approved résumé evidence and preserves verbatim evidence lines. It can draft answers, five letter styles and freelance proposals using owner-supplied motivation, scope and pricing. Saved packets identify exact supporting evidence lines and profile values. The existing timeline, notifications, Action Center and lead-based Follow-ups provide tracking and reminders.

Migration e704_applications follows e703_resume. It creates new tables and does not rewrite application, opportunity, profile or résumé rows. The normal release uses Alembic with the configured development database once connectivity is verified.
