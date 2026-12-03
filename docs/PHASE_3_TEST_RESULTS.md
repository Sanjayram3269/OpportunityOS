# Phase 3 test and verification results

Final verification: 3 November 2026. Evidence files are under `docs/verification`.

| Check | Result | Evidence |
|---|---|---|
| Full backend regression on isolated PostgreSQL | **1,380 passed, 0 failed, 0 skipped**, 455.13 s | `PHASE_3_BACKEND_REGRESSION_FINAL.log` |
| Final resume-specific regression | **59 passed**, 124.64 s, including final consistency and exact contact/URL guards | `PHASE_3_TARGETED_FINAL.log` |
| Frontend tests | **131 passed**, 8 files | `PHASE_3_FRONTEND_TESTS.log` |
| TypeScript | Passed, no diagnostics | `PHASE_3_TYPESCRIPT.log` |
| ESLint | Passed, no errors/warnings | `PHASE_3_ESLINT.log` |
| Next production build | Passed, `/resumes` included | `PHASE_3_PRODUCTION_BUILD.log` |
| Python dependency compatibility | No broken requirements | `PHASE_3_PYTHON_DEPENDENCIES.log` |
| Client secret scan | 32 client JS files; 3 configured secret fields; zero matches | `PHASE_3_CLIENT_SECRET_SCAN.json` |
| Original ID preservation | All baseline IDs retained; backup present | `PHASE_3_DATA_INTEGRITY.json` |
| Original row-value preservation | 20 data tables, zero missing rows/changed values | `PHASE_3_ROW_INTEGRITY.json` |
| Responsive browser matrix | 96 checks, no measured horizontal overflow or main-content API alerts | `PHASE_3_BROWSER_MATRIX.json` |
| Five templates × PDF/DOCX | Ten verified single-page A4 outputs; extraction passed | `PHASE_3_EXPORT_VALIDATION.json` |

Backend warnings are the pre-existing Starlette/httpx TestClient deprecation and the synthetic malicious-PDF fixture’s deprecated pypdf `add_js` helper. Frontend tooling reports Vite’s advisory about a future configuration loader; Next reports an unrelated package-lock outside this repository. These did not fail checks.

The full 1,380-test run preceded the final confirmed-value consistency guard. After that small resume-only change, all 59 resume-specific tests passed, including the new conflicting-value/subset-selection case. The unaffected earlier subsystem tests were not unnecessarily repeated. All frontend tests, TypeScript, lint and the production build were rerun for the final UI.

## What the automated workflow exercises

The 59 resume-specific backend checks cover PDF/DOCX parsing and evidence provenance, original-byte preservation, duplicate upload idempotency, confidence/status, extension/MIME/signature mismatch, archive traversal/active content, body/file limits, scanner failure, parser timeout, scanned/encrypted/JavaScript PDFs, owner/auth boundaries, expiry/deletion, profile conflicts and explicit reconciliation, skill normalization/proficiency, all question states/idempotent attention, truthfulness, actual matching without canonical score mutation, pending-change review, immutable approval, preview/export, application attachment without submission, restore/compare, evidence revocation, source linking and dependent-artifact purge, GitHub consent/public observations and AI opt-in/fabrication rejection.

The integration workflow runs upload → parse/extract → evidence confirmation → conflict review/profile update → questions → opportunity matching → tailoring → change review → approval → PDF/DOCX export → restore/revoke/delete in the guarded test database/vault. The five template tests use LibreOffice to check actual DOCX pagination.

Frontend tests exercise empty states, all section navigation, FormData upload, the newly uploaded document surviving asynchronous refresh, source quotes/confidence and confirmation, selected profile approval, question answering/deferral, skill context, selected-repository consent, template/draft creation, change review and blocked premature approval/export, private preview, restoration, and BFF path boundaries. Existing Phase 1/2 tests continue to pass.

## Parsing evaluation

The labelled synthetic acceptance source produces **23 claim candidates** in each format. All **8/8 expected checks** pass for both PDF and DOCX: name, email, city, graduation year and Python/FastAPI/PostgreSQL/JavaScript normalization. PDF source pagination is one verified page; DOCX source page count is explicitly unverified until a layout engine renders it.

This is a small fixture acceptance evaluation, not a representative accuracy benchmark. Multi-column, ambiguous institution/date grouping, scanned documents and user-specific resume accuracy remain manual-review cases. No numerical accuracy claim is made about the user’s resume because no actual resume was provided.

## Export and visual review

All ten output files were written to `verification/phase3-exports` with `SYNTHETIC-QA-` names; that directory is generated locally by `apps/api/scripts/phase3_export_qa.py` and is not committed. Every output passed page-count and text-preservation checks with an 11 pt body. Overflow rejection and explicit two-page allowance are enforced. All DOCX files were separately rendered using the document skill’s bundled `render_docx.py`; page PNGs and intermediate PDFs are retained in the template-specific render folders.

Visual inspection covered the full layout contact sheet and enlarged PDF/DOCX pages. It found and corrected name/contact ordering and repeated derived education fields. Final pages show readable single-column text, preserved prototype/team/negative-production qualifiers, section hierarchy, links and no observed clipping or overlap. Synthetic fixtures are QA artifacts, not deliverable personal resumes.

## Browser acceptance boundary

The actual authenticated development app was reviewed at 360, 390, 768 and 1440 px, in light and dark themes, across all 12 sections: 96 visible-state/layout checks. A real public StreamLab source loaded with 7 pending claims and no approved version. Public repository discovery/inspection worked through the real BFF. The opportunity selector searches actual saved records. Screenshots are in `verification/phase3-browser`.

These checks validate the real pending-evidence workspace; they do not represent a browser upload-to-export end-to-end run. Automatic approval review rejected starting the separate QA frontend, including a safer loopback-bound attempt, with only “blocked by policy” as the reason. The isolated API and component integration tests cover those write/export workflows. No synthetic personal data was introduced into the live application to bypass this boundary.

A final populated matching check used canonical opportunity 35945 (Cambridge Consultants, AI Engineering Internship 2027). All eight width/theme combinations retained visible UNKNOWN eligibility and 0% confirmed coverage for the pending source, without overflow/API alerts; see `verification/PHASE_3_BROWSER_MATCH_FINAL.json`. Final-build tailoring showed explicit claim-subset selection and correctly blocked creation with zero confirmed claims.

## Subsequent verification · December 3, 2026

A later full local regression re-ran the current build: 1,408 backend and 139 frontend tests passed, ESLint, TypeScript and the production build passed, and the five-template DOCX batch re-validated 10 of 10 synthetic outputs through the same renderer. The counts above describe the 3 November run and are left unchanged. [Current results](PHASE_5_TEST_RESULTS.md)
