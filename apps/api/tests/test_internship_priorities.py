"""Owner priorities, uncertainty, filtering, imports and end-to-end persistence."""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select, func

from app.discovery.models import RawOpportunity
from app.discovery.normalizer import normalize
from app.models.company import Company
from app.models.opportunity import Opportunity
from app.models.opportunity_evidence import OpportunityEvidence
from app.models.profile import Profile
from app.schemas.preferences import Preferences
from app.services.discovery import ingest
from app.services.internship_intelligence import extract, evaluate, monthly_inr, remote_eligible
from app.services.internships import search, preferences, dashboard, python_rule, refresh


def record(**changes):
    data = dict(type="INTERNSHIP", title="Software Engineering Intern", description="Build Python APIs",
                department="Software Engineering", subdepartment=None, company_id=1,
                location="Chennai, India", country="India", arrangement="ONSITE", remote_scope="UNKNOWN",
                eligible_countries=[], eligibility_status="UNKNOWN", requirements={},
                joining_month="2026-12", duration_weeks=12, compensation_status="DISCLOSED",
                compensation_min=20000, compensation_currency="INR", compensation_frequency="MONTHLY",
                deadline=None, archived=False)
    data.update(changes)
    return SimpleNamespace(**data)


def store(db, **changes):
    company = db.scalar(select(Company).where(Company.name == "Priority Test Company"))
    if not company:
        company = Company(name="Priority Test Company")
        db.add(company); db.flush()
    values = vars(record(**changes)); values["company_id"] = company.id
    opp = Opportunity(**values)
    db.add(opp); db.flush()
    opp.intelligence = evaluate(opp, Preferences(), company.name)
    opp.match_score = opp.intelligence["score"]
    db.flush()
    return opp


@pytest.mark.parametrize("amount,frequency,weeks,hours,expected", [
    (10000,"MONTHLY",None,None,10000), (120000,"ANNUAL",None,None,10000),
    (3000,"WEEKLY",None,None,13000), (100,"HOURLY",None,30,13000),
    (30000,"TOTAL",13,None,10000), (30000,"TOTAL",None,None,None),
    (100,"HOURLY",None,None,None), (10000,None,None,None,None),
])
def test_compensation_units(amount,frequency,weeks,hours,expected):
    assert monthly_inr(record(compensation_min=amount, compensation_frequency=frequency, duration_weeks=weeks), Preferences(hours_per_week=hours)) == expected


def test_foreign_currency_needs_explicit_rate():
    opp = record(compensation_min=200, compensation_currency="USD")
    assert monthly_inr(opp, Preferences()) is None
    assert monthly_inr(opp, Preferences(currency_rates_to_inr={"USD":80})) == 16000


@pytest.mark.parametrize("status", ["UNKNOWN", "UNPAID", "COMMISSION_ONLY", "EQUITY_ONLY", "PAID_UNDISCLOSED"])
def test_unknown_and_non_cash_not_assumed_paid(status):
    result = evaluate(record(compensation_status=status, compensation_min=None), Preferences())
    assert not result["recommended"]


@pytest.mark.parametrize("changes,allowed", [
    ({"remote_scope":"WORLDWIDE"},True),
    ({"remote_scope":"COUNTRY_RESTRICTED","eligible_countries":["India"]},True),
    ({"remote_scope":"WORLDWIDE","eligible_countries":["United States"]},False),
    ({"remote_scope":"COUNTRY_RESTRICTED","eligible_countries":["Canada"]},False),
    ({"remote_scope":"UNKNOWN"},None),
])
def test_remote_eligibility(changes,allowed):
    assert remote_eligible(record(arrangement="REMOTE", **changes), Preferences()) is allowed


def test_ineligible_never_recommended_even_chennai_paid():
    assert not evaluate(record(eligibility_status="INELIGIBLE"), Preferences())["recommended"]


def test_chennai_preference_not_applied_to_summer():
    p=Preferences()
    for city in ["Chennai", "Bengaluru", "Hyderabad", "Mumbai", "Pune", "Noida"]:
        opp=record(location=city+", India", joining_month="2027-06")
        assert python_rule(opp,p.priority_rules[5],p)
        assert evaluate(opp,p)["components"]["location"]==10


def test_remote_company_headquarters_does_not_change_score():
    o=record(arrangement="REMOTE",remote_scope="WORLDWIDE",location="Worldwide",country=None)
    assert evaluate(o,Preferences(),"Foreign Company")["score"]==evaluate(o,Preferences(),"Indian Company")["score"]


