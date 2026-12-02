"""Phase 3 synthetic QA content lives only in the guarded test database/vault."""
from io import BytesIO
from zipfile import ZipFile
from datetime import datetime,timedelta,timezone
import json
import pytest
from app.core.config import get_settings
from app.models.profile import Profile
from app.models.company import Company
from app.models.opportunity import Opportunity
from app.models.application import Application,Action
from app.models.resume import ResumeClaim,ResumeDocument,ResumeVersion,ResumeExport
from app.models.skill import Skill
from app.resume import storage,render,intelligence as intel,github

TEXT=['QA Candidate','qa.candidate@example.org','Chennai, India','Education','QA Institute of Technology','B.Tech in Computer Science Engineering','Expected graduation 2027','Skills','Python, FastAPI, PostgreSQL, JavaScript','Projects','QA Sensor Pipeline | Academic prototype','- I built a Python prototype with FastAPI for a team of 3.','- Tested 12 synthetic inputs; no production deployment.','https://github.com/qa-fixture/pipeline','Certifications','QA Course Completion — synthetic test fixture']

def pdf_data(lines=None):
    from reportlab.pdfgen import canvas
    out=BytesIO();c=canvas.Canvas(out,pagesize=(595.276,841.89));y=805
    for line in lines or TEXT:c.drawString(36,y,line.replace('—','-'));y-=20
    c.save();return out.getvalue()

def docx_data():
    from docx import Document
    out=BytesIO();doc=Document()
    for line in TEXT:doc.add_paragraph(line)
    doc.save(out);return out.getvalue()

@pytest.fixture
def resume_env(db,tmp_path,monkeypatch):
    monkeypatch.setattr(get_settings(),'resume_storage_dir',str(tmp_path/'private-vault'))
    monkeypatch.setattr(get_settings(),'resume_external_ai_allowed',False)
    p=Profile(name='QA Candidate',email='qa.original@example.org',graduation_year=2028);db.add(p);db.flush();return p

def upload(client,format='pdf',data=None):
    response=client.post('/resumes/upload',files={'file':('qa-resume.'+format,data or (pdf_data() if format=='pdf' else docx_data()),storage.PDF if format=='pdf' else storage.DOCX)})
    assert response.status_code==200,response.text
    id=response.json()['id'];r=client.get(f'/resumes/documents/{id}');assert r.status_code==200,r.text;return r.json()

def confirm_all(client,detail):
    for c in detail['claims']:
        r=client.patch(f"/resumes/claims/{c['id']}",json={'status':'USER_CONFIRMED'});assert r.status_code==200,r.text

def draft(client,detail,template='minimal',op=None):
    r=client.post(f"/resumes/documents/{detail['document']['id']}/versions",json={'template':template,'label':'Synthetic QA only','opportunity_id':op});assert r.status_code==200,r.text;return r.json()

@pytest.mark.parametrize('format',['pdf','docx'])
def test_upload_evidence_provenance_and_immutable_original(client,db,resume_env,format):
    data=pdf_data() if format=='pdf' else docx_data();detail=upload(client,format,data)
    assert len(detail['claims'])>=10
    assert all(c['original_text'] and c['source_identifier'] and 0<=c['confidence']<=1 and c['status']!='USER_CONFIRMED' for c in detail['claims'])
    assert any(c['field']=='identity.email' for c in detail['claims'])
    assert client.get(f"/resumes/documents/{detail['document']['id']}/original").content==data
    assert db.get(Profile,resume_env.id).email=='qa.original@example.org'
    again=upload(client,format,data);assert again['document']['id']==detail['document']['id']
    assert 'storage_key' not in detail['document']
    assert detail['document']['page_count']==(1 if format=='pdf' else None)

@pytest.mark.parametrize('name,mime,data',[
 ('resume.exe',storage.PDF,b'%PDF-unsafe'),('resume.pdf','text/html',b'%PDF-unsafe'),('resume.pdf',storage.PDF,b'<html>bad</html>'),('resume.docx',storage.DOCX,b'PK\x03\x04broken'),('resume.doc',storage.DOCX,b'anything'),('resume.pdf',storage.PDF,b''),
])
def test_bad_uploads_rejected(client,resume_env,name,mime,data):
    r=client.post('/resumes/upload',files={'file':(name,data,mime)});assert r.status_code==422
    assert client.get('/resumes').json()['documents']==[]

