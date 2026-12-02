"""Owner-scoped evidence and immutable approved resume snapshots."""
from datetime import datetime,timedelta,timezone
import json
import re
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.resume import ResumeDocument,ResumeClaim,ResumeQuestion,ResumeVersion,ResumeExport,ResumeAudit
from app.models.application import Action,Application
from app.models.profile import Profile
from app.models.skill import Skill
from app.models.project import Project
from app.models.experience import Experience
from app.models.message import Message
from app.models.notification import Notification
from app.models.opportunity import Opportunity
from app.resume import storage,intelligence as intel
from app.resume.extraction import extract,category
from app.matching.normalizer import normalize_skill
from app.services.recruiter_intelligence import update_outreach_review_action

def owner(db):
    p=db.query(Profile).order_by(Profile.id).first()
    if not p:raise HTTPException(409,'Create your profile before adding private documents')
    return p

def document(db,id):
    d=db.query(ResumeDocument).filter_by(id=id,profile_id=owner(db).id).with_for_update().populate_existing().first()
    if not d:raise HTTPException(404,'Document not found')
    if d.expires_at and d.expires_at<=datetime.now(timezone.utc):raise HTTPException(410,'Document retention expired; delete it or extend retention explicitly')
    return d

def claim(db,id):
    c=db.get(ResumeClaim,id)
    if not c:raise HTTPException(404,'Evidence not found')
    document(db,c.document_id)
    return db.query(ResumeClaim).filter_by(id=id).with_for_update().populate_existing().one()

def version(db,id):
    v=db.get(ResumeVersion,id)
    if not v:raise HTTPException(404,'Version not found')
    document(db,v.document_id)
    return db.query(ResumeVersion).filter_by(id=id).with_for_update().populate_existing().one()

def audit(db,d,event,**details):db.add(ResumeAudit(profile_id=d.profile_id,document_id=d.id,event=event,details=details))
def rows(db,d):return db.query(ResumeClaim).filter_by(document_id=d.id).order_by(ResumeClaim.id).all()
def serialized(obj,exclude=()):return {c.name:getattr(obj,c.name) for c in obj.__table__.columns if c.name not in exclude}
def doc_view(d):return serialized(d,('storage_key','parsed'))|{'page_count':d.parsed.get('page_count'),'warnings':d.parsed.get('warnings',[]),'formatting':d.parsed.get('formatting',{})}

def upload(db,data,name,mime,kind,ocr=False):
    p=owner(db);media=storage.validate(data,name,mime);sha=storage.digest(data)
    db.execute(text('SELECT pg_advisory_xact_lock(:key)'),{'key':int(sha[:15],16)})
    old=db.query(ResumeDocument).filter_by(profile_id=p.id,sha256=sha,kind=kind).first()
    if old:return old
    key=storage.save(data,'pdf' if media==storage.PDF else 'docx')
    try:
        scan=storage.scanner(storage.file_path(key));parsed=storage.parse_file(key,media,ocr)
        d=ResumeDocument(profile_id=p.id,kind=kind,filename=storage.safe_name(name),storage_key=key,sha256=sha,media_type=media,byte_size=len(data),scan_status=scan,status=parsed['status'],parsed=parsed,options={'external_ai_consent':False},expires_at=datetime.now(timezone.utc)+timedelta(days=365))
        db.add(d);db.flush();add_extraction(db,d,parsed);audit(db,d,'DOCUMENT_UPLOADED',bytes=len(data),scan=scan)
        db.commit();db.refresh(d);return d
    except Exception:
        db.rollback();storage.remove(key);raise

def add_extraction(db,d,parsed,source=None,source_kind='RESUME'):
    result=extract(parsed.get('pages',[]),source or f'private-document:{d.id}',source_kind)
    for item in result['claims']:
        if source_kind=='GITHUB':item['status']='REQUIRES_CONFIRMATION';item['confidence']=min(item['confidence'],.65)
        if any(p.get('method')=='LOCAL_OCR' and p.get('page')==item['page'] for p in parsed.get('pages',[])):item['source_kind']='LOCAL_OCR';item['confidence']=min(item['confidence'],.65)
        db.add(ResumeClaim(document_id=d.id,**item))
    d.parsed=parsed|{'sections':result['sections'],'extraction_limitations':result['limitations']}
    db.flush();questions(db,d)

def questions(db,d):
    existing={q.key for q in db.query(ResumeQuestion).filter_by(document_id=d.id)}
    for key,label,priority,cid in intel.question_specs(rows(db,d)):
        if key not in existing:db.add(ResumeQuestion(document_id=d.id,key=key,question=label,priority=priority,claim_id=cid))
    db.flush();sync_attention(db,d)

