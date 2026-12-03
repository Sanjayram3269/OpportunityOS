# LinkedIn access review — 3 November 2026

*Historical record reflecting 3 November 2026. The findings below are as of that date and are not a statement of current state.*

LinkedIn's [official API access guide](https://learn.microsoft.com/en-us/linkedin/shared/authentication/getting-access) describes OAuth and product-specific approval. Its self-service identity/social permissions do not grant a general job-search API. Talent integrations have separate partner programs; [partner applications](https://business.linkedin.com/hire/ats-partners/partner-application) and [Job Posting API terms](https://www.linkedin.com/legal/l/job-posting-api-terms) are relevant. Publishing jobs is distinct from reading the marketplace.

Status: **blocked pending approved Talent access and a permitted read/search product**. No job-discovery authorization, quota or retention entitlement has been established. Do not reuse an ordinary login/session cookie as an API credential. No authenticated browser automation or unauthorized scraping is implemented.

Manual capture and mapped CSV import accept owner-provided public listing links as references, without fetching LinkedIn. Records remain user supplied. Approved ATS/company links can instead be fetched through the allowlisted adapters. Reassess scopes, storage/retention and per-tenant quotas with LinkedIn if a partner agreement is supplied; do not invent a permission name or claim a functioning connector.
