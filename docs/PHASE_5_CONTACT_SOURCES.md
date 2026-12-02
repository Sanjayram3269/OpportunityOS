# Phase 5 Contact Sources

| Source | Availability | Evidence |
| --- | --- | --- |
| Configured Amazon, Stripe and Alehar official pages | Bounded owner-initiated lookup | Exact HTTPS URL, structured listing or named person and employer |
| Official employer or institution sources | Owner-recorded | URL, publisher and excerpt, with separate owner verification |
| Cited CSV | Owner-provided | Up to 40 rows per import, with a source and exact business contact details |
| Owner-provided LinkedIn profile URL | Manual | Public professional profile URL, reviewable source evidence and user-controlled handoff |
| LinkedIn directory API and restricted professional networks | AUTHORIZATION_REQUIRED | Vendor approval and appropriate scopes required before integration |
| Search or contact verification providers | AUTHORIZATION_REQUIRED | Appropriate approved access and data-use terms required |
| Private inbox synchronization | AUTHORIZATION_REQUIRED | Owner-authorized connector and suitable scopes required |

For official discovery, a supported page must expose a relevant JSON-LD Person record with an explicit employer that matches the selected company. A supported page may return zero contacts. Business email must appear in the cited evidence. DNS MX status measures the domain only, and mailbox deliverability remains unchecked unless an actual delivery outcome supports a different status. The workflow never sends verification email.

[LinkedIn Profile API access](https://learn.microsoft.com/en-us/linkedin/shared/integrations/people/profile-api)