def sync_attention(db,d):
    count=db.query(ResumeQuestion).filter(ResumeQuestion.document_id==d.id,ResumeQuestion.status.in_(['OPEN','LATER'])).count()
    action=db.query(Action).filter_by(entity_type='resume_document',entity_id=d.id,source='resume_intelligence').first()
    if count and not action:
        action=Action(action_type='COMPLETE_PROFILE',priority='P2',entity_type='resume_document',entity_id=d.id,title='Review resume evidence and missing information',description=f'{count} resume questions need review.',source='resume_intelligence');db.add(action)
    if action:
        action.description=f'{count} resume questions need review.'
        if not count:action.status='COMPLETED';action.completed_at=datetime.now(timezone.utc)
    if count:
        from app.services.notifications import _create_notification
        _create_notification(db,notification_type='RESUME_REVIEW',title='Resume evidence needs your review',message='Review extracted evidence before updating your profile or exporting a resume.',severity='MEDIUM',source_type='resume_document',source_id=d.id)

def flag_outreach_evidence_change(db, claim):
    dependent = db.execute(select(ResumeClaim.id, ResumeClaim.document_id).where(or_(
        ResumeClaim.id == claim.id, ResumeClaim.details["origin_claim_id"].as_integer() == claim.id
    ))).all()
    claim_ids = {row.id for row in dependent}
    versions = db.scalars(select(ResumeVersion).where(
        ResumeVersion.document_id.in_({row.document_id for row in dependent}),
        ResumeVersion.status == "APPROVED",
    ))
    affected = [version.id for version in versions if any(
        item.get("included", True) and item["claim_id"] in claim_ids for item in version.items
    )]
    if not affected:
        return
    messages = db.scalars(select(Message).where(
        Message.review_packet["managed"].as_boolean().is_(True),
        Message.review_packet["resume_id"].as_integer().in_(affected),
        Message.status.in_(["DRAFT", "PENDING_APPROVAL", "APPROVED", "READY_TO_SEND"]),
    ).order_by(Message.id))
    for message in messages:
        packet = message.review_packet
        if packet.get("claim_ids") and not packet.get("handoff_at"):
            update_outreach_review_action(db, message, "Create a new outreach draft with current résumé evidence")


def update_claim(db,c,status,value=None,proficiency=None):
    d=document(db,c.document_id)
    evidence_changed = c.status == "USER_CONFIRMED" and (
        status != "USER_CONFIRMED" or (value is not None and intel.value_hash(value) != intel.value_hash(c.value))
    )
    if value is not None:
        if c.details.get('origin_claim_id') and str(value)!=str(c.value):raise ValueError('Linked evidence must retain its source value. Add a separate user-attested claim for a correction.')
        if len(json.dumps(value))>4000 or isinstance(value,(dict,list,bool)):raise ValueError('Evidence must be a short scalar value')
        if status!='USER_CONFIRMED':raise ValueError('Edited evidence requires your explicit confirmation')
        c.value=value
    c.status=status
    if proficiency:c.proficiency=proficiency
    c.verified_at=datetime.now(timezone.utc) if status=='USER_CONFIRMED' else None
    for q in db.query(ResumeQuestion).filter_by(document_id=d.id,claim_id=c.id):
        if q.key.startswith('confirm:'):q.status='ANSWERED' if status=='USER_CONFIRMED' else 'DECLINED' if status=='REJECTED' else 'OPEN'
    audit(db,d,'EVIDENCE_REVIEWED',claim_id=c.id,status=status,edited=value is not None)
    db.flush()
    if evidence_changed:
        flag_outreach_evidence_change(db, c)
    sync_attention(db,d)
    db.commit()
    return c

def answer(db,qid,status,answer):
    q=db.get(ResumeQuestion,qid)
    if not q:raise HTTPException(404,'Question not found')
    d=document(db,q.document_id)
    if status=='ANSWERED':
        if not answer or not answer.strip():raise ValueError('An answer is required')
        if q.key.startswith('confirm:'):
            c=claim(db,q.claim_id);c.value=answer;c.status='USER_CONFIRMED';c.verified_at=datetime.now(timezone.utc)
        else:
            field=q.key if not q.key.startswith('impact:') else claim(db,q.claim_id).field
            c=ResumeClaim(document_id=d.id,field=field,category=field.split('.')[0],value=answer,extracted_value=answer,original_text=answer,source_kind='USER_ANSWER',source_identifier=f'question:{q.id}',confidence=1,status='USER_CONFIRMED',fingerprint=intel.value_hash([q.id,answer]),details={'attestation':'User supplied; not independently verified'},verified_at=datetime.now(timezone.utc))
            if not db.query(ResumeClaim).filter_by(document_id=d.id,fingerprint=c.fingerprint).first():db.add(c)
        q.answer=answer;q.answered_at=datetime.now(timezone.utc)
    q.status=status;audit(db,d,'QUESTION_REVIEWED',question_id=q.id,status=status);db.flush();sync_attention(db,d);db.commit();return q

