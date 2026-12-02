# Phase 4 security review

Application records and files are private to the authenticated owner. The BFF allowlists Phase 4 routes and methods, validates session and origin, and supplies upstream credentials on the server. Draft and multipart request sizes are bounded. PDF and DOCX import reuses signature checks, archive checks, configured scanning and timeout-limited parsing. Uploaded source files use private temporary storage and are removed after extraction.

An actionable destination must be HTTPS with a host, standard port and no embedded credentials. The server performs no outbound request to an application URL. User-provided listing and document text are treated as data. The local generator sends no applicant data to an AI provider. URLs still require human verification because HTTPS does not establish employer ownership.

A transaction lock serializes preparation creation and submission decisions. Review and approval use a digest of all application material and decision context. At handoff the API revalidates the selected résumé, claim state and original export bytes. The persisted approval records which packet and destination the owner approved. One application can have one handoff. Matching key replays return the recorded state. A different key cannot create a second attempt. The tracker records success only after an explicit receipt action. Receipts are labelled user-reported.

The production Next.js build initially stopped at a security notice. Next.js and eslint-config-next were upgraded from 16.4.3 to 16.4.6. The runtime dependency audit subsequently reported zero vulnerabilities. The install also reported seven moderate advisories across the full dependency tree, including dependencies excluded from the runtime audit.
