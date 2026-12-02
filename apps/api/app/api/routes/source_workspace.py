"""Authenticated discovery controls, company watchlist, and review-before-save imports."""
import csv
import io
import ipaddress
import json
from datetime import datetime, timezone
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, ConfigDict, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_db
from app.discovery.control import ensure_source, controlled, SourceUnavailable
from app.discovery.models import RawOpportunity
from app.discovery.normalizer import normalize_all
from app.discovery.registry import list_source_names
from app.models.company import Company
from app.models.discovery_source import ImportBatch
from app.models.opportunity import Opportunity
from app.models.opportunity_evidence import OpportunityEvidence
from app.services import source_control, provenance
from app.services.discovery import ingest, run_source

router=APIRouter(tags=["source workspace"])

def public_url(value):
    """Validation for recorded URLs only. Fetchers separately allow exact provider hosts."""
    if value is None or value=="":return None
    p=urlsplit(value)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.port not in {None,443} or len(value)>1000:raise ValueError("Use a public HTTPS URL without credentials")
    host=p.hostname.lower()
    if host=="localhost" or "." not in host or host.endswith((".local",".internal",".localhost")):raise ValueError("Private URLs are not permitted")
    try:
        if not ipaddress.ip_address(host).is_global:raise ValueError("Private URLs are not permitted")
    except ValueError as exc:
        if str(exc)=="Private URLs are not permitted":raise
    return value

class SourcePatch(BaseModel):
    model_config=ConfigDict(extra="forbid")
    enabled: bool|None=None
    requests_per_minute:int|None=Field(None,ge=1,le=120)
    requests_per_hour:float|None=Field(None,ge=1/24,le=1000)
    concurrency:int|None=Field(None,ge=1,le=1)
    timeout_seconds:int|None=Field(None,ge=3,le=60)
    retries:int|None=Field(None,ge=0,le=3)
    failure_threshold:int|None=Field(None,ge=1,le=10)
    recovery_seconds:int|None=Field(None,ge=60,le=86400)

@router.get("/sources")
def sources(db:Session=Depends(get_db)):return source_control.overview(db)

@router.patch("/sources/{key}")
def configure(key:str,data:SourcePatch,db:Session=Depends(get_db)):
    if key not in list_source_names():raise HTTPException(404,"Unknown source")
    values=data.model_dump(exclude_none=True)
    # Published provider polling limits cannot be loosened through the UI.
    cap={"remotive":1/6,"himalayas":1/24}.get(key)
    if cap and values.get("requests_per_hour",cap)>cap:raise HTTPException(422,"This exceeds the documented provider polling limit")
    row=ensure_source(db,key)
    for k,v in values.items():setattr(row,k,v)
    db.commit();return {"key":key,"updated":values}

@router.post("/sources/{key}/check")
def check(key:str,db:Session=Depends(get_db)):
    if key not in list_source_names():raise HTTPException(404,"Unknown source")
    return run_source(db,key)

@router.get("/sources/history")
def history(source:str|None=None,db:Session=Depends(get_db)):return source_control.history(db,source)

class CompanyInput(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=200)
    website:str|None=None
    careers_url:str|None=None
    board_provider:str
    board_identifier:str|None=Field(None,max_length=120)
    location:str|None=Field(None,max_length=200)
    industry:str|None=Field(None,max_length=150)
    watch_enabled:bool=True
    check_frequency_minutes:int=Field(1440,ge=60,le=43200)

def validate_company(data):
    row=CompanyInput.model_validate(data)
    for url in [row.website,row.careers_url]:public_url(url)
    if row.board_provider not in source_control.BOARD_PROVIDERS|{"official_pages"}:raise ValueError("Select a supported company board provider")
    if row.board_provider=="official_pages":
        from app.discovery.adapters.official_pages import validate_page
        if not row.careers_url:raise ValueError("A supported official careers URL is required")
        validate_page(row.careers_url)
    else:
        from app.discovery.adapters.company_boards import token
        token(row.board_identifier or "")
    return row

def company_json(row):return {c.name:getattr(row,c.name) for c in Company.__table__.columns}

@router.get("/watchlist")
def watchlist(db:Session=Depends(get_db)):
    return [company_json(c) for c in db.scalars(select(Company).where(Company.board_provider.is_not(None)).order_by(Company.name))]

def save_company(db,data,existing=None):
    values=validate_company(data).model_dump()
    row=existing or db.scalar(select(Company).where(Company.name==values["name"])) or Company(name=values["name"])
    for key,value in values.items():setattr(row,key,value)
    db.add(row);db.flush();return row