PROFILE_FIELDS={'name','email','phone','github_url','linkedin_url','portfolio_url','current_city','headline','bio'}
EDU_FIELDS={'institution','degree','field_of_study','graduation_year'}
def reconciliation(db,d):
    p=owner(db);out=[];claims=rows(db,d)
    from app.services.profile_identity import is_legacy_demo
    demo=is_legacy_demo(p)
    for c in claims:
        target=c.field.split('.')[-1]
        if (c.category=='identity' and target in PROFILE_FIELDS) or (c.category=='education' and target in EDU_FIELDS):
            existing=None if demo else getattr(p,target,None);profile_field=True
        elif c.field.startswith('skills.') or c.field.endswith('.technology'):
            existing=next((x.name for x in db.query(Skill).filter_by(profile_id=p.id) if normalize_skill(x.name)==normalize_skill(str(c.value))),None);target='skills';profile_field=False
        elif c.category in {'projects','experience'} and target in {'title','role','organization','bullet','url'}:
            group='.'.join(c.field.split('.')[:2]);get=lambda suffix:next((str(x.value) for x in claims if x.field==group+'.'+suffix and x.status!='REJECTED'),None)
            if c.category=='projects':
                item=db.query(Project).filter_by(profile_id=p.id,name=(get('title') or '')[:200]).first();attribute={'title':'name','bullet':'description','url':'url'}.get(target)
            else:
                item=db.query(Experience).filter_by(profile_id=p.id,title=(get('role') or '')[:200],organization=(get('organization') or '')[:200]).first();attribute={'role':'title','organization':'organization','bullet':'description'}.get(target)
            existing=getattr(item,attribute,None) if item and attribute else None;target=c.field;profile_field=False
        else:continue
        out.append({'claim_id':c.id,'target':target,'profile_field':profile_field,'existing':existing,'proposed':c.value,'conflict':existing is not None and str(existing)!=str(c.value),'status':c.status})
    return out

def reconcile(db,d,ids):
    p=owner(db);allrows={c.id:c for c in rows(db,d)}
    if any(i not in allrows for i in ids):raise ValueError('Evidence must belong to this document')
    chosen=[allrows[i] for i in ids]
    if any(c.status!='USER_CONFIRMED' for c in chosen):raise ValueError('Confirm every selected claim before updating your profile')
    diff=reconciliation(db,d);eligible={r['claim_id'] for r in diff}
    if any(c.id not in eligible for c in chosen):raise ValueError('Selected evidence has no canonical profile field; retain it in your evidence ledger instead')
    changes={};allowed={r['claim_id']:r['target'] for r in diff if r['profile_field']}
    for c in chosen:
        if c.id in allowed:
            key=allowed[c.id]
            if key in changes and str(changes[key])!=str(c.value):raise ValueError('Resolve conflicting values for '+key+' before applying')
            changes[key]=c.value
    from app.services.profile_identity import is_legacy_demo
    if is_legacy_demo(p) and set(changes)&{'name','email'} and not {'name','email'}.issubset(changes):raise ValueError('Confirm both your real name and email together to replace the legacy placeholder identity')
    from app.schemas.profile import ProfileUpdate
    try:validated=ProfileUpdate(**changes).model_dump(exclude_unset=True)
    except Exception:raise ValueError('Selected profile values do not pass profile validation') from None
    for key,value in validated.items():
        column=Profile.__table__.columns[key]
        if isinstance(value,str) and getattr(column.type,'length',None) and len(value)>column.type.length:raise ValueError('Profile value exceeds the supported length: '+key)
        setattr(p,key,str(value) if key.endswith('_url') and value is not None else value)
    for c in chosen:
        if c.field.startswith('skills.') or c.field.endswith('.technology'):
            name=normalize_skill(str(c.value));old=next((s for s in db.query(Skill).filter_by(profile_id=p.id) if normalize_skill(s.name)==name),None)
            if old is None:old=Skill(profile_id=p.id,name=name,category=c.details.get('skill_category',category(name)));db.add(old)
            if c.proficiency!='NOT_ASSESSED':old.proficiency=['BEGINNER','FAMILIAR','INTERMEDIATE','ADVANCED','EXPERT'].index(c.proficiency)+1
    groups={'.'.join(c.field.split('.')[:2]) for c in chosen if c.category in {'projects','experience'} and not c.field.endswith('.technology')}
    for group in groups:
        selected=[c for c in chosen if c.field.startswith(group+'.')];get=lambda suffix:next((str(c.value) for c in selected if c.field.endswith('.'+suffix)),None)
        if group.startswith('projects'):
            name=get('title')
            if not name:raise ValueError('Select a confirmed project title with its supporting fields')
            item=db.query(Project).filter_by(profile_id=p.id,name=name[:200]).first()
            if item is None:item=Project(profile_id=p.id,name=name[:200]);db.add(item)
            item.description='\n'.join(str(c.value) for c in selected if c.field.endswith('.bullet')) or item.description
            item.technologies=', '.join(sorted({str(c.value) for c in selected if c.field.endswith('.technology')})) or item.technologies
            if get('url'):item.url=get('url')[:1000]
        else:
            title,organization=get('role'),get('organization')
            if not title or not organization:raise ValueError('Experience requires a confirmed role and organization; repository ownership does not prove employment')
            item=db.query(Experience).filter_by(profile_id=p.id,title=title[:200],organization=organization[:200]).first()
            if item is None:item=Experience(profile_id=p.id,title=title[:200],organization=organization[:200]);db.add(item)
            item.description='\n'.join(str(c.value) for c in selected if c.field.endswith('.bullet')) or item.description
    audit(db,d,'PROFILE_RECONCILED',claim_ids=ids,profile_fields=list(changes));db.commit();return {'profile_id':p.id,'approved_claim_ids':ids,'updated_fields':list(changes)}

