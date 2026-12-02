"""Private, authenticated resume intelligence endpoints. No public file URLs."""
from datetime import datetime,timedelta,timezone
from typing import Literal
from urllib.parse import urlsplit
from fastapi import APIRouter,Depends,File,Form,UploadFile,HTTPException,Request
from fastapi.responses import Response
from fastapi.routing import APIRoute
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from app.api.deps import get_db
from app.core.config import get_settings
from app.models.resume import ResumeDocument,ResumeClaim,ResumeQuestion,ResumeVersion,ResumeExport,ResumeAudit
from app.models.opportunity import Opportunity
from app.models.application import Application
from app.resume import service as s,storage,intelligence as intel,render,github

class PrivateRoute(APIRoute):
    def get_route_handler(self):
        handler=super().get_route_handler()
        async def safe(request):
            try:return await handler(request)
            except ValueError as exc:raise HTTPException(422,str(exc)) from None
            except SQLAlchemyError:raise HTTPException(409,'Private resume operation could not be saved; no database values were logged') from None
            except HTTPException:raise
            except Exception:raise HTTPException(500,'Private document operation failed safely; resume contents were not logged') from None
        return safe

router=APIRouter(prefix='/resumes',tags=['resume-intelligence'],route_class=PrivateRoute)
class Input(BaseModel):model_config=ConfigDict(extra='forbid')
class ClaimReview(Input):
    status:Literal['USER_CONFIRMED','REJECTED','REQUIRES_CONFIRMATION']
    value:str|int|float|None=Field(default=None,max_length=None)
    proficiency:Literal['NOT_ASSESSED','BEGINNER','FAMILIAR','INTERMEDIATE','ADVANCED','EXPERT']|None=None
class Answer(Input):
    status:Literal['ANSWERED','LATER','NOT_APPLICABLE','DECLINED']
    answer:str|None=Field(default=None,max_length=2000)
class Selected(Input):claim_ids:list[int]=Field(max_length=700)
class NewVersion(Input):
    template:Literal['minimal','technical','research','aiml','software']='minimal'
    label:str=Field(default='Reviewed resume',min_length=1,max_length=150)
    opportunity_id:int|None=None
    claim_ids:list[int]|None=Field(default=None,max_length=700)
class Edit(Input):
    claim_id:int
    decision:Literal['ACCEPT','REJECT','EDIT','ALTERNATIVE']|None=None
    text:str|None=Field(default=None,max_length=4000)
    included:bool|None=None
class Review(Input):edits:list[Edit]=Field(max_length=700)
class ExportRequest(Input):
    format:Literal['pdf','docx']='pdf'
    allow_two_pages:bool=False
class Retention(Input):days:int=Field(ge=1,le=3650)
class GithubInspect(Input):
    login:str=Field(max_length=100)
    repository:str=Field(max_length=100)
    consent:bool=False
class AIConsent(Input):
    consent:bool
    destination:str=Field(max_length=500)
class Weights(Input):weights:dict[str,float]
class Attach(Input):application_id:int
class UserEvidence(Input):
    field:str=Field(pattern=r'^(identity|education|skills|projects|experience|research|publications|certifications|awards|leadership|volunteering|competitions|coursework|summary)\.[A-Za-z0-9_.-]{1,150}$')
    value:str=Field(min_length=1,max_length=2000)
    source_kind:Literal['USER_DESCRIPTION','CERTIFICATE','PUBLICATION','EXPERIENCE_RECORD','OTHER']='USER_DESCRIPTION'
    source_identifier:str=Field(min_length=1,max_length=1000)
    original_text:str=Field(min_length=1,max_length=4000)
    confirmed:bool=False

def ai_destination():
    c=get_settings();u=urlsplit(c.ai_api_url)
    # Only an origin and model are disclosed; no query or userinfo/secrets.
    return f'{u.scheme}://{u.hostname}'+(f':{u.port}' if u.port else '')+' / '+c.ai_model

