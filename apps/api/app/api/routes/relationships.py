"""Company evidence, relationship records and approval-bound delivery."""
import csv
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import re
from typing import Literal

import httpx
import dns.exception
import dns.resolver
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, EmailStr, Field, TypeAdapter, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import get_settings
from app.discovery.adapters.official_pages import COMPANIES, fetch_page, validate_page
from app.discovery.control import SourceUnavailable, controlled
from app.models.application import Application
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.company_research import CompanyResearch
from app.models.followup import FollowUp
from app.models.interaction import Interaction
from app.models.lead import Lead
from app.models.message import Message
from app.models.opportunity import Opportunity
from app.models.profile import Profile
from app.models.resume import ResumeDocument, ResumeVersion
from app.resume import service as resumes
from app.services import outreach
from app.services.notifications import _create_notification
from app.services.public_contacts import official_people_page, public_people
from app.services.recruiter_intelligence import (
    RELEVANT_ROLE, contact_blocked, contacts_with_same_destination, hash_payload,
    profile_identity, public_url, relationship_lock, relevance,
    update_outreach_review_action as review_action,
)

router = APIRouter(prefix="/relationships", tags=["relationships"])
EMAIL = TypeAdapter(EmailStr)
VERIFICATION = Literal["DISCOVERED", "NEEDS_VERIFICATION", "USER_CONFIRMED", "OUTDATED",
                       "CONFLICTING_INFORMATION", "INVALID", "ARCHIVED"]
STAGE = Literal["DISCOVERED", "RESEARCHED", "NOT_CONTACTED", "CONTACTED", "CONNECTED", "REPLIED",
                "IN_CONVERSATION", "REFERRAL_DISCUSSION", "INTERVIEW_CONNECTED", "CLOSED", "DO_NOT_CONTACT"]
OUTCOMES = {"NO_RESPONSE", "POSITIVE", "NEGATIVE", "RESUME_REQUESTED", "INFORMATION_REQUESTED",
            "REFERRAL_OFFERED", "REFERRAL_DECLINED", "INTERVIEW_INVITATION", "APPLICATION_INVITATION",
            "FREELANCE_DISCUSSION", "MEETING_SCHEDULED", "OUT_OF_OFFICE", "BOUNCED", "NOTE"}


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Evidence(Input):
    url: str = Field(max_length=1000)
    title: str = Field(min_length=1, max_length=250)
    excerpt: str = Field(min_length=1, max_length=6000)


class Research(Evidence):
    topic: Literal["overview", "products", "engineering", "hiring", "locations", "programs", "recruitment"]


class Refresh(Input):
    url: str = Field(max_length=1000)


class Contact(Evidence):
    name: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    department: str = Field(default="", max_length=100)
    location: str = Field(default="", max_length=200)
    profile_url: str | None = Field(default=None, max_length=500)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)


class ContactImport(Evidence):
    csv_text: str = Field(min_length=1, max_length=24000)


class Verification(Input):
    state: VERIFICATION
    evidence: Evidence
    attested: bool


class ContactCorrection(Contact):
    attested: bool


class RelationshipUpdate(Input):
    stage: STAGE
    notes: str = Field(default="", max_length=3000)
    tags: list[str] = Field(default_factory=list, max_length=12)
    watch: bool = False
    cooldown_days: int = Field(default=7, ge=1, le=365)
    max_followups: int = Field(default=2, ge=0, le=5)


class Association(Input):
    opportunity_id: int
    reason: str = Field(min_length=1, max_length=500)


class Compose(Input):
    opportunity_id: int | None = None
    campaign_id: int | None = None
    research_id: int | None = None
    resume_id: int | None = None
    claim_ids: list[int] = Field(default_factory=list, max_length=8)
    channel: Literal["EMAIL", "LINKEDIN"]
    kind: Literal["intro", "connection", "direct", "followup", "engineering", "research", "founder", "freelance"]
    tone: Literal["professional", "warm", "concise", "technical", "research", "startup", "formal"] = "professional"
    length: Literal["very_short", "short", "medium", "detailed"] = "short"
    motivation: str = Field(default="", max_length=750)


class Edit(Input):
    subject: str = Field(max_length=200)
    body: str = Field(min_length=1, max_length=6000)


class Decision(Input):
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    confirm: bool


class Delivery(Decision):
    mode: Literal["MANUAL", "SMTP"]


class Reconciliation(Decision):
    outcome: Literal["SENT", "NOT_SENT"]
    note: str = Field(min_length=8, max_length=500)


class ResponseLog(Input):
    message_id: int | None = None
    application_id: int | None = None
    outcome: str
    channel: Literal["EMAIL", "LINKEDIN", "OTHER"]
    summary: str = Field(min_length=1, max_length=2000)
    occurred_at: datetime | None = None


class Reminder(Input):
    message_id: int
    business_days: int = Field(default=7, ge=1, le=60)


def now():
    return datetime.now(timezone.utc)


def require(db, model, ident, lock=False):
    item = db.get(model, ident, with_for_update=lock, populate_existing=lock)
    if item is None:
        raise HTTPException(404, "Record not found")
    return item


def valid_url(url):
    if not public_url(url):
        raise HTTPException(422, "Enter a public HTTPS source URL without credentials")
    return url


def record(db, lead, kind, detail=None, message_id=None, metadata=None, occurred_at=None):
    db.add(Interaction(lead_id=lead.id, message_id=message_id, type=kind,
                       content=detail, metadata_=metadata, occurred_at=occurred_at or now()))


def notify(db, key, label, source_type, source_id):
    _create_notification(db, notification_type=key, title=label, message=None,
                         severity="LOW", source_type=source_type, source_id=source_id)


def expose(obj, *names):
    return {name: getattr(obj, name) for name in names}


def lead_view(lead):
    return expose(lead, "id", "company_id", "name", "title", "email", "linkedin_url", "location", "status", "notes") | {
        "metadata": lead.intelligence or {}
    }


def research_view(row):
    return expose(row, "id", "topic", "source_url", "source_title", "excerpt", "method", "created_at") | {
        "confidence": "OFFICIAL_LISTING" if row.method == "OFFICIAL_LISTING" else "OWNER_RECORDED",
        "verified_at": row.created_at if row.method == "OFFICIAL_LISTING" else None,
    }