def test_oversize_is_bounded(client,resume_env,monkeypatch):
    monkeypatch.setattr(get_settings(),'resume_max_upload_mb',1)
    assert client.post('/resumes/upload',files={'file':('a.pdf',b'%PDF-'+b'x'*1_048_576,storage.PDF)}).status_code==413
    # The ASGI boundary rejects large bodies before multipart spooling/parsing.
    assert client.post('/resumes/upload',content=b'x'*1_400_000,headers={'Content-Type':'multipart/form-data; boundary=test'}).status_code==413

@pytest.mark.parametrize('entry,content',[
 ('word/vbaProject.bin',b'x'),('word/embeddings/object.exe',b'x'),('../outside',b'x'),('word/document.xml',b'<!DOCTYPE x><x/>'),('word/_rels/document.xml.rels',b'<Relationships><Relationship TargetMode="External" Type="externalImage" Target="http://127.0.0.1/"/></Relationships>'),
])
def test_active_docx_and_traversal_rejected(entry,content):
    out=BytesIO()
    with ZipFile(out,'w') as z:
        z.writestr('[Content_Types].xml','<Types/>')
        if entry!='word/document.xml':z.writestr('word/document.xml','<document/>')
        z.writestr(entry,content)
    with pytest.raises(ValueError):storage.validate(out.getvalue(),'a.docx',storage.DOCX)

@pytest.mark.parametrize('key',['../secret.pdf','abcd.pdf','0'*32+'.exe','C:/secret.pdf'])
def test_opaque_path_guard(resume_env,key):
    with pytest.raises(ValueError):storage.file_path(key)

def test_scanner_failure_and_timeout_fail_closed(resume_env,monkeypatch):
    monkeypatch.setattr(get_settings(),'resume_clamscan_path','scanner')
    class Result:returncode=1
    monkeypatch.setattr(storage.subprocess,'run',lambda *a,**k:Result())
    with pytest.raises(ValueError,match='rejected'):storage.scanner('unused')

def test_parse_timeout_safe(resume_env,monkeypatch):
    def timeout(*args,**kwargs):raise storage.subprocess.TimeoutExpired('private',1)
    monkeypatch.setattr(storage.subprocess,'run',timeout)
    key=storage.save(b'%PDF-','pdf')
    with pytest.raises(ValueError):storage.parse_file(key,storage.PDF)

def test_scanned_pdf_controlled_needs_ocr(client,resume_env):
    from reportlab.pdfgen import canvas
    out=BytesIO();c=canvas.Canvas(out);c.rect(20,20,100,100);c.showPage();c.save()
    detail=upload(client,data=out.getvalue());assert detail['document']['status']=='NEEDS_OCR';assert not detail['claims']

def test_encrypted_pdf_rejected(client,resume_env):
    from pypdf import PdfWriter,PdfReader
    writer=PdfWriter();writer.append(PdfReader(BytesIO(pdf_data())));writer.encrypt('test-only');out=BytesIO();writer.write(out)
    assert client.post('/resumes/upload',files={'file':('locked.pdf',out.getvalue(),storage.PDF)}).status_code==422

def test_profile_conflicts_require_confirmation(client,db,resume_env):
    detail=upload(client);id=detail['document']['id'];year=next(c for c in detail['claims'] if c['field'].endswith('graduation_year'))
    assert any(r['conflict'] for r in detail['reconciliation'])
    assert client.post(f'/resumes/documents/{id}/reconcile',json={'claim_ids':[year['id']]}).status_code==422
    assert client.patch(f"/resumes/claims/{year['id']}",json={'status':'USER_CONFIRMED'}).status_code==200
    assert client.post(f'/resumes/documents/{id}/reconcile',json={'claim_ids':[year['id']]}).status_code==200
    assert db.get(Profile,resume_env.id).graduation_year==2027