@router.get('')
def index(db:Session=Depends(get_db)):
    p=s.owner(db)
    docs=db.query(ResumeDocument).filter_by(profile_id=p.id).order_by(ResumeDocument.created_at.desc()).all()
    return {'documents':[s.doc_view(d) for d in docs],'templates':list(intel.TEMPLATES),'capabilities':{'ocr':bool(get_settings().resume_tesseract_path or __import__('shutil').which('tesseract')),'malware_scanner':bool(get_settings().resume_clamscan_path or __import__('shutil').which('clamscan')),'docx_layout':bool(render.soffice()),'ai_allowed':get_settings().resume_external_ai_allowed,'ai_configured':bool(get_settings().ai_api_key),'ai_destination':ai_destination(),'processing':'Local by default','upload_limit_mb':get_settings().resume_max_upload_mb}}

@router.post('/upload')
async def upload(file:UploadFile=File(...),kind:Literal['RESUME','CERTIFICATE','PORTFOLIO']=Form('RESUME'),ocr:bool=Form(False),db:Session=Depends(get_db)):
    # Enforce while reading; do not read an unlimited body into memory.
    limit=get_settings().resume_max_upload_mb*1024*1024;data=bytearray()
    while chunk:=await file.read(64*1024):
        data.extend(chunk)
        if len(data)>limit:raise HTTPException(413,'Document exceeds upload limit')
    try:return s.doc_view(s.upload(db,bytes(data),file.filename,file.content_type,kind,ocr))
    finally:await file.close()

@router.get('/github/repositories')
def repos(login:str,db:Session=Depends(get_db)):
    s.owner(db);return github.repositories(login)

@router.post('/github/inspect')
def inspect(body:GithubInspect,db:Session=Depends(get_db)):return s.doc_view(github.inspect(db,body.login,body.repository,body.consent))

@router.get('/documents/{id}')
def detail(id:int,db:Session=Depends(get_db)):
    d=s.document(db,id);claims=s.rows(db,d)
    return {'document':s.doc_view(d),'parsed':d.parsed,'claims':[s.serialized(c) for c in claims],'questions':[s.serialized(q) for q in db.query(ResumeQuestion).filter_by(document_id=d.id).order_by(ResumeQuestion.id)],'analysis':intel.analyze(claims,d.parsed,d.options.get('weights')),'reconciliation':s.reconciliation(db,d),'versions':[s.serialized(v) for v in db.query(ResumeVersion).filter_by(document_id=d.id).order_by(ResumeVersion.id.desc())]}