@router.get("")
def companies(q: str = Query("", max_length=160), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    stmt = select(Company).where(Company.name.ilike("%" + q + "%")).order_by(Company.name).offset(offset).limit(25)
    return [expose(row, "id", "name", "industry", "website", "watch_enabled") for row in db.scalars(stmt)]


@router.get("/watch")
def watched_contacts(db: Session = Depends(get_db)):
    stmt = select(Lead).where(Lead.intelligence["watch"].as_boolean().is_(True)).order_by(Lead.name).limit(100)
    return [lead_view(lead) for lead in db.scalars(stmt)]


@router.get("/campaigns/{campaign_id}")
def campaign_outreach(campaign_id: int, db: Session = Depends(get_db)):
    campaign = require(db, Campaign, campaign_id)
    filters = (Message.campaign_id == campaign.id, Message.direction == "OUTBOUND")
    stats = dict(db.execute(select(Message.status, func.count(Message.id)).where(*filters).group_by(Message.status)).all())
    responses = dict(db.execute(select(Interaction.type, func.count(Interaction.id)).join(Message, Message.id == Interaction.message_id)
        .where(*filters, Interaction.type.startswith("RESPONSE_", autoescape=True)).group_by(Interaction.type)).all())
    return {"name": campaign.name, "target_description": campaign.target_description, "states": stats, "responses": responses,
            "upcoming_followups": db.scalar(select(func.count(FollowUp.id)).join(Message, Message.id == FollowUp.message_id)
                                            .where(*filters, FollowUp.status.in_(["PENDING", "DUE"])))}


@router.get("/companies/{company_id}")
def company_detail(company_id: int, db: Session = Depends(get_db)):
    company = require(db, Company, company_id)
    contacts = db.scalars(select(Lead).where(Lead.company_id == company_id).order_by(Lead.name).limit(100))
    jobs = db.scalars(select(Opportunity).where(Opportunity.company_id == company_id)
                      .order_by(Opportunity.last_seen_at.desc().nulls_last(), Opportunity.id.desc()).limit(50))
    sources = db.scalars(select(CompanyResearch).where(CompanyResearch.company_id == company_id)
                         .order_by(CompanyResearch.id.desc()).limit(60))
    return {"company": expose(company, "id", "name", "industry", "description", "location", "company_size",
                              "website", "careers_url", "linkedin_url", "watch_enabled"),
            "research": [research_view(row) for row in sources], "contacts": [lead_view(lead) for lead in contacts],
            "opportunities": [expose(job, "id", "title", "type", "department", "source_url", "verification_status",
                                      "deadline", "archived") for job in jobs]}


def add_research(db, company, topic, url, title, excerpt, method):
    latest = db.scalar(select(CompanyResearch).where(CompanyResearch.company_id == company.id,
                    CompanyResearch.topic == topic, CompanyResearch.source_url == url).order_by(CompanyResearch.id.desc()))
    if latest and (latest.excerpt, latest.method, latest.source_title) == (excerpt, method, title):
        return research_view(latest)
    row = CompanyResearch(company_id=company.id, topic=topic, source_url=url, source_title=title,
                          excerpt=excerpt, method=method)
    db.add(row)
    db.flush()
    notify(db, "COMPANY_RESEARCH_READY", "Company research source saved", "company_research", company.id)
    db.commit()
    return research_view(row)


@router.post("/companies/{company_id}/research")
def research(company_id: int, payload: Research, db: Session = Depends(get_db)):
    company = require(db, Company, company_id, True)
    return add_research(db, company, payload.topic, valid_url(payload.url), payload.title, payload.excerpt, "OWNER_RECORDED")


@router.post("/companies/{company_id}/refresh")
def refresh_research(company_id: int, payload: Refresh, db: Session = Depends(get_db)):
    company = require(db, Company, company_id, True)
    try:
        page = validate_page(payload.url)
    except ValueError:
        raise HTTPException(422, "Automatic refresh supports configured official internship listing hosts only") from None
    if COMPANIES[page.hostname].casefold() != company.name.casefold():
        raise HTTPException(422, "Official listing host does not match this company")
    previous = db.scalar(select(CompanyResearch).where(CompanyResearch.company_id == company.id,
        CompanyResearch.source_url == payload.url, CompanyResearch.method == "OFFICIAL_LISTING")
        .order_by(CompanyResearch.id.desc()))
    if previous and previous.created_at > now() - timedelta(hours=24):
        return research_view(previous)
    try:
        with controlled(db, "official_pages"):
            job = fetch_page(payload.url)
    except SourceUnavailable as exc:
        raise HTTPException(409, {"state": exc.state, "message": "Official research source is unavailable"}) from None
    except Exception:
        raise HTTPException(502, "The official listing could not be retrieved") from None
    company = require(db, Company, company_id, True)
    return add_research(db, company, "hiring", payload.url, job.title[:250], (job.description or job.title)[:6000], "OFFICIAL_LISTING")


def upsert_contact(db, company, payload, method):
    url = valid_url(payload.url)
    if payload.profile_url:
        valid_url(payload.profile_url)
    email = str(payload.email) if payload.email else None
    if email and not re.search(r"(?<![\w.+@-])" + re.escape(email) + r"(?![\w.+@-])", payload.excerpt, re.I):
        raise HTTPException(422, "The exact public business email must appear in the supplied evidence")
    if payload.phone and payload.phone not in payload.excerpt:
        raise HTTPException(422, "The exact public business phone must appear in the supplied evidence")
    candidates = db.scalars(select(Lead).where(Lead.company_id == company.id)).all()
    profile = profile_identity(payload.profile_url)
    lead = next((item for item in candidates if
                 (profile and profile_identity(item.linkedin_url) == profile)
                 or (email and (item.email or "").casefold() == email.casefold())
                 or item.name.casefold() == payload.name.casefold()), None)
    proposed = {"name": payload.name, "title": payload.role, "email": email,
                "linkedin_url": payload.profile_url, "location": payload.location or None}
    metadata = {"department": payload.department, "phone": payload.phone, "source_url": url,
                "source_title": payload.title, "discovery_method": method, "email_publicly_listed": bool(email),
                "verification": "NEEDS_VERIFICATION"}
    evidence = {"source": url, "title": payload.title, "candidate": proposed, "metadata": metadata}
    if lead:
        if lead.status in {"DO_NOT_CONTACT", "ARCHIVED"}:
            return lead
        if lead.intelligence and all(getattr(lead, key) == value for key, value in proposed.items()):
            if lead.intelligence.get("source_url") != url:
                record(db, lead, "CONTACT_SOURCE_OBSERVED", payload.excerpt, metadata=evidence)
            return lead
        lead.intelligence = dict(lead.intelligence or {}) | {"verification": "CONFLICTING_INFORMATION"}
        record(db, lead, "CONTACT_CONFLICT", payload.excerpt, metadata=evidence)
        return lead
    lead = Lead(company_id=company.id, source="PUBLIC_RESEARCH", status="DISCOVERED", intelligence=metadata, **proposed)
    db.add(lead)
    db.flush()
    record(db, lead, "CONTACT_DISCOVERED", payload.excerpt, metadata=evidence)
    notify(db, "CONTACT_NEEDS_VERIFICATION", "Professional contact needs verification", "relationship", lead.id)
    return lead


@router.post("/companies/{company_id}/contacts")
def add_contact(company_id: int, payload: Contact, db: Session = Depends(get_db)):
    company = require(db, Company, company_id, True)
    if not RELEVANT_ROLE.search(payload.role):
        raise HTTPException(422, "Choose a role relevant to hiring, engineering, research or leadership")
    lead = upsert_contact(db, company, payload, "OWNER_PUBLIC_SOURCE")
    db.commit()
    return lead_view(lead)


@router.put("/contacts/{lead_id}/details")
def correct_contact(lead_id: int, payload: ContactCorrection, db: Session = Depends(get_db)):
    relationship_lock(db)
    lead = require(db, Lead, lead_id, True)
    if lead.status in {"DO_NOT_CONTACT", "ARCHIVED"}:
        raise HTTPException(409, "Archived or blocked contacts cannot change their identity")
    if not payload.attested or not RELEVANT_ROLE.search(payload.role):
        raise HTTPException(422, "Review the public evidence and provide a relevant professional role")
    excerpt = payload.excerpt.casefold()
    email = str(payload.email) if payload.email else None
    if (payload.name.casefold() not in excerpt or payload.role.casefold() not in excerpt
        or (email and not listed_email(email, payload.excerpt))
        or (payload.phone and payload.phone not in payload.excerpt)):
        raise HTTPException(422, "Include the exact name, role, and any supplied business contact details in the evidence")
    url = valid_url(payload.url)
    profile = valid_url(payload.profile_url) if payload.profile_url else None
    record(db, lead, "CONTACT_CORRECTED", payload.excerpt, metadata={"source": url, "title": payload.title,
                                                                  "previous": lead_view(lead)})
    lead.name, lead.title, lead.email = payload.name, payload.role, email
    lead.linkedin_url, lead.location = profile, payload.location or None
    lead.intelligence = dict(lead.intelligence or {}) | {
        "department": payload.department, "phone": payload.phone, "source_url": url, "source_title": payload.title,
        "verification": "NEEDS_VERIFICATION", "email_publicly_listed": bool(email), "verified_email": None,
        "verified_profile": None, "verified_at": None, "verification_url": None,
    }
    db.commit()
    return lead_view(lead)


@router.post("/companies/{company_id}/discover")
def discover(company_id: int, payload: ContactImport, db: Session = Depends(get_db)):
    company = require(db, Company, company_id, True)
    try:
        reader = csv.DictReader(StringIO(payload.csv_text), strict=True)
        if not reader.fieldnames or not {"name", "role"} <= set(reader.fieldnames):
            raise ValueError("Required columns")
        rows = []
        for line in reader:
            if len(rows) == 40:
                raise ValueError("Limit")
            rows.append(Contact(**payload.model_dump(exclude={"csv_text"}), name=line["name"], role=line["role"],
                department=line.get("department") or "", location=line.get("location") or "",
                profile_url=line.get("profile_url") or None, email=line.get("email") or None, phone=line.get("phone") or None))
    except (ValueError, csv.Error, TypeError):
        raise HTTPException(422, "CSV needs name and role columns and at most 40 valid rows") from None
    selected = [upsert_contact(db, company, row, "OWNER_PUBLIC_CSV") for row in rows if RELEVANT_ROLE.search(row.role)]
    db.commit()
    return {"contacts": list({item.id: lead_view(item) for item in selected}.values()),
            "ignored_unrelated": len(rows) - len(selected)}


@router.post("/companies/{company_id}/discover-official")
def discover_official(company_id: int, payload: Refresh, db: Session = Depends(get_db)):
    company = require(db, Company, company_id)
    try:
        page = official_people_page(valid_url(payload.url), company.name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    try:
        with controlled(db, "official_pages"):
            people = public_people(payload.url)
    except SourceUnavailable as exc:
        state = "AUTHORIZATION_REQUIRED" if exc.state == "AUTHENTICATION_REQUIRED" else exc.state
        raise HTTPException(409, f"{state}: Official contact source is unavailable") from None
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "The approved company source could not be read") from None
    company = require(db, Company, company_id, True)
    contacts = []
    for person in people:
        name, role = person.get("name"), person.get("jobTitle")
        if not isinstance(name, str) or not isinstance(role, str) or not RELEVANT_ROLE.search(role):
            continue
        affiliation = person.get("worksFor")
        affiliation = affiliation.get("name") if isinstance(affiliation, dict) else affiliation
        if not isinstance(affiliation, str) or affiliation.casefold() != company.name.casefold():
            continue
        profiles = person.get("sameAs", [])
        profiles = [profiles] if isinstance(profiles, str) else profiles
        profile = next((value for value in profiles if isinstance(value, str) and linkedin_profile(value)), None) if isinstance(profiles, list) else None
        email = person.get("email")
        email = email.removeprefix("mailto:") if isinstance(email, str) else None
        if email and email.rpartition("@")[2].casefold() != page.hostname.removeprefix("www."):
            email = None
        observation = json.dumps({"name": name, "role": role, "worksFor": affiliation, "profile": profile, "email": email},
                                 ensure_ascii=False)
        try:
            entry = Contact(name=name, role=role, url=payload.url, title=f"{company.name} public directory",
                            excerpt=observation, profile_url=profile, email=email)
        except ValidationError:
            continue
        lead = upsert_contact(db, company, entry, "OFFICIAL_PERSON_SCHEMA")
        metadata = lead.intelligence or {}
        if metadata.get("discovery_method") == "OFFICIAL_PERSON_SCHEMA" and metadata.get("verification") == "NEEDS_VERIFICATION":
            lead.intelligence = metadata | {
                "verification": "SOURCE_VERIFIED", "verified_at": now().isoformat(), "verification_url": payload.url,
                "verified_email": lead.email, "verified_profile": profile, "email_domain_syntax": "VALID" if lead.email else "UNKNOWN",
                "email_mx": "NOT_CHECKED", "mailbox_deliverability": "NOT_CHECKED",
            }
            record(db, lead, "CONTACT_VERIFICATION", observation, metadata={"source": payload.url, "state": "SOURCE_VERIFIED"})
        contacts.append(lead)
    db.commit()
    return {"contacts": list({lead.id: lead_view(lead) for lead in contacts}.values()), "records_parsed": len(people)}


@router.get("/contacts/{lead_id}")
def contact_detail(lead_id: int, db: Session = Depends(get_db)):
    lead = require(db, Lead, lead_id)
    events = db.scalars(select(Interaction).where(Interaction.lead_id == lead.id)
                         .order_by(Interaction.occurred_at.desc(), Interaction.id.desc()).limit(100)).all()
    messages = db.scalars(select(Message).where(Message.lead_id == lead.id).order_by(Message.id.desc()).limit(50))
    reminders = db.scalars(select(FollowUp).where(FollowUp.lead_id == lead.id).order_by(FollowUp.scheduled_for.desc()).limit(30))
    applications = db.scalars(select(Application).where(Application.lead_id == lead.id).order_by(Application.id.desc()).limit(40))
    an_ids = {event.metadata_["opportunity_id"] for event in events if event.type == "OPPORTUNITY_ASSOCIATION"}
    opportunities = db.scalars(select(Opportunity).where(Opportunity.id.in_(an_ids), Opportunity.company_id == lead.company_id))
    return {"contact": lead_view(lead), "blocked": contact_blocked(db, lead),
            "events": [expose(event, "id", "type", "occurred_at", "content", "message_id") | {"metadata": event.metadata_} for event in events],
            "messages": [expose(message, "id", "subject", "status", "channel", "sent_at", "opportunity_id", "campaign_id")
                         | {"managed": bool((message.review_packet or {}).get("managed"))} for message in messages],
            "reminders": [expose(item, "id", "status", "scheduled_for", "reason") for item in reminders],
            "applications": [expose(item, "id", "opportunity_id", "status") for item in applications],
            "opportunities": [expose(item, "id", "title") for item in opportunities]}


def cancel_followups(db, lead_id):
    for item in db.scalars(select(FollowUp).where(FollowUp.lead_id == lead_id,
                            FollowUp.status.not_in(["COMPLETED", "CANCELLED"])).with_for_update()):
        item.status = "CANCELLED"


def listed_email(email, excerpt):
    return bool(email and re.search(r"(?<![\w.+@-])" + re.escape(email) + r"(?![\w.+@-])", excerpt, re.I))


@router.put("/contacts/{lead_id}/relationship")
def update_relationship(lead_id: int, payload: RelationshipUpdate, db: Session = Depends(get_db)):
    relationship_lock(db)
    lead = require(db, Lead, lead_id, True)
    if any(not tag or len(tag) > 50 for tag in payload.tags):
        raise HTTPException(422, "Tags must have 1–50 characters")
    if lead.status != payload.stage:
        record(db, lead, "RELATIONSHIP_STAGE", metadata={"from": lead.status, "to": payload.stage})
    lead.status = payload.stage
    lead.notes = payload.notes
    lead.intelligence = dict(lead.intelligence or {}) | payload.model_dump(exclude={"notes", "stage"})
    if payload.stage in {"DO_NOT_CONTACT", "CLOSED", "REPLIED"}:
        cancel_followups(db, lead.id)
    db.commit()
    return lead_view(lead)


@router.post("/contacts/{lead_id}/verify")
def verify(lead_id: int, payload: Verification, db: Session = Depends(get_db)):
    lead = require(db, Lead, lead_id, True)
    if not payload.attested:
        raise HTTPException(422, "Attest that you reviewed this evidence")
    url = valid_url(payload.evidence.url)
    previous = lead.intelligence or {}
    listed = listed_email(lead.email, payload.evidence.excerpt)
    try:
        syntax_valid = bool(lead.email and EMAIL.validate_python(lead.email))
    except ValidationError:
        syntax_valid = False
    if payload.state == "USER_CONFIRMED" and not (
        lead.name.casefold() in payload.evidence.excerpt.casefold()
        and lead.title and lead.title.casefold() in payload.evidence.excerpt.casefold()
    ):
        raise HTTPException(422, "Include the exact contact name and role in the reviewed excerpt")
    lead.intelligence = previous | {"verification": payload.state, "verified_at": now().isoformat(),
        "verification_url": url, "email_publicly_listed": listed,
        "email_domain_syntax": ("VALID" if syntax_valid else "INVALID") if lead.email else "UNKNOWN",
        "verified_email": lead.email if listed and syntax_valid else None,
        "verified_profile": linkedin_profile(lead.linkedin_url) if lead.linkedin_url else None,
        "email_mx": "NOT_CHECKED", "mailbox_deliverability": "NOT_CHECKED"}
    if payload.state == "ARCHIVED":
        if lead.status != "DO_NOT_CONTACT":
            lead.status = "ARCHIVED"
        cancel_followups(db, lead.id)
    record(db, lead, "CONTACT_VERIFICATION", payload.evidence.excerpt,
           metadata={"source": url, "title": payload.evidence.title, "from": previous.get("verification"), "state": payload.state})
    db.commit()
    return lead_view(lead)


@router.post("/contacts/{lead_id}/mx")
def check_mail_exchange(lead_id: int, db: Session = Depends(get_db)):
    lead = require(db, Lead, lead_id, True)
    email = recipient(lead, "EMAIL")
    if not email:
        raise HTTPException(409, "Review the business address before checking its domain")
    metadata = lead.intelligence
    checked_at = metadata.get("mx_checked_at")
    if metadata.get("mx_email") == email and checked_at and datetime.fromisoformat(checked_at) > now() - timedelta(days=1):
        return lead_view(lead)
    domain = email.rpartition("@")[2].encode("idna").decode() + "."
    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=4, search=False)
        state = "AVAILABLE" if any(item.exchange.to_text() != "." for item in answers) else "NULL_MX"
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        state = "NO_MX_RECORDS"
    except dns.exception.DNSException:
        state = "LOOKUP_UNAVAILABLE"
    lead.intelligence = metadata | {"email_mx": state, "mx_email": email, "mx_checked_at": now().isoformat()}
    record(db, lead, "EMAIL_MX_CHECKED", metadata={"state": state, "domain": domain})
    db.commit()
    return lead_view(lead)


