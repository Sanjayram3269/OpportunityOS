"""Persistent run leases and HTTP budgets, bounded retries, and circuit recovery.

The local scheduler is single process. Database row locks protect run claims and
request budgets across threads/processes sharing this PostgreSQL database; no
distributed worker service or durable queue is claimed.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import random
import time

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.models.discovery_source import DiscoverySource


class SourceUnavailable(ValueError):
    def __init__(self, message, state="FAILED", retry_after=0):
        super().__init__(message); self.state=state; self.retry_after=retry_after


def ensure_source(db, key):
    from app.discovery.metadata import get_source_metadata
    row=db.get(DiscoverySource,key)
    if row:return row
    meta=get_source_metadata(key)
    if not meta:raise SourceUnavailable("Unknown source")
    row=DiscoverySource(key=key,enabled=meta.enabled,config={})
    if key=="remotive":row.requests_per_minute=2;row.requests_per_hour=1/6
    if key=="himalayas":row.requests_per_minute=1;row.requests_per_hour=1/24
    try:
        with db.begin_nested():db.add(row);db.flush()
    except IntegrityError:
        row=db.get(DiscoverySource,key)
    return row


@dataclass
class FetchContext:
    db: object
    source: DiscoverySource
    metrics: dict = field(default_factory=lambda:{"requests":0,"retries":0,"rate_limit_events":0,"response_ms":0,"invalid_records":0,"pages":0})


_context=ContextVar("discovery_fetch_context",default=None)


@contextmanager
def controlled(db,key,*,claim=True):
    ensure_source(db,key);db.flush()
    row=db.scalar(select(DiscoverySource).where(DiscoverySource.key==key).with_for_update().execution_options(populate_existing=True))
    now=datetime.now(timezone.utc)
    from app.discovery.registry import is_auth_required
    if is_auth_required(key):raise SourceUnavailable("Source requires authorized integration","AUTHENTICATION_REQUIRED")
    if not row.enabled:raise SourceUnavailable("Source is disabled","DISABLED")
    if row.cooldown_until and row.cooldown_until>now:raise SourceUnavailable("Source is cooling down; retry after the displayed cooldown","RATE_LIMITED",(row.cooldown_until-now).total_seconds())
    if claim and row.lease_until and row.lease_until>now:raise SourceUnavailable("A check for this source is already running","RUNNING")
    if claim:row.lease_until=now+timedelta(minutes=15)
    db.commit()
    ctx=FetchContext(db,row);token=_context.set(ctx)
    try:yield ctx
    finally:
        _context.reset(token)
        if claim:
            row.lease_until=None
            db.commit()


def reserve(ctx):
    row=ctx.db.scalar(select(DiscoverySource).where(DiscoverySource.key==ctx.source.key).with_for_update().execution_options(populate_existing=True))
    now=time.time(); horizon=max(3600,3600/row.requests_per_hour)
    times=[float(t) for t in row.request_times or [] if float(t)>now-horizon]
    minute=[t for t in times if t>now-60]
    hourly=[t for t in times if t>now-horizon]
    waits=[]
    if len(minute)>=row.requests_per_minute:waits.append(minute[0]+60-now)
    if len(hourly)>=max(1,int(row.requests_per_hour)):waits.append(hourly[0]+horizon-now)
    if waits:
        wait=max(waits);row.cooldown_until=datetime.now(timezone.utc)+timedelta(seconds=wait)
        ctx.db.commit();ctx.metrics["rate_limit_events"]+=1;ctx.metrics["state"]="RATE_LIMITED"
        raise SourceUnavailable("Source request budget reached","RATE_LIMITED",wait)
    row.request_times=times+[now];ctx.db.commit()


def retry_after(value):
    try:return max(0,float(value))
    except (ValueError,TypeError):
        try:return max(0,(parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds())
        except (ValueError,TypeError,OverflowError):return 0


def get(url,**kwargs):
    """Only retry transient GET failures. No redirect following or credential logging."""
    ctx=_context.get();attempts=(ctx.source.retries if ctx else 0)+1
    limit=kwargs.pop("_bounded",None)
    for attempt in range(attempts):
        wait=0
        if ctx:
            reserve(ctx)
            ctx.metrics["requests"] += 1
        started=time.monotonic()
        try:
            options={**kwargs,"follow_redirects":False,"timeout":ctx.source.timeout_seconds if ctx else kwargs.get("timeout",25)}
            if limit:
                with httpx.Client(trust_env=False) as client:
                    with client.stream("GET",url,**options) as streamed:
                        chunks=[];size=0
                        for chunk in streamed.iter_bytes():
                            size+=len(chunk)
                            if size>limit:raise SourceUnavailable("Response exceeds size limit")
                            chunks.append(chunk)
                        headers={k:v for k,v in streamed.headers.items() if k.lower() not in {"content-encoding","content-length"}}
                        response=httpx.Response(streamed.status_code,headers=headers,content=b"".join(chunks),request=streamed.request)
            else:
                response=httpx.get(url,**options)
            if isinstance(response,httpx.Response) and len(response.content)>15_000_000:raise SourceUnavailable("Response exceeds size limit")
            status=response.status_code
            if not ctx:
                response.raise_for_status();return response
            if status in {401,403}:
                if ctx:ctx.metrics["state"]="AUTHENTICATION_REQUIRED"
                raise SourceUnavailable("Provider requires approved authentication or access","AUTHENTICATION_REQUIRED")
            if 300<=status<400:raise SourceUnavailable("Provider redirect refused; update the approved endpoint")
            if status==429:
                wait=retry_after(response.headers.get("retry-after")) or 60
                if ctx:
                    ctx.metrics["state"]="RATE_LIMITED"
                    ctx.metrics["rate_limit_events"]+=1
                    ctx.source.cooldown_until=datetime.now(timezone.utc)+timedelta(seconds=wait);ctx.db.commit()
                if wait>10 or attempt==attempts-1:raise SourceUnavailable("Provider rate limited this source","RATE_LIMITED",wait)
            elif status not in {408,425,500,502,503,504}:
                return response
            if attempt==attempts-1:return response
        except (httpx.TimeoutException,httpx.NetworkError):
            if not ctx:raise
            if attempt==attempts-1:raise SourceUnavailable("Provider connection failed after bounded retries") from None
            wait=0
        finally:
            if ctx:
                ctx.metrics["response_ms"] += round((time.monotonic()-started)*1000)
        if ctx:ctx.metrics["retries"]+=1
        # Small capped waits keep request handling bounded; long Retry-After is deferred.
        time.sleep(min(10,max(wait if 'wait' in locals() else 0,2**attempt+random.uniform(0,.3))))
    raise SourceUnavailable("Source request failed")


def metrics():
    ctx=_context.get()
    return ctx.metrics if ctx else {}