@router.post("/watchlist")
def add_company(data:CompanyInput,db:Session=Depends(get_db)):
    try:row=save_company(db,data.model_dump())
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
    db.commit();return company_json(row)

@router.put("/watchlist/{identifier}")
def update_company(identifier:int,data:CompanyInput,db:Session=Depends(get_db)):
    row=db.get(Company,identifier)
    if not row:raise HTTPException(404,"Company not found")
    try:save_company(db,data.model_dump(),row)
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
    db.commit();return company_json(row)

@router.post("/watchlist/{identifier}/check")
def check_company(identifier:int,db:Session=Depends(get_db)):
    row=db.get(Company,identifier)
    if not row or not row.board_provider:raise HTTPException(404,"Watchlist company not found")
    if not row.watch_enabled:raise HTTPException(409,"Enable the company before checking")
    # Single-company checks use the same lease, budgets and execution history.
    result=run_source(db,row.board_provider,company_id=row.id)
    row.last_checked_at=datetime.now(timezone.utc)
    row.last_check_error="; ".join(result.errors) or None
    if not result.errors:row.last_success_at=row.last_checked_at
    db.commit();return result

class PreviewInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    kind:str="MANUAL"
    url:str|None=None
    csv_text:str|None=Field(None,max_length=2_000_000)
    mapping:dict[str,str]=Field(default_factory=dict)
    rows:list[dict]=Field(default_factory=list,max_length=500)

def validated_rows(kind,rows):
    valid=[];errors=[]
    for index,row in enumerate(rows,1):
        try:
            if kind=="COMPANIES":item=validate_company(row).model_dump()
            else:
                source=row.get("source_name","manual") if kind=="URL" else "csv" if kind=="CSV" else "manual"
                item=RawOpportunity.model_validate({**row,"source_name":source,"metadata":{**row.get("metadata",{}),"official_source":False,"import_review":True,"submitted_source":row.get("source_name")}}).model_dump(mode="json")
                if not item["title"].strip() or not item["company_name"].strip():raise ValueError("Role and real company are required")
                public_url(item["source_url"])
                if len(item.get("description") or "")>100000:raise ValueError("Description exceeds 100,000 characters")
            valid.append(item)
        except (ValueError,TypeError) as exc:
            messages="; ".join(e["msg"] for e in exc.errors()) if isinstance(exc,ValidationError) else str(exc)
            errors.append({"row":index,"message":messages})
    return valid,errors

def batch_json(batch):
    result={c.name:getattr(batch,c.name) for c in ImportBatch.__table__.columns}
    if batch.kind!="COMPANIES":
        from app.services.internship_intelligence import extract
        result["extracted"]=[provenance.json_value(extract(n)) for n in normalize_all([RawOpportunity.model_validate(r) for r in batch.rows])]
    return result

@router.get("/imports/template",response_class=PlainTextResponse)
def template(companies:bool=False):
    return "name,website,careers_url,board_provider,board_identifier,location,industry\n" if companies else "title,company_name,source_url,description,location,opportunity_type\n"

@router.post("/imports/preview")
def preview(data:PreviewInput,db:Session=Depends(get_db)):
    kind=data.kind.upper();rows=data.rows
    if kind not in {"URL","CSV","MANUAL","COMPANIES"}:raise HTTPException(422,"Unknown import type")
    try:
        if kind=="URL":
            public_url(data.url)
            host=urlsplit(data.url or "").hostname
            if host in {"boards.greenhouse.io","job-boards.greenhouse.io"}:key="greenhouse"
            else:key={"jobs.lever.co":"lever","jobs.ashbyhq.com":"ashby","jobs.smartrecruiters.com":"smartrecruiters"}.get(host)
            if not key:raise ValueError("Automatic URL retrieval supports approved public ATS boards only. For LinkedIn, Handshake, JobStep or another site, use manual capture with a source URL; no login or restricted page is fetched.")
            with controlled(db,key):
                if key=="greenhouse":
                    from app.discovery.adapters.greenhouse import import_url
                    raw=import_url(data.url)
                else:
                    from app.discovery.adapters.company_boards import import_board_url
                    raw=import_board_url(data.url)
                rows=[raw.model_dump(mode="json")]
        if data.csv_text is not None:
            parsed=list(csv.DictReader(io.StringIO(data.csv_text)))
            if len(parsed)>500:raise ValueError("Import at most 500 rows per preview")
            rows=[{data.mapping.get(k,k):v for k,v in row.items() if k and v!=""} for row in parsed]
        valid,errors=validated_rows(kind,rows)
        # Provider retrieval is evidence; manual correction is explicitly user supplied.
        if kind=="URL":
            for item,raw in zip(valid,rows):item["metadata"]=raw["metadata"]
        batch=ImportBatch(kind=kind,rows=valid,errors=errors,summary={"submitted":len(rows),"valid":len(valid),"invalid":len(errors)})
        db.add(batch);db.commit();return batch_json(batch)
    except (ValueError,TypeError) as exc:raise HTTPException(422,str(exc)) from None