@router.post("/contacts/{lead_id}/associate")
def associate(lead_id: int, payload: Association, db: Session = Depends(get_db)):
    lead = require(db, Lead, lead_id, True)
    opportunity = require(db, Opportunity, payload.opportunity_id)
    if opportunity.company_id != lead.company_id:
        raise HTTPException(422, "The contact and opportunity must share a company")
    events = db.scalars(select(Interaction).where(Interaction.lead_id == lead.id, Interaction.type == "OPPORTUNITY_ASSOCIATION"))
    if not any((event.metadata_ or {}).get("opportunity_id") == opportunity.id for event in events):
        record(db, lead, "OPPORTUNITY_ASSOCIATION", payload.reason, metadata={"opportunity_id": opportunity.id})
        db.commit()
    return {"linked": True}


@router.get("/opportunities/{opportunity_id}/contacts")
def recommend(opportunity_id: int, db: Session = Depends(get_db)):
    opportunity = require(db, Opportunity, opportunity_id)
    contacts = db.scalars(select(Lead).where(Lead.company_id == opportunity.company_id).limit(200)).all()
    links = db.scalars(select(Interaction).where(Interaction.lead_id.in_([row.id for row in contacts]),
                      Interaction.type == "OPPORTUNITY_ASSOCIATION"))
    linked = {row.lead_id for row in links if (row.metadata_ or {}).get("opportunity_id") == opportunity.id}
    ranked = [lead_view(lead) | relevance(lead, opportunity, lead.id in linked) for lead in contacts if not contact_blocked(db, lead)]
    return sorted(ranked, key=lambda row: (-row["score"], row["id"]))[:30]