def test_skills_aliases_context_and_no_inferred_proficiency(client,db,resume_env):
    detail=upload(client);skills=detail['analysis']['skills'];assert any(s['name']=='javascript' for s in skills)
    assert all(s['proficiency']=='NOT_ASSESSED' for s in skills)
    c=next(c for c in detail['claims'] if c['field'].startswith('skills.') and c['value']=='python')
    client.patch(f"/resumes/claims/{c['id']}",json={'status':'USER_CONFIRMED','proficiency':'INTERMEDIATE'})
    r=client.post(f"/resumes/documents/{detail['document']['id']}/reconcile",json={'claim_ids':[c['id']]});assert r.status_code==200,r.text
    assert db.query(Skill).filter_by(profile_id=resume_env.id,name='python').one().proficiency==3

@pytest.mark.parametrize('status',['ANSWERED','LATER','NOT_APPLICABLE','DECLINED'])
def test_question_states_idempotent_attention(client,db,resume_env,status):
    detail=upload(client);q=detail['questions'][0]
    for _ in range(2):assert client.post(f"/resumes/questions/{q['id']}",json={'status':status,'answer':'QA confirmed detail' if status=='ANSWERED' else None}).status_code==200
    assert db.query(Action).filter_by(entity_type='resume_document',entity_id=detail['document']['id']).count()==1

@pytest.mark.parametrize('proposed',[
 'Built a production service used by 1000 customers.',
 'Built a Python prototype with FastAPI for a team of 30.',
 'Built a Python production system with FastAPI for a team of 3.',
 'Tested 12 synthetic inputs; production deployment.',
 'Expert in Python, FastAPI, PostgreSQL, JavaScript',
])
def test_truth_guard_rejects_fabrication(proposed):
    assert not intel.safe_rewrite('I built a Python prototype with FastAPI for a team of 3.',proposed)

@pytest.mark.parametrize('original,proposed',[('candidate@example.org','Candidate@example.org'),('https://github.com/qa/Repository','https://github.com/qa/repository')])
def test_contact_and_url_case_is_preserved_exactly(original,proposed):
    assert not intel.safe_rewrite(original,proposed)

def test_complete_workflow_review_approval_restore_revoke_and_delete(client,db,resume_env):
    detail=upload(client);confirm_all(client,detail)
    company=Company(name='Isolated QA Company');db.add(company);db.flush()
    op=Opportunity(company_id=company.id,type='INTERNSHIP',title='Python FastAPI intern',description='Python FastAPI and Kubernetes',match_score=42);db.add(op);db.flush();application=Application(opportunity_id=op.id);db.add(application);db.flush()
    result=client.get(f"/resumes/documents/{detail['document']['id']}/match/{op.id}").json();assert 'python' in result['matched_keywords'];assert 'kubernetes' in result['missing_keywords'];assert db.get(Opportunity,op.id).match_score==42
    v=draft(client,detail,op=op.id)
    assert client.post(f"/resumes/versions/{v['id']}/export",json={'format':'pdf'}).status_code==422
    if v['changes']:
        assert client.post(f"/resumes/versions/{v['id']}/approve").status_code==422
        edits=[{'claim_id':c['claim_id'],'decision':'ACCEPT'} for c in v['changes']]
        assert client.patch(f"/resumes/versions/{v['id']}",json={'edits':edits}).status_code==200
    assert client.post(f"/resumes/versions/{v['id']}/approve").status_code==200
    assert client.patch(f"/resumes/versions/{v['id']}",json={'edits':[]}).status_code==422
    preview=client.post(f"/resumes/versions/{v['id']}/preview",json={'format':'pdf'});assert preview.status_code==200,preview.text;assert preview.headers['x-page-count']=='1'
    e=client.post(f"/resumes/versions/{v['id']}/export",json={'format':'pdf'});assert e.status_code==200,e.text;e=e.json();assert e['validation']['text_extraction_verified'];assert e['validation']['a4']
    assert client.get(f"/resumes/exports/{e['id']}").content.startswith(b'%PDF-')
    assert client.post(f"/resumes/versions/{v['id']}/attach",json={'application_id':application.id}).status_code==200
    assert application.status=='NOT_APPLIED'
    restored=client.post(f"/resumes/versions/{v['id']}/restore");assert restored.status_code==200;copy=restored.json();assert copy['parent_id']==v['id'] and copy['status']=='DRAFT'
    assert client.get(f"/resumes/versions/{v['id']}/compare/{copy['id']}").json()['changes']==[]
    cid=v['items'][0]['claim_id'];client.patch(f'/resumes/claims/{cid}',json={'status':'REJECTED'})
    assert client.get(f"/resumes/exports/{e['id']}").status_code==422
    assert client.delete(f"/resumes/documents/{detail['document']['id']}").status_code==200
    assert not db.query(ResumeClaim).filter_by(document_id=detail['document']['id']).count()
    assert not list(storage.root().iterdir())
    assert db.get(Profile,resume_env.id)

