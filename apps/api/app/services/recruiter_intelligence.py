"""Evidence and delivery rules shared by existing CRM and Phase 5."""
from hashlib import sha256
from datetime import datetime, timezone
from ipaddress import ip_address
import json
import re
from urllib.parse import unquote, urlsplit

from sqlalchemy import func, or_, select, text

from app.models.application import Action
from app.models.lead import Lead


def update_outreach_review_action(db, message, title=None):
    action = db.scalar(select(Action).where(
        Action.entity_type == "relationship_message", Action.entity_id == message.id,
        Action.action_type == "REVIEW_OUTREACH",
    ).order_by(Action.id.desc()).limit(1).with_for_update())
    if title:
        if action is None:
            db.add(Action(action_type="REVIEW_OUTREACH", priority="P2", entity_type="relationship_message",
                          entity_id=message.id, title=title, source="relationships", status="OPEN"))
        else:
            action.title = title
            if action.status not in {"OPEN", "IN_PROGRESS"}:
                action.status, action.completed_at = "OPEN", None
    elif action and action.status in {"OPEN", "IN_PROGRESS"}:
        action.status, action.completed_at = "COMPLETED", datetime.now(timezone.utc)

BLOCKED = {"DO_NOT_CONTACT", "ARCHIVED"}
RELEVANT_ROLE = re.compile(
    r"recruit|talent acquisition|university hiring|early careers|human resources|\bhr\b|"
    r"engineering (manager|director)|technical lead|head of engineering|\bcto\b|"
    r"research (scientist|engineer|lead|manager)|principal investigator|lab director|"
    r"founder|head of operations|product manager|internship program|data science manager|cybersecurity lead", re.I
)


def public_url(value):
    if not value or re.search(r"[\x00-\x20\\]", value):
        return None
    try:
        parsed = urlsplit(value)
        try:
            ip_address(parsed.hostname or "")
        except ValueError:
            pass
        else:
            return None
        if (parsed.scheme == "https" and parsed.hostname and "." in parsed.hostname
                and not parsed.username and parsed.password is None and parsed.port in (None, 443)):
            return value
    except ValueError:
        pass
    return None


def profile_identity(value):
    url = public_url(value)
    if not url:
        return ""
    parsed = urlsplit(url)
    host = parsed.hostname.removeprefix("www.").casefold()
    path = parsed.path.rstrip("/").casefold()
    if host == "linkedin.com" or re.fullmatch(r"[a-z]{2}\.linkedin\.com", host):
        slug = unquote(path).casefold()
        if re.fullmatch(r"/in/[\w.-]+", slug):
            return "linkedin.com" + slug
    return host + path


def relationship_lock(db):
    # The workspace is single-owner. Serialize confirmed handoffs, suppression
    # changes and contact identity changes across duplicate database records.
    db.execute(text("SELECT pg_advisory_xact_lock(4510083805)"))


def contacts_with_same_destination(db, lead, suppressed_only=False):
    choices = []
    if lead.email:
        choices.append(func.lower(Lead.email) == lead.email.strip().lower())
    if lead.linkedin_url:
        identity = profile_identity(lead.linkedin_url)
        if identity:
            match = "linkedin.com/in/" if identity.startswith("linkedin.com/in/") else identity
            choices.append(func.lower(Lead.linkedin_url).contains(match, autoescape=True))
    if not choices:
        return []
    stmt = select(Lead).where(Lead.id != lead.id, or_(*choices))
    if suppressed_only:
        stmt = stmt.where(Lead.status == "DO_NOT_CONTACT")
    return [other for other in db.scalars(stmt) if
        (lead.email and other.email and lead.email.casefold() == other.email.casefold())
        or (lead.linkedin_url and profile_identity(lead.linkedin_url) == profile_identity(other.linkedin_url))]


def contact_blocked(db, lead, peers=True):
    return lead.status in BLOCKED or (peers and bool(contacts_with_same_destination(db, lead, suppressed_only=True)))


def hash_payload(payload):
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def relevance(lead, opportunity, association=None):
    metadata = lead.intelligence or {}
    factors = []
    if RELEVANT_ROLE.search(lead.title or ""):
        factors.append((30, "Role relates to recruiting, engineering, research or leadership"))
    if opportunity and "intern" in opportunity.type.lower() and re.search(r"campus|university|early career", lead.title or "", re.I):
        factors.append((15, "Early-career hiring context"))
    if opportunity and opportunity.department and metadata.get("department", "").casefold() == opportunity.department.casefold():
        factors.append((20, "Recorded department matches"))
    if metadata.get("verification") in {"USER_CONFIRMED", "SOURCE_VERIFIED"}:
        factors.append((20, "Professional information reviewed"))
    if lead.email and metadata.get("verified_email") == lead.email:
        factors.append((10, "Business email appears in the recorded evidence"))
    if lead.linkedin_url and public_url(lead.linkedin_url):
        factors.append((5, "Public professional profile available"))
    if association:
        factors.append((15, "Owner recorded an opportunity association"))
    if metadata.get("verified_at"):
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(metadata["verified_at"])).days
        if age <= 90:
            factors.append((5, "Reviewed in the past 90 days"))
    if re.search(r"manager|director|head|founder|\bcto\b|principal", lead.title or "", re.I):
        factors.append((5, "Recorded role includes leadership"))
    if metadata.get("discovery_method") == "OFFICIAL_PERSON_SCHEMA":
        factors.append((5, "Official public company page provides structured person evidence"))
    approach = "Verify the source before contacting"
    if metadata.get("verification") in {"USER_CONFIRMED", "SOURCE_VERIFIED"}:
        if lead.email and lead.email == metadata.get("verified_email"):
            approach = "Personalized email"
        elif metadata.get("verified_profile"):
            approach = "Manual LinkedIn handoff"
    return {"score": min(100, sum(points for points, _ in factors)),
            "reasons": [reason for _, reason in factors],
            "association": "OWNER_LINKED" if association else "COMPANY_GENERAL",
            "uncertainty": "Responsibility for this vacancy requires explicit source evidence.",
            "recommended_approach": approach}