def test_deadline_is_not_start_month():
    item=normalize(RawOpportunity(source_name="test",company_name="Company",title="Software intern",description="Apply by January 2027",deadline=datetime(2027,1,5,tzinfo=timezone.utc)))
    assert "joining_month" not in extract(item)


@pytest.mark.parametrize("title,text,month", [("Software intern January 2027","","2027-01"),("AI intern","Starts in December 2026","2026-12"),("Intern","Joining March 2027","2027-03")])
def test_explicit_joining(title,text,month):
    assert extract(normalize(RawOpportunity(source_name="test",company_name="Company",title=title,description=text)))["joining_month"]==month


def test_ai_marketing_is_not_ai_engineering():
    data=extract(normalize(RawOpportunity(source_name="test",company_name="AI Company",title="Marketing Intern",description="We are an AI startup working with AI models")))
    assert data["department"]=="Business and Operations"


def test_fulltime_job_does_not_become_internship():
    data=extract(normalize(RawOpportunity(source_name="test",company_name="Company",title="Software Engineer",opportunity_type="FULL_TIME",description="Mentor our interns. INR 1200000 annual salary")))
    assert data["type"]=="FULL_TIME"


def test_extraction_preserves_unknown_currency_period():
    data=extract(normalize(RawOpportunity(source_name="test",company_name="Company",title="Software Intern",metadata={"salary_text":"USD 3000"})))
    assert data["compensation_frequency"] is None


def test_preferences_persist_and_recalculate(client,db):
    profile=Profile(name="Preference Owner",email="priority-owner@example.com");db.add(profile);db.flush()
    opp=store(db)
    payload=Preferences(custom_interests=["Quantum chips"], departments=["Software Engineering","Cybersecurity"], minimum_monthly_inr=25000).model_dump()
    response=client.put('/preferences',json=payload)
    assert response.status_code==200,response.text
    assert client.get('/preferences').json()['preferences']['custom_interests']==["Quantum chips"]
    assert not db.get(Opportunity,opp.id).intelligence['recommended']


@pytest.mark.parametrize("change", [{"minimum_monthly_inr":-1},{"joining_months":["2027-13"]},{"min_duration_weeks":15,"max_duration_weeks":2},{"currency_rates_to_inr":{"USD":-1}},{"greenhouse_boards":["../private"]}])
def test_preference_validation(client,change):
    assert client.put('/preferences',json={**Preferences().model_dump(),**change}).status_code==422


def test_missing_profile_save_is_actionable(client):
    assert client.put('/preferences',json=Preferences().model_dump()).status_code==409


def test_recommendations_query_matches_hard_exclusions(db):
    good=store(db)
    store(db,compensation_min=5000)
    store(db,compensation_status="UNKNOWN",compensation_min=None)
    store(db,compensation_status="UNPAID",compensation_min=None)
    store(db,arrangement="REMOTE",eligible_countries=["United States"],remote_scope="COUNTRY_RESTRICTED")
    store(db,eligibility_status="INELIGIBLE")
    store(db,deadline=datetime.now(timezone.utc)-timedelta(days=1))
    result=search(db,Preferences())
    assert result['total']==1
    assert result['items'][0]['id']==good.id
    assert search(db,Preferences(),explore=True)['total']==6


def test_priority_order_and_dashboard_groups(db):
    for changes in [dict(joining_month="2027-06",location="Pune"),dict(joining_month="2027-01"),dict(joining_month="2026-12",arrangement="REMOTE",remote_scope="WORLDWIDE"),{}]:
        store(db,**changes)
    data=search(db,Preferences())
    assert [o['priority_tier'] for o in data['items']]==[1,2,3,6]
    groups=dashboard(db,Preferences())['groups']
    assert len(groups)==7
    assert next(g for g in groups if g['key']=='january')['total']==1
    assert next(g for g in groups if g['key']=='summer-india')['total']==1


def test_filter_sort_pagination_tracking(client,db):
    a=store(db,joining_month="2027-01",compensation_min=30000)
    store(db,joining_month="2027-01",compensation_min=15000)
    assert client.patch(f'/internships/{a.id}',json={'saved':True,'user_notes':'Ask about availability'}).status_code==200
    result=client.get('/internships?joining_month=2027-01&sort=stipend&page_size=1').json()
    assert result['total']==2 and result['items'][0]['id']==a.id
    assert client.get('/internships?saved=true').json()['total']==1
    assert client.get(f'/internships/{a.id}').json()['user_notes']=='Ask about availability'
    assert client.get('/internships?page=0').status_code==422
    assert client.get('/internships?sort=invalid').status_code==422


