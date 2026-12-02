"""Phase 2 behavior tests; all rows are isolated fixtures, never live listings."""
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import httpx
import pytest
from sqlalchemy import select,func
from app.models.opportunity import Opportunity
from app.models.discovery_source import DiscoverySource
from app.discovery.control import controlled, get, ensure_source, SourceUnavailable, retry_after
from app.discovery.adapters.company_boards import parse_job, import_board_url
from app.discovery.adapters.public_feed import PublicFeedAdapter
from app.services.discovery import ingest,run_source
from app.discovery.models import RawOpportunity
from app.discovery.normalizer import normalize_all
from app.services.provenance import references

def count(db):return db.scalar(select(func.count()).select_from(Opportunity))

def manual():return {"kind":"MANUAL","rows":[{"title":"Test internship","company_name":"Isolated fixture company","source_url":"https://example.com/jobs/test","description":"Stipend INR 12000 per month. Chennai. December 2026."}]}

def test_review_before_save_and_confirmation_is_single_use(client,db):
    before=count(db)
    preview=client.post('/imports/preview',json=manual());assert preview.status_code==200,preview.text
    b=preview.json();assert b['status']=='PREVIEW';assert count(db)==before
    assert b['extracted'][0]['compensation_status']=='DISCLOSED'
    confirm=client.post(f"/imports/{b['id']}/confirm");assert confirm.status_code==200,confirm.text
    assert count(db)==before+1
    assert client.post(f"/imports/{b['id']}/confirm").status_code==409

def test_mapping_row_errors_and_corrections(client,db):
    before=count(db)
    b=client.post('/imports/preview',json={'kind':'CSV','mapping':{'Role':'title','Employer':'company_name'},'csv_text':'Role,Employer\nIntern,Fixture\nMissing employer,\n'}).json()
    assert len(b['rows'])==1 and b['errors'][0]['row']==2
    assert client.post(f"/imports/{b['id']}/confirm").status_code==422
    corrected=client.put(f"/imports/{b['id']}",json={'rows':b['rows']});assert corrected.status_code==200
    assert not corrected.json()['errors'];assert count(db)==before
    assert corrected.json()["rows"][0]["source_name"] == "csv"
    assert client.post(f"/imports/{b['id']}/confirm").status_code == 200
    opportunity = db.scalar(select(Opportunity).where(Opportunity.title == "Intern"))
    assert opportunity.source_name == "csv"
    assert [row["source"] for row in references(db, opportunity.id)] == ["csv"]

@pytest.mark.parametrize('url',['http://example.com/x','https://127.0.0.1/x','https://169.254.169.254/x','https://localhost/x','https://example.com@127.0.0.1/x','https://example.com:8000/x','file:///etc/passwd','https://jobs.ashbyhq.com.evil.test/ramp/job'])
def test_url_fetch_rejects_unsafe_and_unapproved_hosts(client,url):
    assert client.post('/imports/preview',json={'kind':'URL','url':url}).status_code==422

def test_manual_capture_does_not_fetch_linkedin(client):
    payload=manual();payload['rows'][0]['source_url']='https://www.linkedin.com/jobs/view/12345'
    with patch('httpx.get',side_effect=AssertionError('must not fetch')):
        result=client.post('/imports/preview',json=payload)
    assert result.status_code==200
    assert result.json()['rows'][0]['metadata']['official_source'] is False

def test_company_bulk_preview_and_disable(client):
    b=client.post('/imports/preview',json={'kind':'COMPANIES','csv_text':'name,board_provider,board_identifier\nFixture,lever,fixture\n'}).json()
    assert client.get('/watchlist').json()==[]
    assert client.post(f"/imports/{b['id']}/confirm").status_code==200
    c=client.get('/watchlist').json()[0]
    payload={k:c[k] for k in ['name','website','careers_url','board_provider','board_identifier','location','industry','check_frequency_minutes']};payload['watch_enabled']=False
    assert client.put(f"/watchlist/{c['id']}",json=payload).status_code==200
    assert client.post(f"/watchlist/{c['id']}/check").status_code==409

def test_disabled_cooldown_and_concurrent_claim(db):
    row=ensure_source(db,'ashby');row.enabled=False;db.flush()
    with pytest.raises(SourceUnavailable,match='disabled'):
        with controlled(db,'ashby'):pass
    row.enabled=True;row.lease_until=datetime.now(timezone.utc)+timedelta(minutes=5);db.flush()
    with pytest.raises(SourceUnavailable,match='already running'):
        with controlled(db,'ashby'):pass