@router.get('/documents/{id}/original')
def original(id:int,db:Session=Depends(get_db)):
    d=s.document(db,id)
    if not d.storage_key:raise HTTPException(404,'This evidence source has no uploaded binary')
    return Response(storage.file_path(d.storage_key).read_bytes(),media_type=d.media_type,headers={'Content-Disposition':'attachment; filename="original.'+('pdf' if d.media_type==storage.PDF else 'docx')+'"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"sandbox; default-src 'none'"})

@router.delete('/documents/{id}')
def delete(id:int,db:Session=Depends(get_db)):
    # Expired evidence can always be deleted by its owner.
    d=db.query(ResumeDocument).filter_by(id=id,profile_id=s.owner(db).id).first()
    if not d:raise HTTPException(404,'Document not found')
    s.delete_document(db,d);return {'deleted':True,'profile_changes_retained':True,'backup_policy':'Previously approved profile fields and separately managed encrypted/offline backups are not removed by document deletion.'}

@router.put('/documents/{id}/retention')
def retention(id:int,body:Retention,db:Session=Depends(get_db)):
    d=db.query(ResumeDocument).filter_by(id=id,profile_id=s.owner(db).id).first()
    if not d:raise HTTPException(404,'Document not found')
    d.expires_at=datetime.now(timezone.utc)+timedelta(days=body.days);s.audit(db,d,'RETENTION_UPDATED',days=body.days);db.commit();return s.doc_view(d)

@router.patch('/claims/{id}')
def review(id:int,body:ClaimReview,db:Session=Depends(get_db)):return s.serialized(s.update_claim(db,s.claim(db,id),body.status,body.value,body.proficiency))

@router.post('/documents/{id}/evidence')
def user_evidence(id:int,body:UserEvidence,db:Session=Depends(get_db)):
    d=s.document(db,id)
    if not body.confirmed:raise ValueError('Explicitly confirm the accuracy and source of this evidence')
    fingerprint=intel.value_hash([body.field,body.value,body.source_identifier,body.original_text])
    old=db.query(ResumeClaim).filter_by(document_id=d.id,fingerprint=fingerprint).first()
    if old:return s.serialized(old)
    c=ResumeClaim(document_id=d.id,field=body.field,category=body.field.split('.')[0],value=body.value,extracted_value=body.value,original_text=body.original_text,source_kind=body.source_kind,source_identifier=body.source_identifier,confidence=1,status='USER_CONFIRMED',fingerprint=fingerprint,verified_at=datetime.now(timezone.utc),details={'attestation':'User supplied; not independently verified'})
    db.add(c);db.flush();s.audit(db,d,'USER_EVIDENCE_ADDED',claim_id=c.id);db.commit();return s.serialized(c)

@router.post('/documents/{id}/profile-evidence')
def profile_evidence(id:int,db:Session=Depends(get_db)):
    d=s.document(db,id);p=s.owner(db)
    from app.services.profile_identity import is_legacy_demo
    if is_legacy_demo(p):raise ValueError('Complete your actual profile before importing profile evidence')
    existing={c.fingerprint for c in s.rows(db,d)};added=0
    for key in sorted(s.PROFILE_FIELDS|s.EDU_FIELDS):
        value=getattr(p,key,None)
        if value is None:continue
        field=('education.0.' if key in s.EDU_FIELDS else 'identity.')+key;fp=intel.value_hash([field,value,p.id])
        if fp in existing:continue
        db.add(ResumeClaim(document_id=d.id,field=field,category=field.split('.')[0],value=value,extracted_value=value,original_text=str(value),source_kind='PROFILE',source_identifier=f'profile:{p.id}',confidence=1,status='REQUIRES_CONFIRMATION',fingerprint=fp,details={'observation':'Existing saved profile value; confirm its current accuracy'}));added+=1
    s.audit(db,d,'PROFILE_EVIDENCE_IMPORTED',count=added);db.commit();return {'added':added,'confirmation_required':True}

@router.post('/documents/{id}/link-evidence')
def link_evidence(id:int,body:Selected,db:Session=Depends(get_db)):
    d=s.document(db,id);added=[]
    for cid in body.claim_ids:
        source=s.claim(db,cid)
        if source.status!='USER_CONFIRMED':raise ValueError('Confirm source evidence before linking it')
        origin=s.claim(db,source.details.get('origin_claim_id',source.id))
        if origin.document_id==d.id:raise ValueError('Evidence is already in this document')
        if origin.status!='USER_CONFIRMED' or str(source.value)!=str(origin.value):raise ValueError('Linked evidence no longer agrees with its original source')
        fingerprint=intel.value_hash(['linked',origin.id,origin.value]);old=db.query(ResumeClaim).filter_by(document_id=d.id,fingerprint=fingerprint).first()
        if old:added.append(old.id);continue
        values={k:getattr(origin,k) for k in ['field','category','value','extracted_value','original_text','source_kind','source_identifier','page','confidence','proficiency']}
        group='.'.join(origin.field.split('.')[:2])
        if origin.category in {'projects','experience','education','research'} and len(origin.field.split('.'))>2 and origin.field.split('.')[1].isdigit():
            current=s.rows(db,d);existing=next((c for c in current if c.details.get('origin_document_id')==origin.document_id and c.details.get('origin_group')==group),None)
            index=existing.field.split('.')[1] if existing else str(max([int(c.field.split('.')[1]) for c in current if c.category==origin.category and len(c.field.split('.'))>2 and c.field.split('.')[1].isdigit()],default=-1)+1)
            values['field']=origin.category+'.'+index+'.'+'.'.join(origin.field.split('.')[2:])
        c=ResumeClaim(document_id=d.id,**values,status='REQUIRES_CONFIRMATION',fingerprint=fingerprint,details=origin.details|{'origin_claim_id':origin.id,'origin_hash':intel.value_hash(origin.value),'origin_document_id':origin.document_id,'origin_group':group})
        db.add(c);db.flush();added.append(c.id)
    s.audit(db,d,'SOURCE_EVIDENCE_LINKED',claim_ids=added);db.commit();return {'added_claim_ids':added,'confirmation_required':True}

@router.post('/questions/{id}')
def answer(id:int,body:Answer,db:Session=Depends(get_db)):return s.serialized(s.answer(db,id,body.status,body.answer))

@router.post('/documents/{id}/reconcile')
def reconcile(id:int,body:Selected,db:Session=Depends(get_db)):return s.reconcile(db,s.document(db,id),body.claim_ids)

@router.put('/documents/{id}/analysis')
def analysis(id:int,body:Weights,db:Session=Depends(get_db)):
    d=s.document(db,id);result=intel.analyze(s.rows(db,d),d.parsed,body.weights);d.options=d.options|{'weights':body.weights};db.commit();return result

@router.get('/documents/{id}/match/{opportunity_id}')
def match(id:int,opportunity_id:int,db:Session=Depends(get_db)):
    d=s.document(db,id);op=db.get(Opportunity,opportunity_id)
    if not op:raise HTTPException(404,'Opportunity not found')
    return intel.match(s.rows(db,d),op)

@router.post('/documents/{id}/versions')
def create_version(id:int,body:NewVersion,db:Session=Depends(get_db)):return s.serialized(s.new_version(db,s.document(db,id),body.template,body.label,body.opportunity_id,body.claim_ids))

@router.get('/versions/{id}')
def get_version(id:int,db:Session=Depends(get_db)):return s.serialized(s.version(db,id))

@router.patch('/versions/{id}')
def review_version(id:int,body:Review,db:Session=Depends(get_db)):return s.serialized(s.review_version(db,s.version(db,id),[e.model_dump(exclude_none=True) for e in body.edits]))

@router.post('/versions/{id}/approve')
def approve(id:int,db:Session=Depends(get_db)):return s.serialized(s.approve(db,s.version(db,id)))

@router.post('/versions/{id}/restore')
def restore(id:int,db:Session=Depends(get_db)):return s.serialized(s.restore(db,s.version(db,id)))

@router.get('/versions/{id}/compare/{other_id}')
def compare(id:int,other_id:int,db:Session=Depends(get_db)):
    a,b=s.version(db,id),s.version(db,other_id)
    if a.document_id!=b.document_id:raise ValueError('Compare versions of the same document')
    old={i['claim_id']:i for i in a.items};new={i['claim_id']:i for i in b.items}
    return {'from':id,'to':other_id,'changes':[{'claim_id':cid,'before':old.get(cid),'after':new.get(cid)} for cid in sorted(old.keys()|new.keys()) if old.get(cid)!=new.get(cid)],'template_changed':a.template!=b.template}

@router.post('/versions/{id}/export')
def export(id:int,body:ExportRequest,db:Session=Depends(get_db)):
    v=s.version(db,id)
    if v.status!='APPROVED':raise ValueError('Review and approve this version before export')
    d=s.check_evidence(db,v);data,validation=render.generate(v,body.format,body.allow_two_pages)
    key=storage.save(data,body.format)
    try:
        e=ResumeExport(version_id=v.id,format=body.format,storage_key=key,content_hash=storage.digest(data),validation=validation);db.add(e);db.flush();s.audit(db,d,'VERSION_EXPORTED',version_id=v.id,format=body.format,pages=validation['page_count']);db.commit();return s.serialized(e,('storage_key',))
    except Exception:db.rollback();storage.remove(key);raise

@router.post('/versions/{id}/preview')
def preview(id:int,body:ExportRequest,db:Session=Depends(get_db)):
    v=s.version(db,id);s.check_evidence(db,v);data,validation=render.generate(v,'pdf',body.allow_two_pages)
    # Preview is a transient private PDF, never a public file or an approved export.
    return Response(data,media_type='application/pdf',headers={'Cache-Control':'no-store','X-Page-Count':str(validation['page_count']),'X-Content-Type-Options':'nosniff','Content-Disposition':'inline; filename="resume-preview.pdf"'})

@router.get('/exports/{id}')
def download(id:int,db:Session=Depends(get_db)):
    e=db.get(ResumeExport,id)
    if not e:raise HTTPException(404,'Export not found')
    v=s.version(db,e.version_id);s.check_evidence(db,v)
    data=storage.file_path(e.storage_key).read_bytes()
    if storage.digest(data)!=e.content_hash:raise ValueError('Export integrity check failed')
    return Response(data,media_type=storage.PDF if e.format=='pdf' else storage.DOCX,headers={'Content-Disposition':f'attachment; filename="resume-v{v.id}.{e.format}"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@router.post('/versions/{id}/attach')
def attach(id:int,body:Attach,db:Session=Depends(get_db)):
    v=s.version(db,id)
    if v.status!='APPROVED':raise ValueError('Only approved versions may be attached')
    d=s.check_evidence(db,v);application=db.get(Application,body.application_id)
    if not application:raise HTTPException(404,'Application not found')
    if v.opportunity_id and v.opportunity_id!=application.opportunity_id:raise ValueError('Tailored version belongs to a different opportunity')
    application.resume_version_id=v.id;s.audit(db,d,'VERSION_ATTACHED',version_id=v.id,application_id=application.id);db.commit();return {'application_id':application.id,'resume_version_id':v.id,'application_status':application.status,'submitted':False}

@router.put('/documents/{id}/ai-consent')
def consent(id:int,body:AIConsent,db:Session=Depends(get_db)):
    d=s.document(db,id)
    if body.destination!=ai_destination():raise ValueError('AI destination changed. Review the current destination before consenting.')
    d.options=d.options|{'external_ai_consent':body.consent,'ai_destination':body.destination};s.audit(db,d,'AI_CONSENT_UPDATED',consent=body.consent);db.commit();return {'consent':body.consent,'destination':body.destination}

@router.post('/versions/{id}/ai-suggest')
async def ai_suggest(id:int,db:Session=Depends(get_db)):
    v=s.version(db,id);d=s.check_evidence(db,v)
    if v.status!='DRAFT':raise ValueError('AI suggestions require a draft')
    if not get_settings().resume_external_ai_allowed or not d.options.get('external_ai_consent') or d.options.get('ai_destination')!=ai_destination():return {'mode':'LOCAL','reason':'External processing is disabled or not explicitly authorized for this destination','version':s.serialized(v)}
    from app.api.routes.ai_insight import _get_ai_provider
    provider=_get_ai_provider()
    if not provider:return {'mode':'LOCAL','reason':'Existing AI provider is not configured','version':s.serialized(v)}
    permitted={i['claim_id']:i for i in v.items if i['category'] not in {'identity','education'} and i.get('included',True)}
    payload=[{'claim_id':i['claim_id'],'text':i['text']} for i in permitted.values()][:60]
    # Remove contact data even if it appears inside a project bullet.
    payload=[i for i in payload if not __import__('re').search(r'@|https?://|\+?\d[\d ()-]{8,}\d',i['text'])]
    allowed_ids={i['claim_id'] for i in payload}
    try:
        result=await provider.suggest_resume_edits(payload)
        class Suggestion(Input):
            claim_id:int
            proposed_text:str=Field(max_length=4000)
            reason:str=Field(max_length=500)
        class Suggestions(Input):changes:list[Suggestion]=Field(max_length=60)
        suggested=Suggestions.model_validate(result);changes=list(v.changes)
        for change in suggested.changes:
            if change.claim_id not in allowed_ids:raise ValueError('Unknown AI evidence')
            item=permitted[change.claim_id]
            if not intel.safe_rewrite(item['text'],change.proposed_text):raise ValueError('Unsupported AI claim')
            if change.proposed_text!=item['text'] and not any(c['claim_id']==change.claim_id for c in changes):changes.append({'claim_id':change.claim_id,'original':item['text'],'proposed':change.proposed_text,'reason':change.reason,'status':'PENDING','alternative':item['text']})
        v.changes=changes;s.audit(db,d,'AI_SUGGESTIONS_RECEIVED',count=len(suggested.changes));db.commit();return {'mode':'AI_REVIEW_REQUIRED','version':s.serialized(v)}
    except Exception:
        # Provider errors and raw responses may contain personal data; never log them.
        return {'mode':'LOCAL','reason':'Provider unavailable or returned unsupported changes; local version retained','version':s.serialized(v)}

@router.get('/documents/{id}/audit')
def history(id:int,db:Session=Depends(get_db)):
    d=s.document(db,id);return [s.serialized(a) for a in db.query(ResumeAudit).filter_by(document_id=d.id).order_by(ResumeAudit.id.desc()).limit(200)]