@pytest.mark.parametrize('template',list(intel.TEMPLATES))
def test_five_templates_pdf_docx_actual_pagination(client,resume_env,template):
    detail=upload(client);confirm_all(client,detail);v=draft(client,detail,template)
    for c in v['changes']:client.patch(f"/resumes/versions/{v['id']}",json={'edits':[{'claim_id':c['claim_id'],'decision':'REJECT'}]})
    assert client.post(f"/resumes/versions/{v['id']}/approve").status_code==200
    for format in ['pdf','docx']:
        r=client.post(f"/resumes/versions/{v['id']}/export",json={'format':format});assert r.status_code==200,r.text
        assert r.json()['validation']['page_count']==1
        assert r.json()['validation']['page_count_verified']

def test_overflow_is_not_silently_cropped(resume_env):
    from types import SimpleNamespace
    v=SimpleNamespace(items=[{'category':'projects','field':f'projects.0.bullet','text':f'Test record {i}: '+'word '*40,'included':True} for i in range(80)],section_order=['projects'])
    with pytest.raises(ValueError,match='pages'):render.generate(v,'pdf')

def test_authorization_and_owner_boundary(client,db,resume_env):
    detail=upload(client);other=Profile(name='Other QA',email='qa.other@example.org');db.add(other);db.flush()
    d=ResumeDocument(profile_id=other.id,kind='RESUME',filename='other.pdf',sha256='x'*64,status='PARSED');db.add(d);db.flush()
    assert client.get(f'/resumes/documents/{d.id}').status_code==404
    assert client.delete(f'/resumes/documents/{d.id}').status_code==404
    assert client.get('/resumes',headers={'Authorization':'Bearer invalid'}).status_code==401

def test_expiry_blocks_use_but_allows_delete(client,db,resume_env):
    detail=upload(client);d=db.get(ResumeDocument,detail['document']['id']);d.expires_at=datetime.now(timezone.utc)-timedelta(days=1);db.flush()
    assert client.get(f'/resumes/documents/{d.id}').status_code==410
    assert client.delete(f'/resumes/documents/{d.id}').status_code==200

def test_external_ai_requires_both_controls_and_current_destination(client,resume_env,monkeypatch):
    detail=upload(client);confirm_all(client,detail);v=draft(client,detail)
    def forbidden(*a,**k):raise AssertionError('Provider must not be instantiated without consent')
    monkeypatch.setattr('app.api.routes.ai_insight._get_ai_provider',forbidden)
    assert client.post(f"/resumes/versions/{v['id']}/ai-suggest").json()['mode']=='LOCAL'
    assert client.put(f"/resumes/documents/{detail['document']['id']}/ai-consent",json={'consent':True,'destination':'https://wrong.example'}).status_code==422

def test_github_requires_selected_public_authorization(client,resume_env,monkeypatch):
    def forbidden(*a,**k):raise AssertionError('No request before consent')
    monkeypatch.setattr(github,'request',forbidden)
    assert client.post('/resumes/github/inspect',json={'login':'qa','repository':'repo','consent':False}).status_code==422

@pytest.mark.parametrize('value',['..','../private','user/repo','x?token=secret','https://github.com/qa'])
def test_github_identifiers_restrict_host_paths(value):
    with pytest.raises(ValueError):github.identifier(value)