def test_budget_prevents_second_request(db):
    row=ensure_source(db,'ashby');row.requests_per_minute=1;db.flush()
    response=httpx.Response(200,json={'jobs':[]},request=httpx.Request('GET','https://example.com'))
    with patch('httpx.get',return_value=response) as fetch:
        with controlled(db,'ashby'):
            get('https://example.com')
            with pytest.raises(SourceUnavailable,match='budget'):get('https://example.com')
        assert fetch.call_count==1

def test_retry_after_deferred_and_metrics(db):
    response=httpx.Response(429,headers={'retry-after':'120'},request=httpx.Request('GET','https://example.com'))
    with patch('httpx.get',return_value=response),patch('time.sleep') as sleep:
        with controlled(db,'ashby') as ctx:
            with pytest.raises(SourceUnavailable) as err:get('https://example.com')
            assert err.value.state=='RATE_LIMITED';assert ctx.metrics['rate_limit_events']==1
        sleep.assert_not_called()
    assert retry_after('invalid')==0

def test_transient_retry_is_bounded_and_auth_not_retried(db):
    responses=[httpx.Response(s,request=httpx.Request('GET','https://example.com')) for s in [503,200,401]]
    with patch('httpx.get',side_effect=responses) as fetch,patch('time.sleep') as pause:
        with controlled(db,'ashby') as ctx:
            assert get('https://example.com').status_code==200
            assert ctx.metrics['retries']==1
            with pytest.raises(SourceUnavailable) as error:get('https://example.com')
            assert error.value.state=='AUTHENTICATION_REQUIRED'
        assert fetch.call_count==3
        pause.assert_called_once()
        assert 1<=pause.call_args.args[0]<=1.3


def test_timeout_counts_as_an_attempt_without_exceeding_the_budget(db):
    row = ensure_source(db, "ashby")
    row.requests_per_minute = 1
    row.retries = 0
    with patch("httpx.get", side_effect=httpx.ReadTimeout("synthetic timeout")) as fetch:
        with controlled(db, "ashby") as ctx:
            with pytest.raises(SourceUnavailable, match="connection failed"):
                get("https://example.org/jobs")
            with pytest.raises(SourceUnavailable, match="budget"):
                get("https://example.org/jobs")
            assert ctx.metrics["requests"] == 1
            assert ctx.metrics["retries"] == 0
            fetch.assert_called_once()

def test_circuit_breaker_persists_failure_and_allows_later_recovery(db):
    row=ensure_source(db,'ashby');row.failure_threshold=1;db.flush()
    with patch('app.services.discovery._run_source',return_value=__import__('app.discovery.models',fromlist=['IngestionResult']).IngestionResult(source_name='ashby',raw_count=0,ingested=0,duplicates_skipped=0,companies_created=0,errors=['fixture unavailable'])):
        run_source(db,'ashby')
    assert row.failures==1 and row.cooldown_until
    assert run_source(db,'ashby').errors
    row.cooldown_until=datetime.now(timezone.utc)-timedelta(seconds=1);db.flush()
    with controlled(db,'ashby'):pass

@pytest.mark.parametrize('provider,job',[
 ('lever',{'id':'a','text':'Engineering Intern','hostedUrl':'https://jobs.lever.co/fixture/a','categories':{'location':'Chennai'},'descriptionPlain':'Test description'}),
 ('ashby',{'id':'a','title':'Research Intern','jobUrl':'https://jobs.ashbyhq.com/fixture/a','location':'Remote','isRemote':True,'descriptionPlain':'Test description'}),
 ('smartrecruiters',{'id':'123','name':'Engineering Intern','location':{'city':'Chennai','country':'in'},'jobAd':{'sections':{'jobDescription':{'text':'Test description'}}}}),
])
def test_provider_parse_preserves_source_identity(provider,job):
    row=parse_job(provider,'fixture','Fixture',job)
    assert row.company_name=='Fixture';assert row.external_id=='fixture:'+job['id'];assert row.metadata['official_source'];assert row.description=='Test description'