def new_version(db,d,template,label,opportunity_id=None,claim_ids=None):
    if template not in intel.TEMPLATES:raise ValueError('Unknown template')
    claims=[c for c in rows(db,d) if c.status=='USER_CONFIRMED']
    if claim_ids is not None:
        available={c.id:c for c in claims}
        if any(i not in available for i in claim_ids):raise ValueError('Only confirmed evidence from this document may be included')
        claims=[available[i] for i in claim_ids]
    if not claims:raise ValueError('Confirm evidence before creating a resume version')
    single={}
    for c in claims:
        if c.category=='skills' or c.field.split('.')[-1] in {'text','bullet','technology','url'}:continue
        single.setdefault(c.field,set()).add(str(c.value).strip().casefold())
    conflicting=[field for field,values in single.items() if len(values)>1]
    if conflicting:raise ValueError('Resolve conflicting confirmed values or select one claim for each field before creating a version: '+', '.join(conflicting))
    order=intel.TEMPLATES[template];op=db.get(Opportunity,opportunity_id) if opportunity_id else None
    if opportunity_id and not op:raise HTTPException(404,'Opportunity not found')
    keywords=set(intel.match(claims,op)['required_keywords']) if op else set()
    # Deduplicate identical fields/values, retaining an evidence link for every exported item.
    unique={};changes=[]
    for c in claims:
        key=(c.field,str(c.value))
        if key in unique:continue
        item={'claim_id':c.id,'field':c.field,'category':c.category,'text':str(c.value),'source_hash':intel.value_hash(c.value),'included':True}
        unique[key]=item
        proposed=intel.proposal(c)
        if proposed!=item['text'] and intel.safe_rewrite(item['text'],proposed):changes.append({'claim_id':c.id,'original':item['text'],'proposed':proposed,'reason':'Conservative capitalization and first-person cleanup; no new facts','status':'PENDING','alternative':item['text']})
    items=sorted(unique.values(),key=lambda i:(order.index(i['category']) if i['category'] in order else 99,-len(keywords&intel.extract_skills_from_text(i['text'])),i['claim_id']))
    v=ResumeVersion(document_id=d.id,template=template,label=label,opportunity_id=opportunity_id,items=items,changes=changes,section_order=order,analysis={'method':'Local evidence-preserving tailoring','match':intel.match(claims,op) if op else None})
    db.add(v);db.flush();audit(db,d,'VERSION_CREATED',version_id=v.id,opportunity_id=opportunity_id);db.commit();return v

