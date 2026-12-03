# Handshake access review — 3 November 2026

*Historical record reflecting 3 November 2026. The findings below are as of that date and are not a statement of current state.*

The official [EDU API guide](https://support.joinhandshake.com/hc/en-us/articles/31061076506391-Getting-Started-with-EDU-API) describes institution-scoped read access. Support provisions portal access and approves an API subscription/key. Requests use an `x-api-key` header. Jobs/postings and associated qualification entities exist; the documented pagination uses cursors with at most 100 records per page. A direct fetch of the guide redirected to a restricted support page during final review; its indexed official documentation was accessible. No restricted page was bypassed.

Student sign-in is separate from institution API authorization. The [student account overview](https://support.joinhandshake.com/hc/en-us/articles/4421014632983-An-Overview-of-Student-and-Alumni-Accounts-in-Handshake) explains school association. No official confirmation of MIT Bengaluru's Handshake partnership or API entitlement was found. Do not equate Manipal Institute of Technology Bengaluru with Massachusetts Institute of Technology or infer access from another university's partnership.

Status: **institution approval/key required; connector unverified and disabled**. Existing adapter/registry boundaries expose the dependency, not a fake successful integration. Manual capture and authorized CSV imports work without accessing Handshake. An official export facility or institutional feed is not assumed available. The owner/university career centre must confirm permitted data, institution scope, API subscription and quotas before further implementation/activation. No messages were sent to the university or platform.