def test_end_to_end_ingestion_retains_metadata_and_deduplicates(db):
    raw=RawOpportunity(source_name='test',external_id='test-1',source_url='https://company.example/Jobs/ABC',company_name='Real source fixture',title='Software Intern January 2027',location='Chennai, India',metadata={'salary_text':'INR 20,000/month'},description='Full-time 3 months')
    assert ingest(db,[normalize(raw)]).ingested==1
    opp=db.scalar(select(Opportunity).where(Opportunity.source_url==raw.source_url))
    assert opp.compensation_min==20000 and opp.location=='Chennai, India' and opp.joining_month=='2027-01'
    assert ingest(db,[normalize(raw)]).duplicates_skipped==1
    assert db.scalar(select(func.count()).select_from(Opportunity))==1
    assert search(db,Preferences())['total']==1
    other=raw.model_copy(update={'source_name':'other','external_id':'other-1'})
    assert ingest(db,[normalize(other)]).duplicates_skipped==1
    assert db.scalar(select(func.count()).select_from(OpportunityEvidence).where(OpportunityEvidence.evidence_type=='external_id'))==2


def test_manual_url_import_blocks_ssrf(client):
    for url in ['http://127.0.0.1/private','https://localhost/private','https://boards.greenhouse.io.evil.example/a/jobs/2','https://job-boards.greenhouse.io/a/jobs/../private']:
        assert client.post('/internships/import-url',json={'url':url}).status_code==422


def test_new_endpoints_require_auth(client):
    for path in ['/preferences','/departments','/internships','/internships/dashboard']:
        assert client.get(path,headers={'Authorization':''}).status_code==401


def test_csv_import_is_atomic_and_not_official(client):
    good='company,title,source_url,location,compensation_text\nCompany,Software Intern January 2027,https://example.org/job,"Chennai, India","INR 20000 monthly"\n'
    response=client.post('/internships/import-csv',json={'content':good})
    assert response.status_code==200 and response.json()['ingested']==1
    item=client.get('/internships?explore=true').json()['items'][0]
    assert item['verification_status']=='USER_SUPPLIED'
    assert item['compensation_verification']=='USER_REPORTED'
    assert client.post('/internships/import-csv',json={'content':good+'Company,Intern,invalid\n'}).status_code==422


def test_manual_payload_cannot_assert_official_verification(client,db):
    response=client.post('/discovery/run',json=[{'source_name':'greenhouse','company_name':'Company','title':'Software Intern','metadata':{'official_source':True}}])
    assert response.status_code==200
    opp=db.scalar(select(Opportunity))
    assert opp.verification_status=='USER_SUPPLIED'


def test_greenhouse_url_import_fetches_from_fixed_api(client,monkeypatch):
    import app.discovery.adapters.greenhouse as adapter
    monkeypatch.setattr(adapter,'fetch_json',lambda path,params=None: {'id':123,'title':'Software Intern January 2027','company_name':'Source Company','absolute_url':'https://job-boards.greenhouse.io/company/jobs/123','location':{'name':'Chennai, India'},'content':'Required skills: Python. Stipend INR 20000 per month.'})
    response=client.post('/internships/import-url',json={'url':'https://job-boards.greenhouse.io/company/jobs/123'})
    assert response.status_code==200,response.text
    item=client.get('/internships').json()['items'][0]
    assert item['verification_status']=='OFFICIAL_SOURCE'
    assert item['intelligence']['missing_requirements']==['python']
    assert client.post(f"/internships/{item['id']}/reverify").json()['duplicates_skipped']==1


def test_source_failure_is_recorded_and_visible(client,db):
    from app.services.discovery import run_source
    from app.models.automation_run import AutomationRun
    result=run_source(db,'unknown_source')
    assert result.errors
    assert db.scalar(select(AutomationRun)).status=='FAILED'
    notifications=client.get('/notifications').json()
    assert any(n['notification_type']=='DISCOVERY_SOURCE_FAILURE' for n in notifications)


def test_internship_notifications_idempotent_snooze_and_dismiss(client,db):
    from app.services.notifications import sync_notifications
    from app.models.notification import Notification
    store(db,joining_month='2027-01')
    assert sync_notifications(db)['created']>=2
    assert sync_notifications(db)['created']==0
    item=db.scalar(select(Notification).where(Notification.notification_type=='JANUARY_INTERNSHIP'))
    assert client.post(f'/notifications/{item.id}/snooze?hours=24').status_code==200
    assert all(n['id']!=item.id for n in client.get('/notifications').json())
    assert client.post(f'/notifications/{item.id}/dismiss').status_code==200
    assert sync_notifications(db)['created']==0


