# Source catalog — 3 November 2026

*Historical record reflecting 3 November 2026. The findings below are as of that date and are not a statement of current state.*

Execution evidence is in `../verification/PHASE_2_SOURCE_VERIFICATION.json`; counts are live results, not qualified recommendations. Headquarters, role location and India applicant eligibility are evaluated independently.

| Source | Access / official reference | Implementation and limits |
|---|---|---|
| Greenhouse | [Job Board API](https://developers.greenhouse.io/job-board.html) | Public board GETs; saved board tokens, internship classification, URL import. Fresh live check succeeded. |
| Lever | [Public Postings API](https://github.com/lever/postings-api) | Company watchlist; bounded limit/skip pagination. ShopBack verified live. |
| Ashby | [Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api) | Published board GET, structured compensation, listed jobs only. Ramp verified live. |
| SmartRecruiters | [Public Posting API endpoints](https://developers.smartrecruiters.com/docs/endpoints) | Company query plus detail GETs; three-page cap, explicit pagination/partial coverage. Bosch verified live. |
| Workable | [Jobs API](https://workable.readme.io/reference/jobs) | Employer-authorized token required. Adapter code exists; no live verification or working integration claimed. |
| Remotive | [Public API](https://remotive.com/remote-jobs/api) | Existing adapter retained. At most four polls/day through persistent six-hour request budget. Broad remote feed, limited internship coverage. |
| Arbeitnow | [API](https://www.arbeitnow.com/api/job-board-api) | Existing adapter retained. General jobs are stored by type, not labelled internships. Fresh live retrieval succeeded. |
| Himalayas | [Public API](https://himalayas.app/api) | Existing adapter retained. Persistent daily budget; latest acceptance attempt deferred without HTTP. Earlier successful live evidence preserved. |
| We Work Remotely | [Documented RSS](https://weworkremotely.com/remote-job-rss-feed) | Exact approved RSS URL; XML entity/DOCTYPE rejection, bounded response and record count. Relevant contract/freelance records remain separate from internships. |
| Official pages | Explicit approved company hosts and specific listing paths | Structured JobPosting / reviewed page parsing; redirects and arbitrary URLs refused. Existing Phase 1 live evidence retained. Coverage is intentionally limited. |
| LinkedIn | See LinkedIn research | No approved marketplace read access. Manual reference capture/CSV only. |
| Handshake | See Handshake research | Institution authorization unresolved. Manual/authorized CSV only. |
| JobStep.io | See JobStep research | Written consent required. No automated access. Manual/CSV only. |

All public providers use persistent budgets, timeout/retry policy and one active local source lease. Provider throttling takes precedence over manual check actions. A configured adapter is not automatically healthy. Health aggregates explicitly cover the latest 100 runs; historical runs without a source key remain visible as legacy history.

Other candidates (Wellfound, YC Work at a Startup, Simplify, GitHub internship collections and university/research feeds) are not registered as fake connectors. No additional approved endpoint, reusable data permission and useful India-eligible internship coverage was verified here. They remain research candidates, not completed integrations. Joining dates, stipends and eligibility are unknown unless a listing supplies evidence.