@router.get("/evidence")
def available_evidence(db: Session = Depends(get_db)):
    owner_id = db.scalar(select(Profile.id).order_by(Profile.id).limit(1))
    if owner_id is None:
        return []
    stmt = select(ResumeVersion).join(ResumeDocument, ResumeVersion.document_id == ResumeDocument.id).where(
        ResumeDocument.profile_id == owner_id, ResumeVersion.status == "APPROVED",
        or_(ResumeDocument.expires_at.is_(None), ResumeDocument.expires_at > now()),
    ).order_by(ResumeVersion.id.desc()).limit(30)
    return [{"id": version.id, "label": version.label,
             "items": [{"id": item["claim_id"], "text": item["text"]} for item in version.items
                       if usable_item(item)]} for version in db.scalars(stmt)]


def usable_item(item):
    return (item.get("included", True) and item.get("category") in
            {"skills", "projects", "experience", "education", "research", "achievements"}
            and not re.search(r"@|https?://|\+?\d[\d ()-]{8,}\d", item.get("text", "")))


def selected_evidence(db, resume_id, claim_ids, opportunity_id):
    if not claim_ids:
        return []
    if not resume_id:
        raise HTTPException(422, "Select an approved résumé for the selected claims")
    version = resumes.version(db, resume_id)
    if version.status != "APPROVED" or version.opportunity_id not in {None, opportunity_id}:
        raise HTTPException(409, "Choose a compatible approved résumé")
    try:
        resumes.check_evidence(db, version)
    except ValueError:
        raise HTTPException(409, "Selected résumé evidence changed or was revoked") from None
    items = {item["claim_id"]: item["text"] for item in version.items if usable_item(item)}
    if set(claim_ids) - items.keys():
        raise HTTPException(422, "One or more selected claims are unavailable")
    return [{"claim_id": ident, "text": items[ident]} for ident in dict.fromkeys(claim_ids)]


