# Phase 4 API inventory

Every route below uses the existing FastAPI bearer authentication. Browser calls use the Next.js authenticated BFF with origin checks on writes.

| Method | Path under /application-workspace | Purpose |
| --- | --- | --- |
| GET | / | List, filter, sort and paginate canonical applications |
| POST | /prepare/{opportunity_id} | Create or open the canonical application and preparation |
| GET | /{application_id} | Load preparation, requirements, eligibility, candidate exports and snapshot digest |
| PUT | /{application_id} | Save preparation or update interview and archive metadata |
| POST | /{application_id}/form | Preview pasted or uploaded form fields |
| POST | /{application_id}/generate | Draft an answer, cover letter or freelance proposal from local evidence |
| POST | /{application_id}/review | Ask for approval of the confirmed current digest |
| POST | /{application_id}/approve | Store approval of the pending exact snapshot |
| POST | /{application_id}/handoff | Confirm the approved digest and create a durable manual handoff |
| POST | /{application_id}/receipt | Record a user-reported receipt against the handoff |
| POST | /{application_id}/reminders | Schedule a reminder and reuse lead-based Follow-ups when applicable |
| GET | /{application_id}/letter/{pdf or docx} | Download the current approved cover letter |

Existing timeline and application stage routes operate on the same application ID. Approved résumé bytes use the existing authenticated résumé export route.