def test_explicit_degree_and_cgpa_hard_constraints():
    result=evaluate(record(requirements={'degree':['PhD']}),Preferences(degree='B.Tech'))
    assert not result['recommended']
    assert not evaluate(record(requirements={'minimum_cgpa':8}),Preferences(cgpa=7))['recommended']


def test_spring_international_onsite_does_not_outrank_indian_summer():
    p=Preferences();r=p.priority_rules[4]
    assert not python_rule(record(joining_month='2027-03',country='United States'),r,p)


def test_department_priorities_affect_score():
    p=Preferences(department_priorities=['Cybersecurity','Software Engineering'])
    assert evaluate(record(),p)['components']['department']==19


def test_distinct_city_requisitions_are_not_collapsed():
    from app.discovery.deduplicator import deduplicate
    items=[normalize(RawOpportunity(source_name='greenhouse',external_id=str(i),company_name='Company',title='Software Intern',source_url=f'https://example.org/jobs/{i}',location=city)) for i,city in enumerate(['Seattle','Toronto','Bengaluru'])]
    assert len(deduplicate(items))==3


def test_allowing_unknown_pay_does_not_make_unpaid_paid():
    p=Preferences(allow_unknown_compensation=True,exclude_unpaid=False,payment='PAID_ONLY')
    assert not evaluate(record(compensation_status='UNPAID',compensation_min=None),p)['recommended']


def test_source_compensation_changes_notify_once(db):
    from app.models.notification import Notification
    raw=RawOpportunity(source_name='test',external_id='salary',company_name='Company',title='Software Intern',location='Chennai, India',metadata={'salary_text':'INR 10000 monthly'})
    ingest(db,[normalize(raw)])
    updated=raw.model_copy(update={'metadata':{'salary_text':'INR 25000 monthly'}})
    ingest(db,[normalize(updated)]);ingest(db,[normalize(updated)])
    assert db.scalar(select(func.count()).select_from(Notification).where(Notification.notification_type=='COMPENSATION_UPDATED'))==1


def test_saved_search_alerts_are_idempotent(db):
    from app.services.notifications import sync_notifications
    from app.models.notification import Notification
    p=Profile(name='Search owner',email='saved-alert-owner@example.com',internship_preferences=Preferences(saved_searches=[{'name':'January software','joining_month':'2027-01','q':'Software'}]).model_dump())
    db.add(p);db.flush();store(db,joining_month='2027-01')
    sync_notifications(db);sync_notifications(db)
    assert db.scalar(select(func.count()).select_from(Notification).where(Notification.notification_type=='SAVED_SEARCH_MATCH'))==1


def test_industry_preference_and_exclusion_influence_matching():
    p=Preferences(preferred_industries=['Fintech'])
    assert evaluate(record(),p,company_industry='Fintech')['components']['company']==3
    assert not evaluate(record(),Preferences(excluded_industries=['Fintech']),company_industry='Fintech')['recommended']


@pytest.mark.parametrize('kind,changes', [('REMOTE_INTERNSHIP',{'arrangement':'REMOTE','remote_scope':'WORLDWIDE'}),('PART_TIME_INTERNSHIP',{'requirements':{'schedule':'PART_TIME'}}),('FULL_TIME_INTERNSHIP',{'requirements':{'schedule':'FULL_TIME'}}),('CONTRACT_INTERNSHIP',{'requirements':{'internship_format':'CONTRACT'}})])
def test_internship_format_selections(kind,changes,db):
    p=Preferences(opportunity_types=[kind])
    opp=store(db,**changes)
    refresh(db,p)
    assert evaluate(opp,p)['recommended']
    assert search(db,p)['total']==1


def test_january_copied_listing_across_different_source_urls_has_one_canonical_row(db):
    first=RawOpportunity(source_name='board_a',external_id='a',source_url='https://board-a.example/job',company_name='Company',title='Software Intern January 2027',location='Chennai, India',description='Required skills: Python. Stipend INR 20000 monthly.')
    second=first.model_copy(update={'source_name':'board_b','external_id':'b','source_url':'https://board-b.example/job'})
    assert ingest(db,[normalize(first)]).ingested==1
    assert ingest(db,[normalize(second)]).duplicates_skipped==1
    assert db.scalar(select(func.count()).select_from(Opportunity))==1
    assert db.scalar(select(func.count()).select_from(OpportunityEvidence).where(OpportunityEvidence.evidence_type=='source_url'))==2