def get_message(db, message_id, lock=False):
    preliminary = require(db, Message, message_id)
    lead = require(db, Lead, preliminary.lead_id, lock)
    message = require(db, Message, message_id, lock)
    if not (message.review_packet or {}).get("managed"):
        raise HTTPException(404, "Relationship draft not found")
    return message, lead


def enforce_contact(db, lead):
    if contact_blocked(db, lead) or (lead.intelligence or {}).get("verification") in {"INVALID", "ARCHIVED", "CONFLICTING_INFORMATION", "OUTDATED"}:
        raise HTTPException(409, "This contact is unavailable for outreach")


def linkedin_profile(value):
    identity = profile_identity(value)
    return public_url(value) if re.fullmatch(r"(?:[a-z]{2}\.)?linkedin\.com/in/[\w%.-]+", identity, re.I) else None


def recipient(lead, channel):
    metadata = lead.intelligence or {}
    if metadata.get("verification") not in {"USER_CONFIRMED", "SOURCE_VERIFIED"}:
        return None
    if channel == "EMAIL":
        return lead.email if lead.email == metadata.get("verified_email") else None
    profile = linkedin_profile(lead.linkedin_url)
    return profile if profile == metadata.get("verified_profile") else None


@router.post("/contacts/{lead_id}/drafts")
def compose(lead_id: int, payload: Compose, db: Session = Depends(get_db)):
    lead = require(db, Lead, lead_id, True)
    enforce_contact(db, lead)
    opportunity = require(db, Opportunity, payload.opportunity_id) if payload.opportunity_id else None
    if opportunity and opportunity.company_id != lead.company_id:
        raise HTTPException(422, "Contact and opportunity must share a company")
    if payload.campaign_id:
        require(db, Campaign, payload.campaign_id)
    if payload.kind == "connection" and payload.channel != "LINKEDIN":
        raise HTTPException(422, "Connection notes use the LinkedIn channel")
    source = require(db, CompanyResearch, payload.research_id) if payload.research_id else None
    if source and source.company_id != lead.company_id:
        raise HTTPException(422, "Research source belongs to another company")
    evidence = selected_evidence(db, payload.resume_id, payload.claim_ids, payload.opportunity_id)
    company = require(db, Company, lead.company_id)
    role = opportunity.title if opportunity else "internship opportunities"
    previous = db.scalar(select(Message).where(Message.lead_id == lead.id, Message.status == "SENT",
        Message.opportunity_id == payload.opportunity_id).order_by(Message.sent_at.desc().nulls_last()))
    if payload.kind == "followup" and (not previous or not previous.sent_at or has_reply(db, previous)
                                       or lead.status == "CLOSED"):
        raise HTTPException(409, "Follow-up requires prior outreach and an open relationship without a response")
    request = {"intro": "Would you be the right person to ask about the application process?",
        "connection": "May I connect with you?",
        "direct": "Could you point me to the right application channel?",
        "followup": "I wanted to follow up on my earlier message. Is there a better contact for this question?",
        "engineering": "Could you share what technical experience the team values for this role?",
        "research": "Would it be appropriate to ask about research internship openings with your team?",
        "founder": "Would you be open to a brief conversation about the role?",
        "freelance": "Would you be open to discussing the deliverables and scope?"}[payload.kind]
    opening = f"Dear {lead.name}," if payload.tone in {"formal", "professional"} else f"Hi {lead.name},"
    parts = [opening, f"I’m interested in {role} at {company.name}."]
    if payload.motivation:
        parts.append(payload.motivation)
    if source and payload.length in {"medium", "detailed"}:
        parts.append(f"I saw this in {source.source_title}: “{source.excerpt[:260]}”")
    limit = {"very_short": 0, "short": 1, "medium": 2, "detailed": 4}[payload.length]
    evidence = evidence[:limit]
    parts.extend(item["text"] for item in evidence)
    parts.append(request)
    if payload.channel == "EMAIL":
        parts.append("Thank you for your time.")
    body = "\n\n".join(parts)
    if payload.kind == "connection" and len(body) > 200:
        body = f"{opening} I’m interested in opportunities at {company.name}. May I connect?"
        evidence = []
        if len(body) > 200:
            body = "Hi, I’m interested in learning about your team. May I connect?"
    if payload.kind == "followup" and previous and previous.sent_at:
        body = body.replace("my earlier message", f"my message on {previous.sent_at.date().isoformat()}")
    packet = {"managed": True, "kind": payload.kind, "resume_id": payload.resume_id,
              "claim_ids": [item["claim_id"] for item in evidence], "research_id": source.id if source and f"I saw this in {source.source_title}:" in body else None}
    existing = db.scalar(select(Message).where(Message.lead_id == lead.id, Message.opportunity_id == payload.opportunity_id,
        Message.channel == payload.channel, Message.direction == "OUTBOUND", Message.body == body,
        Message.status.not_in(["REJECTED", "CANCELLED"])))
    if existing:
        raise HTTPException(409, "This outreach already exists for the contact and opportunity")
    message = Message(lead_id=lead.id, opportunity_id=payload.opportunity_id, campaign_id=payload.campaign_id,
                      channel=payload.channel, direction="OUTBOUND", subject=f"{role} at {company.name}"[:200],
                      body=body, status="DRAFT", review_packet=packet)
    db.add(message)
    db.flush()
    record(db, lead, "OUTREACH_DRAFT_CREATED", message_id=message.id)
    review_action(db, message, "Review outreach draft")
    notify(db, "RELATIONSHIP_DRAFT_READY", "Outreach draft is available to review", "relationship_message", message.id)
    db.commit()
    return {"id": message.id}