@router.get("/imports")
def imports(db:Session=Depends(get_db)):
    return [{"id":b.id,"kind":b.kind,"status":b.status,"summary":b.summary,"errors":b.errors,"created_at":b.created_at,"confirmed_at":b.confirmed_at} for b in db.scalars(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(100))]

@router.get("/imports/{identifier}")
def get_import(identifier:int,db:Session=Depends(get_db)):
    batch=db.get(ImportBatch,identifier)
    if not batch:raise HTTPException(404,"Import not found")
    return batch_json(batch)

class Corrections(BaseModel):
    rows:list[dict]=Field(max_length=500)

@router.put("/imports/{identifier}")
def correct(identifier:int,data:Corrections,db:Session=Depends(get_db)):
    batch=db.get(ImportBatch,identifier)
    if not batch:raise HTTPException(404,"Import not found")
    if batch.status!="PREVIEW":raise HTTPException(409,"A confirmed import cannot be edited")
    kind = batch.kind if batch.kind in {"COMPANIES", "CSV"} else "MANUAL"
    batch.rows,batch.errors=validated_rows(kind,data.rows)
    batch.summary={"submitted":len(data.rows),"valid":len(batch.rows),"invalid":len(batch.errors),"corrected":True}
    db.commit();return batch_json(batch)

@router.post("/imports/{identifier}/confirm")
def confirm(identifier:int,db:Session=Depends(get_db)):
    batch=db.scalar(select(ImportBatch).where(ImportBatch.id==identifier).with_for_update())
    if not batch:raise HTTPException(404,"Import not found")
    if batch.status!="PREVIEW":raise HTTPException(409,"This import was already confirmed")
    if batch.errors:raise HTTPException(422,"Correct invalid rows before confirming")
    if not batch.rows:raise HTTPException(422,"No valid rows to save")
    if batch.kind=="COMPANIES":
        for row in batch.rows:save_company(db,row)
        result={"companies_saved":len(batch.rows)}
    else:
        result=ingest(db,normalize_all([RawOpportunity.model_validate(r) for r in batch.rows]),commit=False).model_dump()
        if result["errors"]:
            db.rollback()
            raise HTTPException(409,"Import could not be saved atomically. No records were confirmed; review the source data and retry.")
    batch.status="CONFIRMED";batch.confirmed_at=datetime.now(timezone.utc);batch.summary={**batch.summary,"result":result};db.commit()
    return batch_json(batch)

@router.get("/source-references/{identifier}")
def references(identifier:int,db:Session=Depends(get_db)):return provenance.references(db,identifier)

@router.get("/duplicate-review")
def duplicates(db:Session=Depends(get_db)):
    return [{"id":e.id,"opportunity_id":e.opportunity_id,**json.loads(e.content)} for e in db.scalars(select(OpportunityEvidence).where(OpportunityEvidence.evidence_type=="possible_duplicate").order_by(OpportunityEvidence.id.desc()).limit(100))]

class DuplicateDecision(BaseModel):
    decision:str

@router.post("/duplicate-review/{identifier}")
def decide(identifier:int,data:DuplicateDecision,db:Session=Depends(get_db)):
    if data.decision not in {"KEEP_SEPARATE","CONFIRMED_DUPLICATE"}:raise HTTPException(422,"Choose Keep separate or Confirm duplicate")
    e=db.get(OpportunityEvidence,identifier)
    if not e or e.evidence_type!="possible_duplicate":raise HTTPException(404,"Review item not found")
    value=json.loads(e.content);value.update(state=data.decision,reviewed_at=datetime.now(timezone.utc).isoformat());e.content=json.dumps(value)
    # Preserve both records and their histories. Exclude the confirmed duplicate from recommendations.
    if data.decision=="CONFIRMED_DUPLICATE":
        opp=db.get(Opportunity,e.opportunity_id);requirements=dict(opp.requirements or {});requirements["duplicate_of"]=value["candidate_id"];opp.requirements=requirements
        intelligence=dict(opp.intelligence or {});intelligence.update(recommended=False,excluded_reasons=["Confirmed duplicate of opportunity "+str(value["candidate_id"])],score=0);opp.intelligence=intelligence;opp.match_score=0
    db.commit();return value
