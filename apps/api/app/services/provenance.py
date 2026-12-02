"""Typed source snapshots on the existing evidence table; canonical rows are never deleted."""
from datetime import datetime, timezone
from difflib import SequenceMatcher
import hashlib
import json
from sqlalchemy import select,func
from app.models.opportunity_evidence import OpportunityEvidence as E
from app.models.opportunity import Opportunity as O
from app.models.company import Company
from app.services.internship_intelligence import extract,plain,evaluate

FIELDS=["compensation_min","compensation_max","compensation_currency","compensation_frequency","compensation_status","location","country","arrangement","joining_month","deadline","eligibility_text"]


def json_value(value):
    if isinstance(value,datetime):return value.isoformat()
    if isinstance(value,dict):return {k:json_value(v) for k,v in value.items()}
    if isinstance(value,list):return [json_value(v) for v in value]
    if value is None or isinstance(value,(str,int,float,bool)):return value
    return float(value)


def record(db,opp,item):
    now=datetime.now(timezone.utc);facts=extract(item)
    facts["deadline"]=item.deadline
    external=item.external_id or hashlib.sha256((item.canonical_source_url or item.normalized_company_name+item.normalized_title+(item.normalized_location or "")).encode()).hexdigest()
    row=db.scalar(select(E).where(E.source==item.source_name,E.external_id==external,E.evidence_type=="source_record").limit(1))
    if row is None:
        row=E(opportunity_id=opp.id,source=item.source_name,evidence_type="source_record",external_id=external,content="Company/source listing snapshot",original_url=item.canonical_source_url,created_at=now)
        db.add(row)
    row.canonical_url=item.canonical_source_url;row.source_title=item.normalized_title;row.last_seen_at=now
    row.last_verified_at=now if item.metadata.get("official_source") else None
    row.source_status="OFFICIAL_FETCH" if item.metadata.get("official_source") else "USER_SUPPLIED" if item.source_name in {"manual","csv"} else "PUBLIC_FEED"
    row.description_hash=hashlib.sha256(plain(item.description).encode()).hexdigest()
    row.source_data={"facts":json_value({k:facts.get(k) for k in FIELDS}),"metadata":item.metadata,"extraction":json_value(facts.get("requirements") or {}),"description":item.description}
    row.weight=1.0 if item.canonical_source_url==opp.source_url else .98
    db.flush()
    references=list(db.scalars(select(E).where(E.opportunity_id==opp.id,E.evidence_type=="source_record")))
    conflicts=[]
    for field in FIELDS:
        values={}
        for ref in references:
            value=(ref.source_data or {}).get("facts",{}).get(field)
            if value is not None and value!="UNKNOWN":values[ref.source]=value
        if len({json.dumps(v,sort_keys=True) for v in values.values()})>1:
            conflicts.append({"field":field,"values":values})
    req=dict(opp.requirements or {});req["source_conflicts"]=conflicts;opp.requirements=req
    if any(c["field"].startswith("compensation_") for c in conflicts):
        opp.compensation_status="UNKNOWN";opp.compensation_verification="CONFLICTED"
        opp.compensation_min=None;opp.compensation_max=None
    if any(c["field"]=="deadline" for c in conflicts):opp.deadline=None
    if conflicts:
        from app.services.internships import preferences
        company=db.get(Company,opp.company_id)
        opp.intelligence=evaluate(opp,preferences(db),company.name,company_industry=company.industry);opp.match_score=opp.intelligence["score"]


def possible_duplicates(db,opp,item):
    if not item.description:return
    candidates=db.scalars(select(O).where(O.company_id==opp.company_id,O.id!=opp.id,func.lower(O.title)==opp.title.casefold(),O.source_name!=item.source_name).limit(10))
    for candidate in candidates:
        similarity=SequenceMatcher(None,plain(candidate.description).casefold()[:20000],plain(item.description).casefold()[:20000]).ratio()
        if similarity<.65:continue
        db.add(E(opportunity_id=opp.id,source=item.source_name,evidence_type="possible_duplicate",weight=round(similarity,3),content=json.dumps({"candidate_id":candidate.id,"state":"REVIEW","signals":["company","title","description_similarity"],"similarity":round(similarity,3)})))


def references(db,opportunity_id):
    return [{"id":r.id,"source":r.source,"external_id":r.external_id,"original_url":r.original_url,"canonical_url":r.canonical_url,"title":r.source_title,"first_discovered_at":r.created_at,"last_seen_at":r.last_seen_at,"last_verified_at":r.last_verified_at,"status":r.source_status,"confidence":r.weight,"description_hash":r.description_hash,"data":r.source_data} for r in db.scalars(select(E).where(E.opportunity_id==opportunity_id,E.evidence_type=="source_record").order_by(E.created_at))]