def check_evidence(db,v):
    d=document(db,v.document_id)
    for item in v.items:
        if not item.get('included',True):continue
        c=db.get(ResumeClaim,item['claim_id'])
        if not c or c.document_id!=d.id or c.status!='USER_CONFIRMED' or intel.value_hash(c.value)!=item['source_hash']:raise ValueError('Evidence changed or was revoked. Create a new version before approval or export.')
        if c.details.get('origin_claim_id'):
            origin=db.query(ResumeClaim).filter_by(id=c.details['origin_claim_id']).with_for_update().first()
            source=db.get(ResumeDocument,origin.document_id) if origin else None
            if not origin or not source or source.profile_id!=d.profile_id or origin.status!='USER_CONFIRMED' or intel.value_hash(origin.value)!=c.details.get('origin_hash') or (source.expires_at and source.expires_at<=datetime.now(timezone.utc)):raise ValueError('Linked source evidence was changed, revoked, deleted or expired')
        if not intel.safe_rewrite(str(c.value),item['text']):raise ValueError('Version contains unsupported wording')
    return d

def review_version(db,v,edits):
    if v.status!='DRAFT':raise ValueError('Approved versions are immutable; restore a copy to edit')
    items=json.loads(json.dumps(v.items));changes=json.loads(json.dumps(v.changes));byid={i['claim_id']:i for i in items}
    for edit in edits:
        cid=edit['claim_id']
        if cid not in byid:raise ValueError('Unknown version evidence')
        item=byid[cid];c=claim(db,cid)
        if 'included' in edit:item['included']=edit['included']
        change=next((x for x in changes if x['claim_id']==cid),None)
        decision=edit.get('decision')
        proposed=edit.get('text') if edit.get('text') is not None else change['proposed'] if change else item['text']
        if decision in {'ACCEPT','EDIT','ALTERNATIVE'}:
            if decision=='ALTERNATIVE':proposed=str(c.value)
            if not intel.safe_rewrite(str(c.value),proposed):raise ValueError('This edit changes facts, metrics or scope. Add and confirm separate evidence first.')
            item['text']=proposed
        elif decision=='REJECT':item['text']=str(c.value)
        if change and decision:change['status']='REJECTED' if decision=='REJECT' else 'ACCEPTED';change['reviewed_text']=item['text']
    v.items=items;v.changes=changes;v.preview={};audit(db,document(db,v.document_id),'VERSION_REVIEWED',version_id=v.id);db.commit();return v

def approve(db,v):
    if v.status!='DRAFT':raise ValueError('Version is already approved')
    if any(x['status']=='PENDING' for x in v.changes):raise ValueError('Accept, reject or edit every proposed change before approval')
    if not any(i.get('included',True) for i in v.items):raise ValueError('Select at least one supported item')
    d=check_evidence(db,v);v.status='APPROVED';v.approved_at=datetime.now(timezone.utc);audit(db,d,'VERSION_APPROVED',version_id=v.id);db.commit();return v

def restore(db,v):
    d=check_evidence(db,v)
    copy=ResumeVersion(document_id=d.id,parent_id=v.id,opportunity_id=v.opportunity_id,template=v.template,label=('Restored '+v.label)[:150],items=json.loads(json.dumps(v.items)),changes=[],section_order=list(v.section_order),analysis={'restored_from':v.id},preview={})
    db.add(copy);db.flush();audit(db,d,'VERSION_RESTORED',version_id=copy.id,parent_id=v.id);db.commit();return copy

def delete_document(db,d):
    # Purge binary exports before DB cascade. Never delete the canonical approved profile.
    origin_ids={c.id for c in rows(db,d)}
    linked=[c for c in db.query(ResumeClaim).join(ResumeDocument,ResumeClaim.document_id==ResumeDocument.id).filter(ResumeDocument.profile_id==d.profile_id) if c.details.get('origin_claim_id') in origin_ids]
    linked_ids={c.id for c in linked}
    affected=[v.id for v in db.query(ResumeVersion).join(ResumeDocument,ResumeVersion.document_id==ResumeDocument.id).filter(ResumeDocument.profile_id==d.profile_id) if v.document_id==d.id or any(i['claim_id'] in linked_ids for i in v.items)]
    exports=db.query(ResumeExport).filter(ResumeExport.version_id.in_(affected)).all()
    for e in exports:storage.remove(e.storage_key)
    if affected:db.query(ResumeVersion).filter(ResumeVersion.id.in_(affected)).delete(synchronize_session=False)
    if linked_ids:db.query(ResumeQuestion).filter(ResumeQuestion.claim_id.in_(linked_ids)).delete(synchronize_session=False)
    for c in linked:db.delete(c)
    storage.remove(d.storage_key)
    db.query(Action).filter_by(entity_type='resume_document',entity_id=d.id).delete()
    db.query(Notification).filter_by(source_type='resume_document',source_id=d.id).delete()
    audit(db,d,'DOCUMENT_DELETED');db.delete(d);db.commit()