def test_manual_evidence_requires_explicit_attestation(client,resume_env):
    detail=upload(client);id=detail['document']['id'];body={'field':'projects.0.bullet','value':'Tested 4 synthetic examples.','source_identifier':'QA laboratory notes','original_text':'Tested 4 synthetic examples.','confirmed':False}
    assert client.post(f'/resumes/documents/{id}/evidence',json=body).status_code==422
    body['confirmed']=True;r=client.post(f'/resumes/documents/{id}/evidence',json=body);assert r.status_code==200,r.text;assert r.json()['source_kind']=='USER_DESCRIPTION'
    assert client.post(f'/resumes/documents/{id}/evidence',json=body).json()['id']==r.json()['id']

def test_ai_fabrication_is_discarded_even_with_both_controls(client,resume_env,monkeypatch):
    detail=upload(client);confirm_all(client,detail);v=draft(client,detail);destination=client.get('/resumes').json()['capabilities']['ai_destination']
    monkeypatch.setattr(get_settings(),'resume_external_ai_allowed',True)
    assert client.put(f"/resumes/documents/{detail['document']['id']}/ai-consent",json={'consent':True,'destination':destination}).status_code==200
    class Provider:
        async def suggest_resume_edits(self,claims):
            assert all('@' not in c['text'] and 'http' not in c['text'] for c in claims)
            return {'changes':[{'claim_id':claims[0]['claim_id'],'proposed_text':'Expert engineer with 10 years at Google','reason':'Malicious unsupported claim'}]}
    monkeypatch.setattr('app.api.routes.ai_insight._get_ai_provider',lambda:Provider())
    result=client.post(f"/resumes/versions/{v['id']}/ai-suggest");assert result.status_code==200;assert result.json()['mode']=='LOCAL'
    assert client.get(f"/resumes/versions/{v['id']}").json()['changes']==v['changes']

def test_github_public_observations_keep_commit_and_do_not_confirm_authorship(client,db,resume_env,monkeypatch):
    import base64
    def response(path):
        if path.endswith('/commits?per_page=1'):return [{'sha':'a'*40}]
        if '/contents?' in path:return [{'name':'README.md','type':'file','size':70}]
        if '/contents/README.md?' in path:return {'sha':'b'*40,'content':base64.b64encode(b'Python FastAPI prototype. Planned deployment, not completed.').decode()}
        if path.endswith('/languages'):return {'Python':150}
        return {'private':False,'fork':True}
    monkeypatch.setattr(github,'request',response)
    r=client.post('/resumes/github/inspect',json={'login':'qa','repository':'public','consent':True});assert r.status_code==200,r.text
    d=client.get(f"/resumes/documents/{r.json()['id']}").json();assert d['parsed']['repository']['commit']=='a'*40
    assert all(c['status']=='REQUIRES_CONFIRMATION' and c['proficiency']=='NOT_ASSESSED' for c in d['claims'])
    assert all(c['details']['contribution']=='UNKNOWN' for c in d['claims'])

def test_profile_import_remains_pending(client,resume_env):
    detail=upload(client);id=detail['document']['id'];r=client.post(f'/resumes/documents/{id}/profile-evidence');assert r.status_code==200
    claims=client.get(f'/resumes/documents/{id}').json()['claims'];assert all(c['status']=='REQUIRES_CONFIRMATION' for c in claims if c['source_kind']=='PROFILE')

def test_pdf_javascript_open_action_rejected(client,resume_env):
    from pypdf import PdfReader,PdfWriter
    writer=PdfWriter();writer.append(PdfReader(BytesIO(pdf_data())));writer.add_js("app.alert('unsafe QA payload')");out=BytesIO();writer.write(out)
    assert client.post('/resumes/upload',files={'file':('active.pdf',out.getvalue(),storage.PDF)}).status_code==422