def test_feed_rejects_entities():
    response=httpx.Response(200,content=b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///x">]><rss/>',request=httpx.Request('GET','https://example.com'))
    with patch('app.discovery.adapters.public_feed.get',return_value=response):
        with pytest.raises(ValueError,match='Unsafe'):PublicFeedAdapter().discover()

def test_multi_source_identity_retains_references_and_conflicts(db):
    def row(source,amount):return RawOpportunity(source_name=source,external_id=source+'-1',source_url='https://example.com/jobs/same',title='Engineering Intern',company_name='Fixture',description=f'Stipend INR {amount} per month. Chennai. Starts December 2026.',metadata={'official_source':True})
    ingest(db,normalize_all([row('lever',12000)]));ingest(db,normalize_all([row('ashby',20000)]))
    opp=db.scalar(select(Opportunity).where(Opportunity.title=='Engineering Intern'))
    assert len(references(db,opp.id))==2
    assert opp.compensation_verification=='CONFLICTED'
    assert not opp.intelligence['recommended']

def test_source_policies_auth_and_history(client):
    assert client.patch('/sources/remotive',json={'requests_per_hour':100}).status_code==422
    assert client.post('/sources/linkedin/check').json()['errors']
    sources=client.get('/sources');assert sources.status_code==200,sources.text
    assert next(s for s in sources.json() if s['key']=='jobstep')['source_url']=='https://www.jobstep.io/en'
    assert client.get('/sources/history').status_code==200


@pytest.mark.parametrize("source,setting,payload", [
    ("arbeitnow", "arbeitnow_api_url", {"data": []}),
    ("remotive", "remotive_api_url", {"jobs": []}),
    ("himalayas", "himalayas_search_url", {"jobs": []}),
])
def test_discovery_uses_configured_public_feed_endpoint(client, monkeypatch, source, setting, payload):
    from app.core.config import get_settings

    endpoint = f"http://127.0.0.1:18104/{source}"
    monkeypatch.setattr(get_settings(), setting, endpoint)
    response = httpx.Response(200, json=payload, request=httpx.Request("GET", endpoint))
    with patch("httpx.get", return_value=response) as fetch:
        result = client.post(f"/sources/{source}/check")
    assert result.status_code == 200
    assert result.json()["errors"] == []
    assert fetch.call_count == 1 and fetch.call_args.args[0] == endpoint

def test_manual_cannot_impersonate_a_verified_provider(client):
    payload=manual();payload['rows'][0].update(source_name='greenhouse',metadata={'official_source':True})
    b=client.post('/imports/preview',json=payload).json()
    assert b['rows'][0]['source_name']=='manual'
    assert b['rows'][0]['metadata']['official_source'] is False
    assert b['extracted'][0]['verification_status']=='USER_SUPPLIED'

def test_preview_obeys_disabled_source_without_network(client,db):
    row=ensure_source(db,'lever');row.enabled=False;db.flush()
    with patch('httpx.get',side_effect=AssertionError('No external fetch permitted')):
        response=client.get('/discovery/sources/lever/preview')
    assert response.status_code==200
    assert 'disabled' in response.json()['errors'][0]

def test_confirm_retains_batch_lock_until_records_and_status_commit(client,db):
    from app.models.discovery_source import ImportBatch
    b=client.post('/imports/preview',json=manual()).json()
    from app.services.discovery import ingest as actual_ingest
    def checked_ingest(*args,**kwargs):
        assert kwargs['commit'] is False
        assert db.get(ImportBatch,b['id']).status=='PREVIEW'
        return actual_ingest(*args,**kwargs)
    with patch('app.api.routes.source_workspace.ingest',side_effect=checked_ingest):
        assert client.post(f"/imports/{b['id']}/confirm").status_code==200
    assert db.get(ImportBatch,b['id']).status=='CONFIRMED'

def test_two_concurrent_confirmations_save_once_in_disposable_database():
    """Independent committed sessions exercise the actual PostgreSQL row lock."""
    from concurrent.futures import ThreadPoolExecutor
    from uuid import uuid4
    from fastapi import HTTPException
    from sqlalchemy.orm import Session
    from sqlalchemy import delete
    from app.db.session import engine
    from app.models.discovery_source import ImportBatch
    from app.models.opportunity_evidence import OpportunityEvidence
    from app.models.company import Company
    from app.api.routes.source_workspace import confirm
    assert engine.url.database.endswith('_test') and engine.url.port==55439
    suffix=uuid4().hex;url='https://example.com/concurrent/'+suffix;company='Disposable concurrency fixture '+suffix
    with Session(engine) as session:
        batch=ImportBatch(kind='MANUAL',rows=[{'source_name':'manual','title':'Isolated Intern','company_name':company,'source_url':url}],errors=[],summary={})
        session.add(batch);session.commit();identifier=batch.id
    def worker():
        with Session(engine) as session:
            try:return confirm(identifier,session)['status']
            except HTTPException as error:return error.status_code
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:worker(),range(2)))
        assert sorted(map(str,results))==['409','CONFIRMED']
        with Session(engine) as session:
            assert session.scalar(select(func.count()).select_from(Opportunity).where(Opportunity.source_url==url))==1
    finally:
        with Session(engine) as session:
            ids=list(session.scalars(select(Opportunity.id).where(Opportunity.source_url==url)))
            session.execute(delete(OpportunityEvidence).where(OpportunityEvidence.opportunity_id.in_(ids)))
            session.execute(delete(Opportunity).where(Opportunity.id.in_(ids)))
            session.execute(delete(Company).where(Company.name==company))
            session.execute(delete(ImportBatch).where(ImportBatch.id==identifier));session.commit()

