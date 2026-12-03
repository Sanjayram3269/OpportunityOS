# Phase 3 architecture and operations

## Data flow

Authenticated upload → bounded multipart body → extension/MIME/signature/ZIP checks → optional local malware scanner → opaque private file → bounded parser subprocess → extracted claim candidates → evidence review → explicit profile reconciliation / questions → opportunity comparison → draft version → claim-level review → explicit approval → verified preview/export.

Original uploads are immutable. A confirmed claim is a user attestation, not independent verification. Inferred dates, grouping, repository observations and OCR output remain reviewable candidates. Every claim retains extracted/current values, source quote, source identifier, document/page where available, confidence, status and verification time. Corrections preserve the original extraction. A source-backed manual claim can record certificates, publications, project descriptions and experience evidence without automatically fetching or executing a URL.

## Database extension

Additive migration `e703_resume`, following `e702_discovery`, creates:

| Table | Purpose |
|---|---|
| `resume_documents` | Owner, immutable binary reference/hash, parse result, scan state, consent and retention |
| `resume_claims` | Evidence, confidence, confirmation, proficiency and source links |
| `resume_questions` | Prioritized, idempotent missing-information workflow |
| `resume_versions` | Supported item snapshots, proposed/reviewed changes, template and parent lineage |
| `resume_exports` | Private generated artifacts, hashes and validation results |
| `resume_audit` | Private operational event history using IDs and event metadata |

`applications.resume_version_id` is nullable and references an approved attached version. Deletion clears that reference through the foreign key. Existing application status is not changed by attachment. The migration contains frozen PostgreSQL DDL, not imports of future ORM definitions.

Profile reconciliation writes only selected confirmed fields into the existing Profile/Skill/Project/Experience tables. Conflicting profile values are shown before approval; conflicting selections are rejected. Legacy placeholder identity requires both a real confirmed name and email before replacement. Skills use the existing normalizer; proficiency remains unassessed unless explicitly supplied. Project and experience groups require confirmed identifying fields, and repository ownership never establishes employment.

Confirmed claims can be linked between owner documents. Their original source/hash is retained, imported project/education groups are kept separate, and source revocation/change/expiry blocks dependent exports. Deleting a source purges its linked claims and dependent versions/exports as well as its original binary. Previously approved canonical profile changes remain separate and are explicitly disclosed.

## Intelligence and tailoring

Local analysis exposes weighted completeness, evidence, clarity, impact and ATS extraction diagnostics. It reports repetition, weak bullets, formatting metadata, project-supported skills and missing context. Weights are saved per document. This is an explainable heuristic rubric, not a hiring probability or a comprehensive ATS simulation.

Opportunity comparison reads canonical real opportunities and uses confirmed evidence for keyword coverage. It returns canonical score, eligibility status/evidence, eligible countries and remote scope without writing Opportunity fields. Unknown or prohibited work authorization is not converted into eligibility by a resume score. Missing keywords remain gaps.

Five A4, single-column templates adjust section order: minimal professional, technical engineering, research/academic, AI/ML and software development. Drafts retain claim IDs and value hashes. Conflicting confirmed singleton fields block version creation unless the user explicitly selects a consistent claim subset. Conservative presentation suggestions preserve token order, metrics, negations and scope; users accept, reject, edit or choose the original. More substantial factual corrections require separate confirmed evidence. Approved versions are immutable; restoration creates a new draft. Exports recheck current source confirmation and value hashes, so approval cannot freeze a revoked claim into a reusable export.

## Export contract

ReportLab generates PDFs with embedded Vera fonts and an 11 pt body. DOCX uses ordinary single-column Arial paragraphs, not layout tables or floating elements. Name/contact ordering and semantic deduplication prevent repetition of education subfields. Technologies stay associated with their project group.

Every export is text-extracted and page-count checked. DOCX is rendered by LibreOffice before acceptance. Overflow produces an actionable error; two pages require an explicit request. The implementation never silently shrinks typography or crops content. Unsupported characters fail explicitly. Generated DOCX/PDF links preserve visible HTTPS URLs without fetching targets. Layout previews are private, transient PDFs; downloads revalidate ownership, evidence and content hash.

