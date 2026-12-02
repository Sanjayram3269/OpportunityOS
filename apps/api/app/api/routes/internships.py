"""Authenticated internship-first APIs, sharing profiles and opportunity records."""
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.company import Company
from app.models.opportunity import Opportunity
from app.models.opportunity_evidence import OpportunityEvidence
from app.schemas.preferences import Preferences, TAXONOMY
from app.schemas.internships import PreferenceEnvelope, InternshipRead, InternshipResults, InternshipDashboard
from app.discovery.models import IngestionResult
from app.services import internships as service

router = APIRouter(tags=["internships"])


@router.get("/preferences", response_model=PreferenceEnvelope)
def get_preferences(db: Session = Depends(get_db)):
    profile = service.owner(db)
    return {"profile_id": profile.id if profile else None, "preferences": service.preferences(db), "defaults": Preferences()}


@router.put("/preferences", response_model=Preferences)
def save_preferences(payload: Preferences, db: Session = Depends(get_db)):
    profile = service.owner(db)
    if not profile:
        raise HTTPException(409, "Create your profile first, then save preferences.")
    profile.internship_preferences = payload.model_dump(mode="json")
    service.refresh(db, payload)
    db.commit()
    return payload


@router.get("/departments")
def taxonomy():
    return TAXONOMY


@router.get("/internships", response_model=InternshipResults)
def search_internships(q: str | None = Query(None, max_length=300), group: str | None = None,
                       department: str | None = Query(None, max_length=2000), joining_month: str | None = None,
                       arrangement: str | None = None, payment: str | None = None,
                       minimum: float | None = Query(None, ge=0, allow_inf_nan=False),
                       saved: bool = False, verified: bool = False, source: str | None = None,
                       sort: Literal["relevance", "newest", "stipend", "deadline", "joining", "company"] = "relevance",
                       page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=100),
                       explore: bool = False, freelance: bool = False,
                       duration_min: float | None = Query(None, ge=0), duration_max: float | None = Query(None, ge=0),
                       score_min: int | None = Query(None, ge=0, le=100), deadline_before: datetime | None = None,
                       eligibility: str | None = None, subdepartment: str | None = None,
                       location: str | None = Query(None, max_length=300), country: str | None = None,
                       score_max: int | None = Query(None, ge=0, le=100), start_after: datetime | None = None,
                       start_before: datetime | None = None, opens_before: datetime | None = None,
                       deadline_after: datetime | None = None, db: Session = Depends(get_db)):
    filters = locals().copy()
    filters.pop("db")
    try:
        return service.search(db, service.preferences(db), **filters)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.get("/internships/dashboard", response_model=InternshipDashboard)
def internship_dashboard(db: Session = Depends(get_db)):
    return service.dashboard(db, service.preferences(db))


def get_record(db, opportunity_id):
    opp = db.get(Opportunity, opportunity_id)
    if not opp:
        raise HTTPException(404, "Opportunity not found")
    return opp


@router.get("/internships/{opportunity_id}", response_model=InternshipRead)
def details(opportunity_id: int, db: Session = Depends(get_db)):
    opp = get_record(db, opportunity_id)
    company = db.get(Company, opp.company_id)
    result = service.serialize(opp, company.name, company.website, service.preferences(db), company.industry)
    from app.services.provenance import references
    result["source_references"] = references(db,opp.id)
    result["company_overview"] = company.description
    result["evidence"] = [{"source": e.source, "type": e.evidence_type, "content": e.content, "recorded_at": e.created_at} for e in db.scalars(select(OpportunityEvidence).where(OpportunityEvidence.opportunity_id == opp.id).order_by(OpportunityEvidence.created_at.desc()).limit(50))]
    from app.models.application import Application
    application = db.scalar(select(Application).where(Application.opportunity_id == opp.id).limit(1))
    result["application"] = {"id": application.id, "status": application.status} if application else None
    return result


class TrackingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    saved: bool | None = None
    archived: bool | None = None
    interesting: bool | None = None
    user_notes: str | None = Field(default=None, max_length=20000)


@router.patch("/internships/{opportunity_id}", response_model=InternshipRead)
def track(opportunity_id: int, payload: TrackingUpdate, db: Session = Depends(get_db)):
    opp = get_record(db, opportunity_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key != "user_notes" and value is None:
            raise HTTPException(422, "Tracking flags cannot be null")
        setattr(opp, key, value)
    db.commit()
    return details(opportunity_id, db)


class URLImport(BaseModel):
    url: HttpUrl


class CSVImport(BaseModel):
    content: str = Field(max_length=300000, min_length=1)


@router.post("/internships/import-csv", response_model=IngestionResult)
def import_csv(payload: CSVImport, db: Session = Depends(get_db)):
    import csv
    import io
    from app.discovery.models import RawOpportunity
    from app.discovery.normalizer import normalize
    from app.services.discovery import ingest
    reader = csv.DictReader(io.StringIO(payload.content))
    if not {"company", "title", "source_url"}.issubset(reader.fieldnames or []):
        raise HTTPException(422, "CSV needs company, title and source_url columns. Optional: location, description, compensation_text.")
    items = []
    try:
        for i, row in enumerate(reader):
            if i >= 200:
                raise HTTPException(422, "Import at most 200 records at a time")
            url = str(HttpUrl(row["source_url"]))
            items.append(normalize(RawOpportunity(source_name="csv", company_name=row["company"],
                         title=row["title"], source_url=url, description=row.get("description"),
                         location=row.get("location"), metadata={"salary_text": row.get("compensation_text")})))
    except (ValueError, csv.Error):
        raise HTTPException(422, "A CSV row has an invalid company, title, URL or field format. Nothing was imported.") from None
    return ingest(db, items)


@router.post("/internships/import-url", response_model=IngestionResult)
def import_opportunity(payload: URLImport, db: Session = Depends(get_db)):
    from app.discovery.adapters.greenhouse import import_url
    from app.discovery.normalizer import normalize
    from app.services.discovery import ingest
    import httpx
    try:
        if urlsplit(str(payload.url)).hostname in {"boards.greenhouse.io", "job-boards.greenhouse.io"}:
            raw = import_url(str(payload.url))
        else:
            from app.discovery.adapters.official_pages import fetch_page
            raw = fetch_page(str(payload.url))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except httpx.HTTPError:
        raise HTTPException(502, "Company source could not be fetched. No listing was imported.") from None
    return ingest(db, [normalize(raw)])


@router.post("/internships/{opportunity_id}/reverify", response_model=IngestionResult)
def reverify(opportunity_id: int, db: Session = Depends(get_db)):
    opp = get_record(db, opportunity_id)
    if opp.source_name == "official_pages" and opp.source_url:
        return import_opportunity(URLImport(url=opp.source_url), db)
    if opp.source_name != "greenhouse":
        raise HTTPException(422, "Re-run the listing's discovery source to verify it. Direct re-verification currently supports Greenhouse records.")
    # Only saved external-ID evidence can select the fixed API endpoint.
    evidence = db.scalar(select(OpportunityEvidence).where(OpportunityEvidence.opportunity_id == opp.id, OpportunityEvidence.source == "greenhouse", OpportunityEvidence.evidence_type == "external_id").limit(1))
    if not evidence or ":" not in evidence.content:
        raise HTTPException(422, "No source identifier available")
    board, job_id = evidence.content.split(":", 1)
    return import_opportunity(URLImport(url=f"https://job-boards.greenhouse.io/{board}/jobs/{job_id}"), db)
