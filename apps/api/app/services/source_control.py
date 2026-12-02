"""Database-backed source configuration and observable bounded execution."""
from datetime import datetime, timezone, timedelta
from contextvars import ContextVar
from contextlib import contextmanager
from sqlalchemy import select
from app.core.config import get_settings
from app.discovery.registry import create_adapter, is_auth_required, list_source_names
from app.discovery.metadata import get_source_metadata
from app.discovery.control import ensure_source
from app.models.company import Company
from app.models.automation_run import AutomationRun

BOARD_PROVIDERS={"greenhouse","lever","ashby","smartrecruiters","workable"}
_scheduled=ContextVar("scheduled_company_checks",default=False)

@contextmanager
def scheduled_checks(enabled=True):
    token=_scheduled.set(enabled)
    try:yield
    finally:_scheduled.reset(token)

def adapter_for(db,key,company_id=None):
    from app.services.internships import preferences
    state=ensure_source(db,key)
    configured=list(db.scalars(select(Company).where(Company.board_provider==key)))
    companies=[c for c in configured if c.watch_enabled]
    if company_id is not None:companies=[c for c in companies if c.id==company_id]
    enabled_companies=companies[:]
    if _scheduled.get():
        now=datetime.now(timezone.utc)
        companies=[c for c in companies if not c.last_checked_at or c.last_checked_at+timedelta(minutes=c.check_frequency_minutes)<=now]
    from app.discovery.control import SourceUnavailable
    if key=="greenhouse":
        defaults=[] if company_id else [b for b in preferences(db).greenhouse_boards if b not in {c.board_identifier for c in configured}]
        boards=list(dict.fromkeys(defaults+[c.board_identifier for c in companies]))
        if not boards:raise SourceUnavailable("No company board is due for a scheduled check" if enabled_companies else "Configure an enabled company board","NOT_DUE" if enabled_companies else "NOT_CONFIGURED")
        adapter=create_adapter(key,boards=boards)
    elif key in BOARD_PROVIDERS:
        if not companies:raise SourceUnavailable("No company board is due for a scheduled check" if enabled_companies else "Configure an enabled company board","NOT_DUE" if enabled_companies else "NOT_CONFIGURED")
        adapter=create_adapter(key,boards=[{"name":c.name,"board_identifier":c.board_identifier} for c in companies])
    elif key=="official_pages":
        urls=[u for u in preferences(db).official_career_urls if u not in {c.careers_url for c in configured}]+[c.careers_url for c in companies if c.careers_url]
        if not urls:raise SourceUnavailable("No official page is due or configured","NOT_DUE" if enabled_companies else "NOT_CONFIGURED")
        adapter=create_adapter(key,urls=urls)
    elif key=="public_feed":adapter=create_adapter(key,feed_url=state.config.get("feed_url","https://weworkremotely.com/remote-jobs.rss"))
    elif key in {"arbeitnow", "remotive", "himalayas"}:
        settings = get_settings()
        options = {
            "arbeitnow": {"api_url": settings.arbeitnow_api_url, "request_timeout": settings.arbeitnow_request_timeout},
            "remotive": {"api_url": settings.remotive_api_url, "request_timeout": settings.remotive_request_timeout},
            "himalayas": {"search_url": settings.himalayas_search_url, "request_timeout": settings.himalayas_request_timeout},
        }
        adapter = create_adapter(key, **options[key])
    else:adapter=create_adapter(key)
    adapter.watched_company_ids=[c.id for c in companies]
    return adapter

def history(db,key=None,limit=50):
    query=select(AutomationRun).where(AutomationRun.trigger=="DISCOVERY")
    if key:query=query.where(AutomationRun.source_key==key)
    return [{column.name:getattr(r,column.name) for column in AutomationRun.__table__.columns} for r in db.scalars(query.order_by(AutomationRun.id.desc()).limit(limit))]

def overview(db):
    now=datetime.now(timezone.utc);result=[]
    for key in list_source_names():
        row=ensure_source(db,key);meta=get_source_metadata(key)
        runs=list(db.scalars(select(AutomationRun).where(AutomationRun.source_key==key).order_by(AutomationRun.id.desc()).limit(100)))
        state="AUTHENTICATION_REQUIRED" if is_auth_required(key) else "DISABLED" if not row.enabled else "RUNNING" if row.lease_until and row.lease_until>now else "COOLDOWN" if row.cooldown_until and row.cooldown_until>now else "DEGRADED" if row.failures else "HEALTHY" if row.last_success_at else "NOT_CHECKED"
        result.append({**meta.to_dict(),**{c.name:getattr(row,c.name) for c in row.__table__.columns if c.name not in {"request_times","lease_until"}},"state":state,"recent_runs":len(runs),"records_created":sum(r.opportunities_created for r in runs),"duplicates":sum(r.opportunities_deduplicated for r in runs),"requests":sum((r.metrics or {}).get("requests",0) for r in runs),"retries_total":sum((r.metrics or {}).get("retries",0) for r in runs),"rate_limit_events":sum((r.metrics or {}).get("rate_limit_events",0) for r in runs),"invalid_records":sum((r.metrics or {}).get("invalid_records",0) for r in runs),"health_window":"Most recent 100 source runs"})
    db.commit();return result