def test_duplicate_review_preserves_both_records(client,db):
    payload=manual();first=client.post('/imports/preview',json=payload).json();client.post(f"/imports/{first['id']}/confirm")
    payload['rows'][0]['source_url']='https://example.com/jobs/other';payload['rows'][0]['title']='Another test internship'
    second=client.post('/imports/preview',json=payload).json();client.post(f"/imports/{second['id']}/confirm")
    from app.models.opportunity_evidence import OpportunityEvidence
    rows=list(db.scalars(select(Opportunity).order_by(Opportunity.id.desc()).limit(2)))
    review=OpportunityEvidence(opportunity_id=rows[0].id,source='manual',evidence_type='possible_duplicate',content=json.dumps({'candidate_id':rows[1].id,'state':'REVIEW','similarity':.8}))
    db.add(review);db.flush();before=count(db)
    result=client.post(f'/duplicate-review/{review.id}',json={'decision':'CONFIRMED_DUPLICATE'})
    assert result.status_code==200
    assert count(db)==before
    assert db.get(Opportunity,rows[0].id).requirements['duplicate_of']==rows[1].id

def test_expected_cooldown_does_not_raise_failure_alarm(db):
    from app.models.automation_run import AutomationRun
    from app.models.notification import Notification
    row=ensure_source(db,'ashby');row.cooldown_until=datetime.now(timezone.utc)+timedelta(hours=1);db.flush()
    before=db.scalar(select(func.count()).select_from(Notification))
    with patch('httpx.get',side_effect=AssertionError('Cooldown must not fetch')):
        result=run_source(db,'ashby')
    run=db.scalar(select(AutomationRun).where(AutomationRun.source_key=='ashby').order_by(AutomationRun.id.desc()))
    assert result.errors
    assert run.status=='RATE_LIMITED' and run.sources_failed==0
    assert db.scalar(select(func.count()).select_from(Notification))==before
    assert row.failures==0

def test_scheduler_respects_company_frequency_and_manual_check_can_override(db):
    from app.models.company import Company
    from app.services.source_control import adapter_for,scheduled_checks
    now=datetime.now(timezone.utc)
    db.add_all([Company(name='Due fixture',board_provider='lever',board_identifier='duefixture',watch_enabled=True,check_frequency_minutes=60,last_checked_at=now-timedelta(hours=2)),Company(name='Recent fixture',board_provider='lever',board_identifier='recentfixture',watch_enabled=True,check_frequency_minutes=1440,last_checked_at=now)])
    db.flush()
    with scheduled_checks():
        adapter=adapter_for(db,'lever');assert [b['board_identifier'] for b in adapter.boards]==['duefixture']
    assert len(adapter_for(db,'lever').boards)==2

def test_scheduled_company_not_due_skips_without_fetch_or_failure(db):
    from app.models.company import Company
    from app.models.automation_run import AutomationRun
    from app.services.source_control import scheduled_checks
    db.add(Company(name='Recently checked fixture',board_provider='lever',board_identifier='recentfixture',watch_enabled=True,last_checked_at=datetime.now(timezone.utc)))
    db.flush()
    with scheduled_checks(),patch('httpx.get',side_effect=AssertionError('No request is due')):
        result=run_source(db,'lever')
    assert result.errors
    run=db.scalar(select(AutomationRun).where(AutomationRun.source_key=='lever').order_by(AutomationRun.id.desc()))
    assert run.status=='SKIPPED' and run.metrics['state']=='NOT_DUE' and run.sources_failed==0

def test_automation_dry_run_cannot_bypass_disabled_source(db):
    from app.automation.engine import _dry_run_source
    row=ensure_source(db,'arbeitnow');row.enabled=False;db.flush()
    with patch('httpx.get',side_effect=AssertionError('Disabled source must not fetch')):
        result=_dry_run_source(db,'arbeitnow',None)
    assert not result.success and 'disabled' in result.errors[0]
