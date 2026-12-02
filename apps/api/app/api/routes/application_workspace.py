"""Local application preparation and explicit manual portal handoff."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import csv
from io import StringIO
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import String, cast, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.application import Application, Action
from app.models.application_event import ApplicationEvent
from app.models.application_preparation import ApplicationPreparation, ApplicationReview, ApplicationSubmission
from app.models.company import Company
from app.models.followup import FollowUp
from app.models.opportunity import Opportunity
from app.models.opportunity_evidence import OpportunityEvidence
from app.models.profile import Profile
from app.models.resume import ResumeDocument, ResumeExport, ResumeVersion
from app.matching.normalizer import extract_skills_from_text, normalize_skill
from app.resume import service as resumes, storage
from app.schemas.preferences import Preferences
from app.services.application import create_application, transition_application
from app.services.internship_intelligence import plain, remote_eligible
from app.services.followup import create_followup
from app.services.notifications import _create_notification
from app.services.profile_identity import is_legacy_demo

router = APIRouter(prefix="/application-workspace", tags=["application-workspace"])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class FieldInput(Input):
    label: str = Field(min_length=1, max_length=240)
    kind: str = Field(default="text", pattern="^(text|email|phone|date|number|select|multi-select|checkbox|radio|file|long-text)$")
    required: bool = True
    options: list[str] = Field(default_factory=list, max_length=60)
    answer: str = Field(default="", max_length=3000)

    @model_validator(mode="after")
    def validate_answer(self):
        if self.answer and self.kind in {"select", "radio"} and self.answer not in self.options:
            raise ValueError("Select one of the listed options")
        if self.answer and self.kind == "multi-select" and any(
            part.strip() not in self.options for part in self.answer.split(",")
        ):
            raise ValueError("Select only listed options")
        return self


class Interview(Input):
    scheduled_at: datetime
    kind: str = Field(min_length=1, max_length=80)
    interviewer: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=2500)
    feedback: str = Field(default="", max_length=2500)
    outcome: str = Field(default="", max_length=120)

    @model_validator(mode="after")
    def require_timezone(self):
        if self.scheduled_at.utcoffset() is None:
            raise ValueError("Interview date must include a timezone")
        return self


class Draft(Input):
    instructions: str = Field(default="", max_length=12000)
    fields: list[FieldInput] = Field(default_factory=list, max_length=40)
    motivation: str = Field(default="", max_length=1200)
    letter: str = Field(default="", max_length=8000)
    proposal: str = Field(default="", max_length=6000)
    scope: str = Field(default="", max_length=3000)
    pricing: str = Field(default="", max_length=1000)
    deliverables: str = Field(default="", max_length=2000)
    milestones: str = Field(default="", max_length=2000)
    contract_status: str = Field(default="", max_length=100)
    resume_export_id: int | None = None
    interviews: list[Interview] = Field(default_factory=list, max_length=20)
    archived: bool = False


class Decision(Input):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirm: bool


class Handoff(Decision):
    key: str = Field(pattern=r"^[a-zA-Z0-9_-]{12,64}$")


class Receipt(Input):
    confirm: bool
    reference: str = Field(min_length=1, max_length=1000)


class Generate(Input):
    kind: str = Field(pattern="^(answer|letter|proposal)$")
    question: str = Field(default="", max_length=240)
    style: str = Field(default="professional", pattern="^(professional|technical|research|startup|concise)$")
    length: str = Field(default="medium", pattern="^(short|medium|detailed)$")


class Reminder(Input):
    scheduled_at: datetime
    kind: str = Field(pattern="^(recruiter|interview|assessment|offer|confirmation)$")


def digest(value):
    return sha256(json.dumps(jsonable_encoder(value), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def destination(value):
    if not value or re.search(r"[\x00-\x20\\]", value):
        return None
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        if url.scheme == "https" and "." in host and not url.username and url.password is None and url.port in (None, 443):
            return value
    except ValueError:
        pass
    return None


def provider_for(url):
    host = urlsplit(url).hostname if url else None
    providers = {
        "greenhouse.io": "Greenhouse", "lever.co": "Lever", "ashbyhq.com": "Ashby",
        "smartrecruiters.com": "SmartRecruiters", "myworkdayjobs.com": "Workday",
    }
    return next((name for domain, name in providers.items()
                 if host and (host == domain or host.endswith("." + domain))), "Employer portal")


def application(db, application_id, lock=False):
    query = select(Application).where(Application.id == application_id)
    app = db.scalar(query.with_for_update() if lock else query)
    if app is None:
        raise HTTPException(404, "Application not found")
    return app


def preparation(db, app):
    prep = db.get(ApplicationPreparation, app.id)
    if prep is None:
        prep = ApplicationPreparation(application_id=app.id, draft=Draft().model_dump(mode="json"))
        db.add(prep)
        db.flush()
    return prep


def note(db, app, event, label, metadata=None):
    db.add(ApplicationEvent(
        application_id=app.id, event_type=event, to_status=app.status,
        label=label, occurred_at=datetime.now(timezone.utc),
        metadata_json=json.dumps(metadata) if metadata else None,
    ))


def alert(db, app, event, title, due_at=None):
    _create_notification(db, notification_type=event, title=title, message=None,
                         severity="MEDIUM", source_type="application", source_id=app.id, due_at=due_at)
    action = db.scalar(select(Action).where(Action.entity_type == "application", Action.entity_id == app.id,
                                            Action.action_type == event))
    if action is None:
        db.add(Action(action_type=event, entity_type="application", entity_id=app.id,
                      title=title, source="application_workspace", priority="P2", due_at=due_at))
    elif event == "APPLICATION_APPROVAL_PENDING" and action.status in {"COMPLETED", "DISMISSED"}:
        action.status = "OPEN"
        action.completed_at = None
    elif due_at is not None:
        action.due_at = due_at


def finish_action(db, app, event):
    action = db.scalar(select(Action).where(Action.entity_type == "application", Action.entity_id == app.id,
                                            Action.action_type == event, Action.status.in_(["OPEN", "IN_PROGRESS"])))
    if action:
        action.status = "COMPLETED"
        action.completed_at = datetime.now(timezone.utc)


def get_profile(db):
    profile = db.scalar(select(Profile).order_by(Profile.id).limit(1))
    return profile if profile and not is_legacy_demo(profile) else None


PROFILE_FIELDS = {
    "full name": "name", "name": "name", "email": "email", "email address": "email",
    "phone": "phone", "phone number": "phone", "current city": "current_city",
    "degree": "degree", "institution": "institution", "graduation year": "graduation_year",
    "expected graduation year": "graduation_year", "github": "github_url",
    "linkedin": "linkedin_url", "portfolio": "portfolio_url",
}


def resume_export(db, app, export_id):
    artifact = db.get(ResumeExport, export_id)
    if not artifact:
        raise HTTPException(409, "The selected résumé export is unavailable")
    version = resumes.version(db, artifact.version_id)
    if version.status != "APPROVED" or version.opportunity_id not in (None, app.opportunity_id):
        raise HTTPException(409, "Choose a compatible approved résumé")
    try:
        resumes.check_evidence(db, version)
        content = storage.file_path(artifact.storage_key).read_bytes()
    except (ValueError, OSError):
        raise HTTPException(409, "The selected résumé evidence or file is unavailable") from None
    if sha256(content).hexdigest() != artifact.content_hash:
        raise HTTPException(409, "The selected résumé file failed its integrity check")
    return artifact, version


def context(db, app, draft):
    opportunity = db.get(Opportunity, app.opportunity_id)
    company = db.get(Company, opportunity.company_id)
    profile = get_profile(db)
    source = destination(app.application_url or opportunity.source_url)
    references = db.scalars(select(OpportunityEvidence).where(
        OpportunityEvidence.opportunity_id == opportunity.id
    ).order_by(OpportunityEvidence.id).limit(40)).all()
    requirements = [
        {"field": key, "value": value, "source": opportunity.source_url, "status": "RECORDED",
         "confidence": next((item.get("confidence") for item in (opportunity.requirements or {}).get("extraction_evidence", [])
                             if item.get("field") == key), None)}
        for key, value in sorted((opportunity.requirements or {}).items())
        if value is not None and value != [] and key != "extraction_evidence"
    ]
    required_artifacts = set()
    for value, origin in ((opportunity.description, "Opportunity description"), (draft.instructions, "User-provided instructions")):
        for line in re.split(r"[\r\n]+|(?<=[.!?])\s+", plain(value))[:250]:
            for name, pattern in (("resume", r"(?:résumé|resume|cv)"), ("letter", r"cover letter")):
                explicit = rf"(?:required\s*:\s*|please (?:include|attach) (?:a |your )?){pattern}\b|\b{pattern}\s+(?:is\s+)?required\b"
                if re.search(explicit, line, re.I):
                    required_artifacts.add(name)
            if re.search(r"\b(resume|cover letter|portfolio|transcript|certificates?|references?|assessment|work authorization|visa|graduation|gpa|eligible|required|minimum|preferred)\b", line, re.I):
                requirements.append({"field": "instruction", "value": line[:1000], "source": origin, "status": "REQUIRES_CONFIRMATION"})
                if len(requirements) >= 60:
                    break
    eligibility = {"stated_eligibility": opportunity.eligibility_status or "UNKNOWN"}
    now = datetime.now(timezone.utc)
    eligibility["deadline"] = (
        "UNKNOWN" if not opportunity.deadline else "DOES_NOT_MEET" if opportunity.deadline <= now else "MEETS"
    )
    source_years = (opportunity.requirements or {}).get("graduation_year")
    if isinstance(source_years, list) and source_years:
        eligibility["graduation_year"] = (
            "UNKNOWN" if not profile or not profile.graduation_year else
            "MEETS" if str(profile.graduation_year) in {str(year) for year in source_years} else "DOES_NOT_MEET"
        )
    recorded = opportunity.requirements or {}
    for field in ("degree", "minimum_cgpa", "experience", "work_authorization_text", "visa_sponsorship",
                  "hours_per_week", "duration_min_weeks", "duration_max_weeks"):
        if field in recorded and recorded[field] is not None:
            eligibility[field] = "REQUIRES_CONFIRMATION"
    if opportunity.arrangement == "REMOTE":
        if profile and (profile.internship_preferences or {}).get("residence_country"):
            remote = remote_eligible(opportunity, Preferences.model_validate(profile.internship_preferences))
            eligibility["remote_residency"] = "UNKNOWN" if remote is None else "MEETS" if remote else "DOES_NOT_MEET"
        else:
            eligibility["remote_residency"] = "UNKNOWN"
    if opportunity.joining_month:
        eligibility["joining_availability"] = "REQUIRES_CONFIRMATION"
    fields = []
    for field in draft.fields:
        attr = PROFILE_FIELDS.get(field.label.casefold())
        suggestion = getattr(profile, attr, None) if profile and attr else None
        fields.append(field.model_dump() | {"suggestion": suggestion, "evidence": f"profile:{profile.id}:{attr}" if suggestion else None})
    selected = None
    evidence = {}
    supported_skills = set()
    if draft.resume_export_id:
        artifact, version = resume_export(db, app, draft.resume_export_id)
        selected = {"id": artifact.id, "version_id": version.id, "hash": artifact.content_hash,
                    "format": artifact.format, "template": version.template, "validation": artifact.validation}
        references_by_text = {
            item["text"]: f'resume:{version.id}:claim:{item["claim_id"]}'
            for item in version.items if item.get("included", True) and item.get("text")
        }
        for line in references_by_text:
            supported_skills.update(extract_skills_from_text(line))
        sections = {"letter": draft.letter, "proposal": draft.proposal}
        sections.update({f"field:{index}": field.answer for index, field in enumerate(draft.fields)})
        evidence = {
            key: sorted({references_by_text[line] for line in content.splitlines() if line in references_by_text})
            for key, content in sections.items() if content
        }
    for index, field in enumerate(fields):
        if field["suggestion"] is not None and field["answer"] == str(field["suggestion"]):
            evidence.setdefault(f"field:{index}", []).append(field["evidence"])
    for skill in recorded.get("required_skills") or []:
        eligibility[f"skill:{skill}"] = "MEETS" if normalize_skill(skill) in supported_skills else "UNKNOWN"
    return jsonable_encoder({
        "application_id": app.id, "opportunity_id": opportunity.id, "role": opportunity.title,
        "company": company.name, "company_website": company.website,
        "destination": source, "description": plain(opportunity.description)[:15000],
        "department": opportunity.department, "type": opportunity.type, "location": opportunity.location,
        "arrangement": opportunity.arrangement, "compensation": opportunity.compensation_text,
        "joining_month": opportunity.joining_month, "duration_weeks": opportunity.duration_weeks,
        "deadline": opportunity.deadline, "eligibility_text": opportunity.eligibility_text,
        "provenance": [{"id": ref.id, "source": ref.source, "url": ref.original_url} for ref in references],
        "requirements": requirements, "eligibility": eligibility, "fields": fields,
        "required_artifacts": sorted(required_artifacts),
        "answer_evidence": evidence,
        "resume": selected, "attached_version_id": app.resume_version_id,
        "draft": draft.model_dump(mode="json", exclude={"interviews", "archived"}), "method": "MANUAL_PORTAL",
        "provider": provider_for(source), "capability": "MANUAL_PREPARATION_ONLY",
    })


def blockers(snapshot):
    missing = [field["label"] for field in snapshot["fields"] if field["required"] and not (
        field["answer"] or (field["kind"] == "file" and field["label"].casefold() in {"resume", "résumé", "cv"} and snapshot["resume"])
    )]
    if not snapshot["destination"]:
        missing.append("HTTPS application destination")
    if snapshot["resume"] and snapshot["resume"]["version_id"] != snapshot["attached_version_id"]:
        missing.append("Re-select the résumé export to reconcile the attached version")
    if "resume" in snapshot["required_artifacts"] and not snapshot["resume"]:
        missing.append("Attach the required approved résumé")
    if "letter" in snapshot["required_artifacts"] and not snapshot["draft"]["letter"]:
        missing.append("Write the required cover letter")
    if snapshot["eligibility"]["stated_eligibility"] == "INELIGIBLE" or "DOES_NOT_MEET" in snapshot["eligibility"].values():
        missing.append("Resolve the recorded eligibility restriction or expired deadline")
    return missing


def form_fields(text):
    labels = {}
    for line in text.splitlines():
        label = line.strip().lstrip("-• ").strip()
        if not label or len(label) > 240:
            continue
        required = label.endswith("*")
        label = label.rstrip("*: ").strip()
        if not label:
            continue
        key = label.casefold()
        if key in PROFILE_FIELDS or line.strip().endswith(("?", ":", "*")):
            kind = "email" if PROFILE_FIELDS.get(key) == "email" else "long-text" if label.endswith("?") else "text"
            labels.setdefault(key, FieldInput(label=label, kind=kind, required=required).model_dump())
        if len(labels) == 40:
            break
    return list(labels.values())


@router.post("/{application_id}/form")
def import_form(application_id: int, pasted: str = Form(""), file: UploadFile | None = File(None),
                db: Session = Depends(get_db)):
    application(db, application_id)
    if len(pasted) > 12000:
        raise HTTPException(422, "Paste at most 12,000 characters")
    source = "Pasted instructions"
    warnings = []
    fields = None
    if file:
        source = storage.safe_name(file.filename)
        data = file.file.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024:
            raise HTTPException(413, "Form document exceeds 2 MB")
        key = None
        try:
            if source.lower().endswith(".csv"):
                rows = csv.DictReader(StringIO(data.decode("utf-8-sig")), strict=True)
                if not rows.fieldnames or "label" not in rows.fieldnames:
                    raise ValueError("CSV must have a label column")
                fields = []
                for row in rows:
                    fields.append(FieldInput(label=row["label"], kind=row.get("kind") or "text",
                                             required=(row.get("required") or "").strip().lower() in {"true", "yes", "1"},
                                             options=(row.get("options") or "").split("|") if row.get("options") else []).model_dump())
                    if len(fields) == 40:
                        break
            else:
                media = storage.validate(data, source, file.content_type)
                key = storage.save(data, "pdf" if media == storage.PDF else "docx")
                storage.scanner(storage.file_path(key))
                parsed = storage.parse_file(key, media, ocr=True)
                pasted = "\n".join(page["text"] for page in parsed["pages"])[:12000]
                warnings = parsed.get("warnings", [])
        except (ValueError, OSError, csv.Error):
            raise HTTPException(422, "Could not read the form. Check the file type, size or CSV columns.") from None
        finally:
            if key:
                storage.remove(key)
    return {"fields": form_fields(pasted) if fields is None else fields,
            "source": source, "instructions": pasted, "warnings": warnings}


@router.get("")
def list_workspace(q: str = Query("", max_length=160), status: str = Query("", max_length=30),
                   department: str = Query("", max_length=100), kind: str = Query("", max_length=50),
                   location: str = Query("", max_length=100), arrangement: str = Query("", max_length=20),
                   compensation: str = Query("", max_length=30), source: str = Query("", max_length=100),
                   deadline_before: datetime | None = None, applied_after: datetime | None = None,
                   sort: str = Query("recent", pattern="^(recent|deadline|company)$"),
                   offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    query = select(Application, Opportunity.title, Company.name, ApplicationPreparation.status).join(
        Opportunity, Application.opportunity_id == Opportunity.id
    ).join(Company, Opportunity.company_id == Company.id).outerjoin(
        ApplicationPreparation, ApplicationPreparation.application_id == Application.id
    )
    if q:
        term = "%" + q + "%"
        query = query.where(or_(Opportunity.title.ilike(term), Company.name.ilike(term)))
    archived = cast(ApplicationPreparation.draft["archived"].as_string(), String) == "true"
    if status == "ARCHIVED":
        query = query.where(archived)
    elif status == "DRAFT":
        query = query.where(or_(ApplicationPreparation.status.is_(None), ApplicationPreparation.status == status))
    elif status:
        query = query.where(or_(Application.status == status, ApplicationPreparation.status == status))
    for value, column in ((department, Opportunity.department), (kind, Opportunity.type),
                          (location, Opportunity.location), (arrangement, Opportunity.arrangement),
                          (compensation, Opportunity.compensation_status), (source, Opportunity.source_name)):
        if value:
            query = query.where(column.ilike("%" + value + "%"))
    if deadline_before:
        query = query.where(Opportunity.deadline <= deadline_before)
    if applied_after:
        query = query.where(Application.applied_at >= applied_after)
    order = {"recent": Application.updated_at.desc(), "deadline": Opportunity.deadline.asc().nulls_last(),
             "company": Company.name.asc()}[sort]
    return [
        {"id": app.id, "role": title, "company": company, "status": app.status, "preparation": prep or "DRAFT"}
        for app, title, company, prep in db.execute(query.order_by(order, Application.id.desc()).offset(offset).limit(limit))
    ]


@router.post("/prepare/{opportunity_id}")
def prepare(opportunity_id: int, db: Session = Depends(get_db)):
    opportunity = db.scalar(select(Opportunity).where(Opportunity.id == opportunity_id).with_for_update())
    if not opportunity:
        raise HTTPException(404, "Opportunity not found")
    app = db.scalar(select(Application).where(Application.opportunity_id == opportunity_id)
                    .order_by(Application.id).with_for_update())
    if app is None:
        app = create_application(db, opportunity_id=opportunity_id, lead_id=opportunity.lead_id,
                                 application_url=destination(opportunity.source_url))
    preparation(db, app)
    db.commit()
    return {"application_id": app.id}


@router.get("/{application_id}")
def detail(application_id: int, db: Session = Depends(get_db)):
    app = application(db, application_id)
    prep = db.get(ApplicationPreparation, app.id)
    draft = Draft.model_validate(prep.draft) if prep else Draft()
    attachment_error = None
    try:
        snapshot = context(db, app, draft)
    except HTTPException as exc:
        attachment_error = exc.detail
        snapshot = context(db, app, draft.model_copy(update={"resume_export_id": None}))
        snapshot["draft"] = draft.model_dump(mode="json")
    profile = get_profile(db)
    exports = []
    if profile:
        query = select(ResumeExport, ResumeVersion).join(ResumeVersion, ResumeVersion.id == ResumeExport.version_id).join(
            ResumeDocument, ResumeDocument.id == ResumeVersion.document_id
        ).where(ResumeDocument.profile_id == profile.id, ResumeVersion.status == "APPROVED",
                or_(ResumeVersion.opportunity_id.is_(None), ResumeVersion.opportunity_id == app.opportunity_id))
        for artifact, version in db.execute(query.order_by(ResumeVersion.opportunity_id.desc().nulls_last(), ResumeExport.id.desc()).limit(50)):
            exports.append({"id": artifact.id, "version_id": version.id, "label": version.label, "template": version.template,
                            "format": artifact.format, "created_at": artifact.created_at, "validation": artifact.validation})
    submission = db.scalar(select(ApplicationSubmission).where(ApplicationSubmission.application_id == app.id))
    current_hash = digest(snapshot)
    review = db.get(ApplicationReview, prep.approved_review_id) if prep and prep.approved_review_id else None
    state = prep.status if prep else "DRAFT"
    if state in {"PENDING_APPROVAL", "APPROVED"} and (attachment_error or prep.reviewed_hash != current_hash):
        state = "PREPARING"
    return {"snapshot": snapshot, "draft": draft.model_dump(mode="json"), "digest": current_hash, "status": state,
            "tracking_status": app.status, "exports": exports, "blockers": blockers(snapshot),
            "attachment_error": attachment_error,
            "approved_at": review.approved_at if review and not attachment_error and review.digest == current_hash else None,
            "submission": {"status": submission.status, "receipt": submission.receipt,
                           "packet": db.get(ApplicationReview, submission.review_id).snapshot} if submission else None}


@router.put("/{application_id}")
def save(application_id: int, body: Draft, db: Session = Depends(get_db)):
    app = application(db, application_id, True)
    prep = preparation(db, app)
    previous = Draft.model_validate(prep.draft)
    if db.scalar(select(ApplicationSubmission.id).where(ApplicationSubmission.application_id == app.id)):
        excluded = {"interviews", "archived"}
        if previous.model_dump(exclude=excluded) != body.model_dump(exclude=excluded):
            raise HTTPException(409, "Application material is locked after submission handoff")
    else:
        if body.resume_export_id:
            _, version = resume_export(db, app, body.resume_export_id)
            app.resume_version_id = version.id
        elif previous.resume_export_id:
            app.resume_version_id = None
        excluded = {"interviews", "archived"}
        if previous.model_dump(exclude=excluded) != body.model_dump(exclude=excluded):
            prep.status = "PREPARING"
            prep.approved_review_id = None
            prep.reviewed_hash = None
    if body.interviews != previous.interviews:
        note(db, app, "INTERVIEWS_UPDATED", "Interview schedule updated")
        if body.interviews:
            alert(db, app, "APPLICATION_INTERVIEW", "Application interview scheduled", body.interviews[0].scheduled_at)
    prep.draft = body.model_dump(mode="json")
    note(db, app, "PREPARATION_SAVED", "Application preparation saved")
    db.commit()
    return detail(app.id, db)


@router.post("/{application_id}/generate")
def generate(application_id: int, body: Generate, db: Session = Depends(get_db)):
    app = application(db, application_id)
    prep = db.get(ApplicationPreparation, app.id)
    draft = Draft.model_validate(prep.draft) if prep else Draft()
    snapshot = context(db, app, draft)
    key = body.question.casefold().strip(" ?")
    if body.kind == "answer":
        attr = PROFILE_FIELDS.get(key)
        profile = get_profile(db)
        if attr and profile and getattr(profile, attr):
            return {"text": str(getattr(profile, attr)), "evidence": [f"profile:{profile.id}:{attr}"]}
        if re.search(r"why|motivat", key) and draft.motivation:
            return {"text": draft.motivation, "evidence": ["user:saved_motivation"]}
        if re.search(r"why|motivat|career goal|availability|relocat|compensat|authoriz|salary|citizen|visa", key):
            return {"text": "", "evidence": [], "missing": "Enter your own preference, motivation or authorization answer."}
    if not draft.resume_export_id:
        return {"text": "", "evidence": [], "missing": "Select an approved résumé export first."}
    _, version = resume_export(db, app, draft.resume_export_id)
    words = set(re.findall(r"[a-z0-9]+", (body.question + " " + snapshot["role"]).lower()))
    evidence = [item for item in version.items if item.get("included", True) and
                item.get("category") in {"skills", "projects", "experience", "education", "research", "achievements"}]
    emphasis = {"technical": {"skills", "projects"}, "research": {"education", "research"},
                "startup": {"projects", "experience"}, "professional": {"experience"},
                "concise": {"education", "experience"}}[body.style]
    evidence.sort(key=lambda item: (
        -len(words & set(re.findall(r"[a-z0-9]+", item["text"].lower()))),
        item.get("category") not in emphasis,
    ))
    evidence = evidence[:{"short": 1, "medium": 2, "detailed": 4}[body.length]]
    if not evidence:
        return {"text": "", "evidence": [], "missing": "Review relevant evidence in the Resume Workspace first."}
    quotes = "\n".join(item["text"] for item in evidence)
    if body.kind == "letter":
        if not draft.motivation:
            return {"text": "", "evidence": [], "missing": "Add and save your own motivation first."}
        company, role = snapshot["company"], snapshot["role"]
        text = {
            "professional": f"Dear {company} hiring team,\n\nI am applying for {role}. {draft.motivation}\n\n{quotes}\n\nThank you for considering my application.",
            "technical": f"Dear {company} hiring team,\n\nI am applying for {role}. Here is relevant technical work from my résumé.\n\n{quotes}\n\n{draft.motivation}\n\nThank you for your time.",
            "research": f"Dear {company} selection committee,\n\nI would like to be considered for {role}. {draft.motivation}\n\nMy preparation includes the following.\n\n{quotes}\n\nThank you for reviewing my application.",
            "startup": f"Hello {company} team,\n\n{draft.motivation}\n\nI am applying for {role}. Here is some of my relevant work.\n\n{quotes}\n\nThank you for taking a look.",
            "concise": f"Dear {company} team,\n\nI am applying for {role}. {draft.motivation}\n\n{evidence[0]['text']}\n\nThank you for your consideration.",
        }[body.style]
    elif body.kind == "proposal":
        if not draft.scope or not draft.pricing:
            return {"text": "", "evidence": [], "missing": "Save your proposed scope and pricing first."}
        text = f'{snapshot["role"]}\n\nProposed scope: {draft.scope}\nDeliverables: {draft.deliverables}\nMilestones: {draft.milestones}\nPricing: {draft.pricing}\n\nRelevant evidence:\n{quotes}'
    else:
        text = quotes
    return {"text": text, "evidence": [f'resume:{version.id}:claim:{item["claim_id"]}' for item in evidence]}


def reviewed_snapshot(db, app, prep, body):
    if not body.confirm:
        raise HTTPException(422, "Explicit confirmation is required")
    if app.status not in {"NOT_APPLIED", "READY"}:
        raise HTTPException(409, "This application is already being tracked or is closed")
    draft = Draft.model_validate(prep.draft)
    if draft.archived:
        raise HTTPException(409, "Restore the application before proceeding")
    snapshot = context(db, app, draft)
    missing = blockers(snapshot)
    if missing:
        raise HTTPException(409, "Resolve before review: " + ", ".join(missing))
    if digest(snapshot) != body.digest:
        raise HTTPException(409, "The application changed. Reload and review the current snapshot.")
    return snapshot


@router.post("/{application_id}/review")
def request_review(application_id: int, body: Decision, db: Session = Depends(get_db)):
    app = application(db, application_id, True)
    prep = preparation(db, app)
    reviewed_snapshot(db, app, prep, body)
    prep.status = "PENDING_APPROVAL"
    prep.reviewed_hash = body.digest
    prep.approved_review_id = None
    note(db, app, "REVIEW_REQUESTED", "Application ready for approval")
    alert(db, app, "APPLICATION_APPROVAL_PENDING", "Application ready for approval")
    db.commit()
    return detail(app.id, db)


@router.post("/{application_id}/approve")
def approve(application_id: int, body: Decision, db: Session = Depends(get_db)):
    app = application(db, application_id, True)
    prep = preparation(db, app)
    snapshot = reviewed_snapshot(db, app, prep, body)
    if prep.status != "PENDING_APPROVAL" or prep.reviewed_hash != body.digest:
        raise HTTPException(409, "Request approval for this exact review first")
    review = ApplicationReview(application_id=app.id, snapshot=snapshot, digest=body.digest, approver="owner")
    db.add(review)
    db.flush()
    prep.status = "APPROVED"
    prep.approved_review_id = review.id
    note(db, app, "APPLICATION_APPROVED", "Application snapshot approved", {"review_id": review.id, "digest": body.digest})
    finish_action(db, app, "APPLICATION_APPROVAL_PENDING")
    db.commit()
    return detail(app.id, db)


@router.post("/{application_id}/handoff")
def handoff(application_id: int, body: Handoff, db: Session = Depends(get_db)):
    app = application(db, application_id, True)
    existing = db.scalar(select(ApplicationSubmission).where(ApplicationSubmission.application_id == app.id))
    if existing:
        previous_review = db.get(ApplicationReview, existing.review_id)
        if body.confirm and existing.key == body.key and previous_review.digest == body.digest:
            return {"status": existing.status, "destination": previous_review.snapshot["destination"]}
        raise HTTPException(409, "A prior handoff exists. Verify its result in the portal before recording a receipt.")
    prep = preparation(db, app)
    snapshot = reviewed_snapshot(db, app, prep, body)
    review = db.get(ApplicationReview, prep.approved_review_id) if prep.approved_review_id else None
    if prep.status != "APPROVED" or not review or review.digest != body.digest:
        raise HTTPException(409, "Approve this exact application before confirming the handoff")
    db.add(ApplicationSubmission(application_id=app.id, review_id=review.id, key=body.key,
                                 status="CONFIRMATION_PENDING"))
    prep.status = "CONFIRMATION_PENDING"
    note(db, app, "MANUAL_HANDOFF", "Manual portal handoff confirmed", {"review_id": review.id})
    alert(db, app, "APPLICATION_RECEIPT_PENDING", "Verify the portal result and record an application receipt")
    db.commit()
    return {"status": prep.status, "destination": snapshot["destination"]}


@router.post("/{application_id}/receipt")
def record_receipt(application_id: int, body: Receipt, db: Session = Depends(get_db)):
    if not body.confirm:
        raise HTTPException(422, "Confirm that the external portal accepted the application")
    app = application(db, application_id, True)
    submission = db.scalar(select(ApplicationSubmission).where(ApplicationSubmission.application_id == app.id))
    if not submission:
        raise HTTPException(409, "Confirm a manual handoff before recording a receipt")
    if submission.receipt:
        if submission.receipt["reference"] != body.reference:
            raise HTTPException(409, "A receipt is already recorded")
        return detail(app.id, db)
    if app.status == "NOT_APPLIED":
        transition_application(db, app.id, "READY")
    if app.status == "READY":
        transition_application(db, app.id, "APPLIED")
    submission.status = "TRACKING"
    submission.receipt = {"reference": body.reference, "source": "USER_REPORTED", "recorded_at": datetime.now(timezone.utc).isoformat()}
    prep = preparation(db, app)
    prep.status = "TRACKING"
    note(db, app, "RECEIPT_RECORDED", "User-reported portal receipt recorded")
    finish_action(db, app, "APPLICATION_RECEIPT_PENDING")
    _create_notification(db, notification_type="APPLICATION_RECEIPT_RECORDED", title="Application receipt recorded",
                         message=None, severity="MEDIUM", source_type="application", source_id=app.id)
    db.commit()
    return detail(app.id, db)


@router.get("/{application_id}/letter/{format}")
def export_letter(application_id: int, format: str, db: Session = Depends(get_db)):
    from io import BytesIO

    app = application(db, application_id)
    prep = db.get(ApplicationPreparation, app.id)
    review = db.get(ApplicationReview, prep.approved_review_id) if prep and prep.approved_review_id else None
    if not review:
        raise HTTPException(409, "Approve a cover letter before exporting it")
    current = context(db, app, Draft.model_validate(prep.draft))
    if digest(current) != review.digest:
        raise HTTPException(409, "The application changed since approval")
    letter = review.snapshot["draft"]["letter"]
    if not letter:
        raise HTTPException(404, "No approved cover letter")
    out = BytesIO()
    if format == "docx":
        from docx import Document

        document = Document()
        for line in letter.splitlines():
            document.add_paragraph(line)
        document.save(out)
        media = storage.DOCX
    elif format == "pdf":
        from xml.sax.saxutils import escape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        style = getSampleStyleSheet()["BodyText"]
        parts = [Paragraph(escape(line), style) if line.strip() else Spacer(1, 8) for line in letter.splitlines()]
        SimpleDocTemplate(out).build(parts)
        media = storage.PDF
    else:
        raise HTTPException(404, "Unsupported cover letter format")
    return Response(out.getvalue(), media_type=media, headers={
        "Content-Disposition": f'attachment; filename="cover-letter.{format}"',
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


@router.post("/{application_id}/reminders")
def schedule_reminder(application_id: int, body: Reminder, db: Session = Depends(get_db)):
    app = application(db, application_id, True)
    if body.scheduled_at.utcoffset() is None or body.scheduled_at <= datetime.now(timezone.utc):
        raise HTTPException(422, "Choose a future time with a timezone")
    title = {"recruiter": "Review recruiter follow-up", "interview": "Prepare for interview",
             "assessment": "Assessment deadline", "offer": "Offer deadline",
             "confirmation": "Verify application confirmation"}[body.kind]
    event = "APPLICATION_REMINDER_" + body.kind.upper()
    if app.lead_id:
        existing = db.scalar(select(FollowUp).where(
            FollowUp.lead_id == app.lead_id, FollowUp.opportunity_id == app.opportunity_id,
            FollowUp.reason == title, FollowUp.status.in_(["PENDING", "DUE"])))
        if existing:
            raise HTTPException(409, "A reminder of this kind already exists in Follow-ups")
    note(db, app, "REMINDER_SCHEDULED", title, {"scheduled_at": body.scheduled_at.isoformat()})
    alert(db, app, event, title, body.scheduled_at)
    if app.lead_id:
        create_followup(db, lead_id=app.lead_id, opportunity_id=app.opportunity_id,
                        scheduled_for=body.scheduled_at, reason=title)
    else:
        db.commit()
    return {"scheduled_at": body.scheduled_at, "title": title,
            "location": "FOLLOW_UPS_AND_ACTION_CENTER" if app.lead_id else "ACTION_CENTER"}