def authorized_snapshot(db, message, lead):
    enforce_contact(db, lead)
    packet = message.review_packet
    destination = recipient(lead, message.channel)
    if not destination or (message.channel == "EMAIL" and not message.subject):
        raise HTTPException(409, "A verified destination and any required subject must be available")
    evidence = selected_evidence(db, packet.get("resume_id"), packet.get("claim_ids", []), message.opportunity_id)
    if any(item["text"] not in message.body for item in evidence):
        raise HTTPException(409, "Edit the draft to refresh its evidence")
    research = db.get(CompanyResearch, packet["research_id"]) if packet.get("research_id") else None
    if packet.get("research_id") and not research:
        raise HTTPException(409, "The research source is no longer available")
    verification = lead.intelligence or {}
    return {
        "lead_id": lead.id, "recipient_name": lead.name, "destination": destination,
        "subject": message.subject, "body": message.body, "channel": message.channel,
        "opportunity_id": message.opportunity_id, "campaign_id": message.campaign_id,
        "attachments": [], "evidence": evidence, "resume_id": packet.get("resume_id"),
        "verification": {key: verification.get(key) for key in ("verification", "verified_at", "verification_url")},
        "research": {"id": research.id, "url": research.source_url, "title": research.source_title,
                     "excerpt": research.excerpt[:260]} if research else None,
    }


def message_view(db, message, lead):
    packet = message.review_packet
    issue = None
    snapshot = None
    try:
        snapshot = authorized_snapshot(db, message, lead)
    except HTTPException as exc:
        issue = exc.detail
    digest = hash_payload(snapshot) if snapshot else None
    settings = get_settings()
    return expose(message, "id", "lead_id", "channel", "subject", "body", "status", "sent_at", "opportunity_id", "campaign_id") | {
        "contact": lead_view(lead), "review": snapshot, "digest": digest, "issue": issue,
        "approval_current": bool(digest and digest == packet.get("approved_digest")),
        "approved_at": packet.get("approved_at"), "approved_digest": packet.get("approved_digest"),
        "handoff_at": packet.get("handoff_at"),
        "smtp_available": bool(settings.email_host and settings.email_from_address and settings.email_use_tls),
    }


@router.get("/messages/{message_id}")
def view_message(message_id: int, db: Session = Depends(get_db)):
    message, lead = get_message(db, message_id)
    return message_view(db, message, lead)


@router.post("/messages/{message_id}/adopt")
def adopt_message(message_id: int, db: Session = Depends(get_db)):
    draft = require(db, Message, message_id)
    lead = require(db, Lead, draft.lead_id, True)
    draft = require(db, Message, message_id, True)
    enforce_contact(db, lead)
    if draft.direction != "OUTBOUND" or draft.status not in {"DRAFT", "PENDING_APPROVAL", "APPROVED", "READY_TO_SEND"}:
        raise HTTPException(409, "Choose an unsent outbound draft")
    if not (draft.review_packet or {}).get("managed"):
        draft.status = "DRAFT"
        draft.review_packet = {"managed": True, "kind": "intro"}
        record(db, lead, "OUTREACH_REVIEW_RESTARTED", message_id=draft.id)
        review_action(db, draft, "Review outreach draft")
        db.commit()
    return message_view(db, draft, lead)


@router.put("/messages/{message_id}")
def edit_message(message_id: int, payload: Edit, db: Session = Depends(get_db)):
    message, lead = get_message(db, message_id, True)
    packet = message.review_packet
    if message.status not in {"DRAFT", "PENDING_APPROVAL", "APPROVED", "READY_TO_SEND"} or packet.get("handoff_at"):
        raise HTTPException(409, "Create a separate draft after delivery or handoff")
    if packet.get("kind") == "connection" and len(payload.body) > 200:
        raise HTTPException(422, "Connection notes must be within 200 characters")
    if re.search(r"[\r\n]", payload.subject):
        raise HTTPException(422, "Subject must be one line")
    if (message.subject, message.body) != (payload.subject, payload.body):
        try:
            claims = selected_evidence(db, packet.get("resume_id"), packet.get("claim_ids", []), message.opportunity_id)
        except HTTPException as exc:
            raise HTTPException(
                409, "The approved résumé evidence is unavailable. Create a new draft with current evidence."
            ) from exc
        source = db.get(CompanyResearch, packet["research_id"]) if packet.get("research_id") else None
        message.review_packet = {
            "managed": True, "kind": packet["kind"], "resume_id": packet.get("resume_id"),
            "claim_ids": [item["claim_id"] for item in claims if item["text"] in payload.body],
            "research_id": source.id if source and source.excerpt[:260] in payload.body else None,
        }
        message.subject, message.body, message.status = payload.subject, payload.body, "DRAFT"
        record(db, lead, "OUTREACH_DRAFT_EDITED", message_id=message.id)
        review_action(db, message, "Review outreach draft")
        db.commit()
    return message_view(db, message, lead)


def confirm_snapshot(db, message, lead, payload):
    if not payload.confirm:
        raise HTTPException(422, "Explicit confirmation is required")
    snapshot = authorized_snapshot(db, message, lead)
    if payload.digest != hash_payload(snapshot):
        raise HTTPException(409, "The exact message, destination or evidence changed. Review it again.")
    return snapshot


