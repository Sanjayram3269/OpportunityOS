# Phase 3 security review

## Enforced controls

- Existing bearer authentication and signed-cookie BFF authentication remain required. Browser requests never receive the backend token. Resume paths/methods are explicitly allowlisted; traversal and arbitrary upstream hosts are rejected. Existing CSRF checks remain active.
- Upload bytes are bounded before multipart spooling, while reading the file and at the BFF. Supported extension, MIME and magic bytes must agree. DOCX archive entry counts, expanded sizes, path forms, encrypted entries, macros, embedded executable/ActiveX material, XML entity declarations and external non-hyperlink relationships are rejected.
- PDFs are not executed. The worker rejects encrypted files, JavaScript/actions, embedded attachments, XFA/RichMedia, external actions and excessive object nesting/counts. Pypdf decoding work/stream sizes are limited. Extraction runs in a subprocess with a timeout, page/text limits, and Unix resource limits where available. Windows does not provide the same hard address-space limit; this is documented rather than claimed.
- Private artifacts use random opaque IDs outside frontend/public directories. Names are sanitized for display; request input cannot choose a storage path. Original download is authenticated, no-store, attachment-only and sandboxed; generated downloads check owner/evidence/hash.
- Confirmations are explicit. Confidence does not upgrade a claim into verification. Imported GitHub/profile evidence remains pending. Factual edits invalidate prior value snapshots. Approved versions cannot be edited in place; restore creates a new draft. Locks serialize evidence/version state transitions. Revoked, changed, expired or deleted source evidence blocks dependent approval/export/download.
- Cross-document links preserve root source IDs/hashes and keep project grouping separate. Source deletion removes linked claims, dependent versions/exports and source-related attention items. Active-vault original/generated binaries are purged; canonical profile approvals and separately managed backups are disclosed as retained.
- External AI defaults off and requires both server enablement and destination-specific document consent. Contact/identity/education data and original binaries are excluded from the selected payload. Strict response schemas and ordered-token checks reject fabricated metrics, skills, proficiency, employment, team-scope changes and dropped negations. Invalid/unavailable providers fall back locally. No personal data was sent to an AI provider during verification.
- GitHub requests use a fixed HTTPS host with no redirect following or ambient OAuth token. Only selected public repository metadata and bounded source files are read; no repository code or external README links execute. Source content is treated as data, not instructions.
- Resume contents, provider response bodies and credentials are not placed in application logs. Private-route errors redact database details. Audit records store operational IDs/metadata rather than full prompts or binary contents. Reports and browser bundles were scanned without printing secrets.

## Findings and residual risks

No failing authentication, traversal, approval, source-invalidation or tested active-content bypass remained in the acceptance suite. This is an implementation review with adversarial tests, not a claim of exhaustive penetration testing or formal verification.

ClamAV and Tesseract are not installed. Scanner availability is displayed honestly; structural validation is not a malware-free certificate. If a scanner is configured, infection/failure/timeout rejects upload. Scanned PDFs remain `NEEDS_OCR` without a usable local OCR engine.

Private local storage relies on the operating system’s user-directory protections and opaque paths; it is not application-level encryption at rest. Windows file permission semantics differ from POSIX modes. Backups require their own secure retention and deletion process. Preview blob URLs live only in the authenticated browser context and are revoked by the component on replacement/unmount; artifacts already downloaded outside the vault cannot be recalled by revocation.

The app remains single-owner. Owner checks prevent reaching other profile documents through the existing first-owner model; multi-user tenancy would require separate identity-to-profile authorization before deployment. No public deployment was performed.

Retention expiry blocks use but does not automatically purge physical files. The owner can renew or explicitly delete; no background purge job or scheduler configuration was installed. DOCX layout processing uses a local headless LibreOffice process; deployment environments must provision and isolate that dependency appropriately. Arbitrary non-Latin text unsupported by the bundled PDF font fails explicitly.

The separate QA frontend startup was denied by automatic approval review. No CSRF protection was weakened, authorization bypass introduced or live fake-data workflow substituted to evade the denial.