def test_export_orders_name_first_and_removes_derived_education_repetition(resume_env):
    from types import SimpleNamespace
    items=[{'category':'identity','field':'identity.email','text':'qa@example.org'},{'category':'identity','field':'identity.name','text':'QA Candidate'},{'category':'education','field':'education.0.degree','text':'B.Tech'},{'category':'education','field':'education.0.text','text':'B.Tech in Computer Science'}]
    result=render.blocks(SimpleNamespace(items=items,section_order=['identity','education']))
    assert result[0]==('name','QA Candidate')
    assert ('text','B.Tech') not in result

def test_export_keeps_group_context_ahead_of_ranked_bullets():
    from types import SimpleNamespace

    items = [
        {'category': 'projects', 'field': 'projects.1.bullet', 'text': 'Built the matching prototype.'},
        {'category': 'projects', 'field': 'projects.0.title', 'text': 'Earlier project'},
        {'category': 'projects', 'field': 'projects.1.title', 'text': 'Relevant prototype'},
        {'category': 'projects', 'field': 'projects.1.bullet', 'text': 'Documented sample inputs.'},
        {'category': 'experience', 'field': 'experience.0.bullet', 'text': 'Reviewed the reference notes.'},
        {'category': 'experience', 'field': 'experience.0.organization', 'text': 'Training Lab'},
        {'category': 'experience', 'field': 'experience.0.role', 'text': 'Documentation Intern'},
    ]
    version = SimpleNamespace(items=items, section_order=['projects', 'experience'])

    assert render.blocks(version) == [
        ('heading', 'Projects'),
        ('text', 'Relevant prototype'),
        ('bullet', 'Built the matching prototype.'),
        ('bullet', 'Documented sample inputs.'),
        ('text', 'Earlier project'),
        ('heading', 'Experience'),
        ('text', 'Documentation Intern'),
        ('text', 'Training Lab'),
        ('bullet', 'Reviewed the reference notes.'),
    ]

def test_linked_evidence_revocation_and_source_deletion_purge_derivatives(client,db,resume_env):
    source=upload(client);target=upload(client,'docx');cid=next(c['id'] for c in source['claims'] if c['field']=='skills.python')
    path=f"/resumes/documents/{target['document']['id']}/link-evidence"
    assert client.post(path,json={'claim_ids':[cid]}).status_code==422
    client.patch(f'/resumes/claims/{cid}',json={'status':'USER_CONFIRMED'})
    r=client.post(path,json={'claim_ids':[cid]});assert r.status_code==200,r.text;linked=r.json()['added_claim_ids'][0]
    client.patch(f'/resumes/claims/{linked}',json={'status':'USER_CONFIRMED'})
    r=client.post(f"/resumes/documents/{target['document']['id']}/versions",json={'claim_ids':[linked]});assert r.status_code==200,r.text;v=r.json()
    for c in v['changes']:client.patch(f"/resumes/versions/{v['id']}",json={'edits':[{'claim_id':c['claim_id'],'decision':'REJECT'}]})
    assert client.post(f"/resumes/versions/{v['id']}/approve").status_code==200
    e=client.post(f"/resumes/versions/{v['id']}/export",json={'format':'pdf'});assert e.status_code==200,e.text
    client.patch(f'/resumes/claims/{cid}',json={'status':'REJECTED'})
    assert client.get(f"/resumes/exports/{e.json()['id']}").status_code==422
    assert client.delete(f"/resumes/documents/{source['document']['id']}").status_code==200
    assert db.get(ResumeClaim,linked) is None
    assert db.get(ResumeVersion,v['id']) is None
    assert db.get(ResumeDocument,target['document']['id']) is not None

def test_conflicting_confirmed_single_values_require_explicit_selection(client,resume_env):
    detail=upload(client);confirm_all(client,detail);id=detail['document']['id']
    r=client.post(f'/resumes/documents/{id}/evidence',json={'field':'identity.name','value':'Different QA Name','source_identifier':'QA correction','original_text':'Different QA Name','confirmed':True});assert r.status_code==200
    assert client.post(f'/resumes/documents/{id}/versions',json={}).status_code==422
    good=next(c['id'] for c in detail['claims'] if c['field']=='identity.name')
    assert client.post(f'/resumes/documents/{id}/versions',json={'claim_ids':[good]}).status_code==200