@router.post("/messages/{message_id}/decision/{step}")
def decision(message_id: int, step: Literal["submit", "approve", "ready", "reject"], payload: Decision,
             db: Session = Depends(get_db)):
    message, lead = get_message(db, message_id, True)
    packet = dict(message.review_packet)
    expected, target = {
        "submit": ("DRAFT", "PENDING_APPROVAL"), "approve": ("PENDING_APPROVAL", "APPROVED"),
        "ready": ("APPROVED", "READY_TO_SEND"), "reject": ("PENDING_APPROVAL", "REJECTED"),
    }[step]
    if message.status != expected:
        raise HTTPException(409, "The draft is not at the required review step")
    snapshot = confirm_snapshot(db, message, lead, payload)
    if step == "ready" and packet.get("approved_digest") != payload.digest:
        raise HTTPException(409, "Review and approve the current destination and content again")
    if step == "approve":
        packet |= {"approved_digest": payload.digest, "approved_at": now().isoformat(), "approval": snapshot}
    message.review_packet = packet
    message.status = target
    record(db, lead, f"OUTREACH_{target}", message_id=message.id,
           metadata={"digest": payload.digest, "snapshot": snapshot} if step == "approve" else None)
    if step in {"submit", "ready"}:
        label = "Outreach draft requires review" if step == "submit" else "Approved outreach is ready for delivery"
        notify(db, f"RELATIONSHIP_{target}", label, "relationship_message", message.id)
        review_action(db, message, label)
    else:
        review_action(db, message)
    db.commit()
    return message_view(db, message, lead)


def guard_delivery(db, message, lead, payload):
    if message.status != "READY_TO_SEND" or message.review_packet.get("approved_digest") != payload.digest:
        raise HTTPException(409, "The current message must be approved and ready")
    return confirm_snapshot(db, message, lead, payload)


def check_contact_cooldown(db, message, lead):
    days = (lead.intelligence or {}).get("cooldown_days", 7)
    cutoff = now() - timedelta(days=days)
    identities = [lead.id, *(other.id for other in contacts_with_same_destination(db, lead))]
    prior = db.scalar(select(Message.id).where(
        Message.lead_id.in_(identities), Message.id != message.id, Message.direction == "OUTBOUND",
        or_(Message.status.in_(["DELIVERY_STARTED", "DELIVERY_UNKNOWN"]),
            (Message.status == "READY_TO_SEND") & Message.review_packet["handoff_at"].as_string().is_not(None),
            (Message.status == "SENT") & ((Message.sent_at >= cutoff) | (Message.body == message.body))),
    ).limit(1))
    if prior:
        raise HTTPException(409, "Recent, duplicate, or unresolved outreach blocks delivery")


def check_delivery_limit(db, message):
    since = now() - timedelta(days=1)
    active = db.scalar(select(func.count(Message.id)).where(
        Message.id != message.id, Message.direction == "OUTBOUND", Message.review_packet["managed"].as_boolean().is_(True),
        or_((Message.status == "SENT") & (Message.sent_at >= since),
            (Message.status.in_(["DELIVERY_STARTED", "DELIVERY_UNKNOWN"])) &
            (Message.review_packet["attempt_at"].as_string() >= since.isoformat()),
            (Message.status == "READY_TO_SEND") &
            (Message.review_packet["handoff_at"].as_string() >= since.isoformat())),
    ))
    if active >= get_settings().relationship_daily_send_limit:
        raise HTTPException(409, "The configured 24-hour outreach limit has been reached")


def mark_sent(db, message, lead, mode):
    message.status = "SENT"
    message.sent_at = now()
    if lead.status in {"DISCOVERED", "RESEARCHED", "NOT_CONTACTED", "NEW"}:
        lead.status = "CONTACTED"
    record(db, lead, "OUTREACH_SENT", message_id=message.id, metadata={"mode": mode})
    review_action(db, message)


@router.post("/messages/{message_id}/delivery")
def deliver(message_id: int, payload: Delivery, db: Session = Depends(get_db)):
    relationship_lock(db)
    message, lead = get_message(db, message_id, True)
    snapshot = guard_delivery(db, message, lead, payload)
    packet = dict(message.review_packet)
    if payload.mode == "MANUAL" and packet.get("handoff_at"):
        return message_view(db, message, lead)
    check_contact_cooldown(db, message, lead)
    check_delivery_limit(db, message)
    if payload.mode == "MANUAL":
        message.review_packet = packet | {"handoff_at": now().isoformat()}
        record(db, lead, "MANUAL_HANDOFF", message_id=message.id, metadata={"digest": payload.digest})
        db.commit()
        return message_view(db, message, lead)
    if message.channel != "EMAIL" or packet.get("handoff_at"):
        raise HTTPException(409, "SMTP is available only for email before any manual handoff")
    settings = get_settings()
    provider = outreach._get_email_provider() if settings.email_use_tls and settings.email_from_address else None
    if provider is None:
        raise HTTPException(503, "TLS SMTP delivery is not configured")
    message.status = "DELIVERY_STARTED"
    message.review_packet = packet | {"attempt_at": now().isoformat()}
    record(db, lead, "SMTP_DELIVERY_STARTED", message_id=message.id)
    db.commit()

    relationship_lock(db)
    message, lead = get_message(db, message_id, True)
    if message.status != "DELIVERY_STARTED" or message.review_packet.get("approved_digest") != payload.digest:
        raise HTTPException(409, "This delivery claim is no longer active")
    try:
        confirm_snapshot(db, message, lead, payload)
        check_contact_cooldown(db, message, lead)
    except HTTPException:
        message.status = "DRAFT"
        message.review_packet = {key: value for key, value in packet.items() if key not in {"approval", "approved_at", "approved_digest"}}
        record(db, lead, "SMTP_DELIVERY_CANCELLED", message_id=message.id)
        db.commit()
        raise
    try:
        result = provider.send_email(to_address=snapshot["destination"], subject=snapshot["subject"], body=snapshot["body"])
    except Exception:
        result = None
    if result and result.success:
        mark_sent(db, message, lead, "SMTP")
    else:
        message.status = "DELIVERY_UNKNOWN"
        record(db, lead, "SMTP_DELIVERY_UNKNOWN", message_id=message.id)
        notify(db, "RELATIONSHIP_DELIVERY_UNKNOWN", "Check the provider for this message before contacting again",
               "relationship_message", message.id)
        review_action(db, message, "Resolve uncertain outreach delivery")
    db.commit()
    return message_view(db, message, lead)