Export runs per approved version: `POST /versions/{id}/export` records one `resume_exports` row and stores the generated artifact, so repeated calls are not idempotent. There is no batch-export endpoint and no batch UI. `scripts/phase3_export_qa.py` is a synthetic acceptance loop over the five templates that renders through the same `render.generate` path without touching the database. It is sequential and stops at the first failing template, it writes only labelled `SYNTHETIC-QA-` files, and reruns produce content-identical DOCX files whose ZIP entry timestamps differ, so byte hashes are not comparable between runs.

## API and frontend

`verification/PHASE_3_API_INVENTORY.json` lists **27 paths / 29 operations**, all under authenticated `/resumes`. These cover upload/document/original/delete/retention, evidence/profile import/source linking, questions, reconciliation, analysis, GitHub, opportunity matching, versions/review/approval/restore/compare, preview/export/download, application attachment, consent and optional AI suggestions.

The BFF explicitly allowlists methods and numeric-ID routes, bounds resume request bodies to 11 MB including multipart overhead, preserves safe binary headers and keeps all credentials server-side. The API also bounds upload bodies before multipart spooling. Uploads use FormData without a forced JSON Content-Type.

`/resumes` contains 12 responsive sections: Overview, Documents, Evidence ledger, Profile comparison, Questions, Skills intelligence, GitHub evidence, Opportunity match, Tailoring, Change review, Preview & export, Version history. The sidebar, opportunity detail, Action Center and notifications link to this workspace.

## Configuration

Server-only settings (defaults do not alter existing `.env` files):

| Setting | Default / purpose |
|---|---|
| `RESUME_STORAGE_DIR` | Empty → user-home `.opportunityos/resume-vault`, outside frontend/public |
| `RESUME_MAX_UPLOAD_MB` | 10; BFF additionally limits the complete request to 11 MB |
| `RESUME_PARSE_TIMEOUT` | 45 seconds; PDF maximum 30 pages and 200,000 extracted characters |
| `RESUME_TESSERACT_PATH` | Optional local OCR binary; otherwise PATH lookup |
| `RESUME_CLAMSCAN_PATH` | Optional scanner; a configured scanner failure rejects upload |
| `RESUME_SOFFICE_PATH` | Optional LibreOffice binary; otherwise PATH/private-cache discovery |
| `RESUME_EXTERNAL_AI_ALLOWED` | False; separate server gate, never sufficient without document consent |

Existing `AI_API_URL`, `AI_API_KEY`, `AI_MODEL` and `AI_TIMEOUT` configure the shared OpenAI-compatible provider. Resume consent is tied to the displayed origin/model. Only selected confirmed non-contact claim text is eligible; the binary, identity and education are excluded. Provider errors, invalid schemas and unsupported claims retain the deterministic draft.

Public GitHub analysis needs explicit account/repository selection and consent, not a new credential. It uses fixed-host public endpoints, a commit snapshot and bounded root README/manifests/language metadata. No code executes, private repositories are not accessed, and README-linked external URLs are not fetched.

## Retention and reproduction

Uploaded binaries default to a 365-day expiry, editable through the workspace. Expired evidence is blocked until explicitly renewed or deleted. Expiry is not represented as automatic physical erasure; no background purge/scheduler change was installed. Manual deletion purges active-vault artifacts; external backups are managed separately.

Run API tests from `apps/api` with `DATABASE_URL=postgresql+psycopg://phase1_test@127.0.0.1:55439/opportunityos_phase1_sandbox`, then `.venv/Scripts/python.exe -m pytest -ra -q`. Conftest substitutes its guarded `_test` database. Never point pytest at the live schema. `scripts/phase3_data_guard.py` and `scripts/phase3_row_integrity.py` are read-only verifiers; `scripts/phase3_export_qa.py` generates only labelled synthetic, database-free artifacts.
