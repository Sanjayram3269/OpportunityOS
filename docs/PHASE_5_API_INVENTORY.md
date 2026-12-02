# Phase 5 API Inventory

The API uses the existing bearer authentication. Browser calls go through the authenticated Next.js proxy and its explicit allowlist. Writes require an allowed origin.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /relationships | Search and paginate company records |
| GET | /relationships/watch | List watched contacts |
| GET | /relationships/companies/{id} | Company, research, opportunities and contacts |
| POST | /relationships/companies/{id}/research | Save a cited observation |
| POST | /relationships/companies/{id}/refresh | Check a supported official job listing |
| POST | /relationships/companies/{id}/contacts | Add one cited contact |
| POST | /relationships/companies/{id}/discover | Parse a cited CSV |
| POST | /relationships/companies/{id}/discover-official | Discover contacts from approved company pages |
| GET | /relationships/contacts/{id} | Contact timeline, linked records, drafts and reminders |
| PUT | /relationships/contacts/{id}/details | Correct contact details with evidence |
| PUT | /relationships/contacts/{id}/relationship | Update stage, notes, tags, watch and outreach limits |
| POST | /relationships/contacts/{id}/verify | Record evidence review and verification decision |
| POST | /relationships/contacts/{id}/mx | Check DNS MX for the reviewed business address |
| POST | /relationships/contacts/{id}/associate | Link contact to a company opportunity |
| GET | /relationships/opportunities/{id}/contacts | Explain company-specific contact ranking |
| GET | /relationships/evidence | Select approved résumé evidence |
| POST | /relationships/contacts/{id}/drafts | Prepare one grounded editable draft |
| GET, PUT | /relationships/messages/{id} | Review exact content or revise a message |
| POST | /relationships/messages/{id}/adopt | Restart review for an unsent legacy draft |
| POST | /relationships/messages/{id}/decision/{step} | Submit, approve, mark ready or reject |
| POST | /relationships/messages/{id}/delivery | Record manual handoff or send via configured TLS SMTP |
| POST | /relationships/messages/{id}/manual-sent | Confirm an actual off-platform send |
| POST | /relationships/messages/{id}/reconcile | Resolve an unknown delivery from external evidence |
| POST | /relationships/contacts/{id}/responses | Log an outcome and stop follow-up where appropriate |
| POST | /relationships/contacts/{id}/followups | Schedule a configurable business-day reminder |
| GET | /relationships/campaigns/{id} | Fetch campaign outreach and response counts |

The approval and delivery endpoints require the exact review digest and a separate confirmation for each state change.