@router.post("/messages/{message_id}/reconcile")
def reconcile(message_id: int, payload: Reconciliation, db: Session = Depends(get_db)):
    relationship_lock(db)
    message, lead = get_message(db, message_id, True)
    packet = message.review_packet
    eligible = message.status in {"DELIVERY_STARTED", "DELIVERY_UNKNOWN"} or (
        message.status == "READY_TO_SEND" and packet.get("handoff_at")
    )
    if not eligible or not payload.confirm or payload.digest != packet.get("approved_digest"):
        raise HTTPException(409, "Reconciliation requires the original approval and an explicit owner confirmation")
    if message.status == "DELIVERY_STARTED":
        attempt_at = datetime.fromisoformat(packet["attempt_at"])
        if attempt_at > now() - timedelta(minutes=15):
            raise HTTPException(409, "The delivery attempt may still be active. Recheck later.")
    if payload.outcome == "SENT":
        mark_sent(db, message, lead, "OWNER_RECONCILED")
    else:
        message.status = "CANCELLED"
        review_action(db, message)
    record(db, lead, "DELIVERY_RECONCILED", payload.note, message_id=message.id, metadata={"outcome": payload.outcome})
    db.commit()
    return message_view(db, message, lead)


@router.post("/messages/{message_id}/manual-sent")
def manual_sent(message_id: int, payload: Decision, db: Session = Depends(get_db)):
    relationship_lock(db)
    message, lead = get_message(db, message_id, True)
    if not message.review_packet.get("handoff_at"):
        raise HTTPException(409, "Start the manual handoff before recording a send")
    guard_delivery(db, message, lead, payload)
    check_contact_cooldown(db, message, lead)
    mark_sent(db, message, lead, "OWNER_RECORDED")
    db.commit()
    return message_view(db, message, lead)


@router.post("/contacts/{lead_id}/responses")
def log_response(lead_id: int, payload: ResponseLog, db: Session = Depends(get_db)):
    lead = require(db, Lead, lead_id, True)
    if payload.outcome not in OUTCOMES:
        raise HTTPException(422, "Select a supported response outcome")
    message = require(db, Message, payload.message_id) if payload.message_id else None
    if message and (message.lead_id != lead.id or message.status != "SENT" or message.channel != payload.channel):
        raise HTTPException(422, "Select a sent message for this contact and channel")
    occurred = payload.occurred_at or now()
    if occurred.tzinfo is None or occurred > now() + timedelta(minutes=5):
        raise HTTPException(422, "Choose a past date and time with a timezone")
    application = require(db, Application, payload.application_id) if payload.application_id else None
    if application and (application.lead_id != lead.id or
        (message and message.opportunity_id and message.opportunity_id != application.opportunity_id)):
        raise HTTPException(422, "Select an application linked to this contact and opportunity")
    next_action = {
        "POSITIVE": "Review the reply and decide whether to continue the conversation.",
        "RESUME_REQUESTED": "Review the requested résumé version before sharing it.",
        "INTERVIEW_INVITATION": "Review the invitation and record the interview in Applications.",
        "BOUNCED": "Verify the public business address before any further email.",
        "NEGATIVE": "Close outreach and cancel pending reminders.",
        "OUT_OF_OFFICE": "Wait for the recipient’s stated return before planning a follow-up.",
        "INFORMATION_REQUESTED": "Review the request before preparing a response.",
        "APPLICATION_INVITATION": "Review the official opening in the Applications workspace.",
    }.get(payload.outcome)
    record(db, lead, "RESPONSE_" + payload.outcome, payload.summary, payload.message_id,
           {"channel": payload.channel, "campaign_id": message.campaign_id if message else None,
            "opportunity_id": message.opportunity_id if message and message.opportunity_id else
                              application.opportunity_id if application else None,
            "application_id": application.id if application else None, "next_action": next_action}, occurred)
    if payload.outcome not in {"NOTE", "NO_RESPONSE"}:
        cancel_followups(db, lead.id)
        if lead.status not in {"DO_NOT_CONTACT", "ARCHIVED", "CLOSED"}:
            stage = {"NEGATIVE": "CLOSED", "BOUNCED": lead.status, "OUT_OF_OFFICE": lead.status,
                     "REFERRAL_OFFERED": "REFERRAL_DISCUSSION", "INTERVIEW_INVITATION": "INTERVIEW_CONNECTED"}
            lead.status = stage.get(payload.outcome, "REPLIED")
        if payload.outcome == "BOUNCED":
            lead.intelligence = dict(lead.intelligence or {}) | {"verification": "NEEDS_VERIFICATION",
                                                                "mailbox_deliverability": "BOUNCED"}
        notify(db, "RELATIONSHIP_RESPONSE_" + payload.outcome, "Relationship response recorded", "relationship", lead.id)
    db.commit()
    return contact_detail(lead_id, db)


def has_reply(db, message):
    return db.scalar(select(Interaction.id).where(
        Interaction.lead_id == message.lead_id, Interaction.type.like("RESPONSE_%"),
        Interaction.type.not_in(["RESPONSE_NOTE", "RESPONSE_NO_RESPONSE"]),
        Interaction.occurred_at >= message.sent_at,
    ).limit(1)) is not None


@router.post("/contacts/{lead_id}/followups")
def schedule_reminder(lead_id: int, payload: Reminder, db: Session = Depends(get_db)):
    lead = require(db, Lead, lead_id, True)
    enforce_contact(db, lead)
    message = require(db, Message, payload.message_id)
    if message.lead_id != lead.id or message.status != "SENT" or not message.sent_at:
        raise HTTPException(422, "Select a delivered message for this contact")
    if lead.status == "CLOSED" or has_reply(db, message):
        raise HTTPException(409, "The relationship is closed or a response has been recorded")
    reminders = db.scalars(select(FollowUp).where(FollowUp.lead_id == lead.id,
                          FollowUp.opportunity_id == message.opportunity_id)).all()
    if any(row.status not in {"CANCELLED", "COMPLETED"} for row in reminders):
        raise HTTPException(409, "An active reminder already exists")
    if sum(row.status != "CANCELLED" for row in reminders) >= (lead.intelligence or {}).get("max_followups", 2):
        raise HTTPException(409, "The configured follow-up limit has been reached")
    due = max(now(), message.sent_at)
    remaining = max(payload.business_days, (lead.intelligence or {}).get("cooldown_days", 7))
    while remaining:
        due += timedelta(days=1)
        if due.weekday() < 5:
            remaining -= 1
    item = FollowUp(lead_id=lead.id, opportunity_id=message.opportunity_id, message_id=message.id,
                    scheduled_for=due, reason="Review whether a personal follow-up is appropriate")
    db.add(item)
    db.flush()
    record(db, lead, "FOLLOWUP_SCHEDULED", message_id=message.id, metadata={"followup_id": item.id})
    db.commit()
    return expose(item, "id", "status", "scheduled_for", "reason")
