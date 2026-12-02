"""Explicitly authorized public GitHub observations; never infer authorship."""
import base64
import re
import httpx
from app.models.resume import ResumeDocument,ResumeClaim
from app.resume import service,intelligence as intel
from app.resume.extraction import extract,category
from app.matching.normalizer import extract_skills_from_text

def identifier(value):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}',value) or '..' in value:raise ValueError('Invalid GitHub identifier')
    return value

def request(path):
    # No ambient OAuth token, arbitrary host, redirect, private repository or README URL fetch.
    with httpx.Client(timeout=15,follow_redirects=False,trust_env=False) as client:
        r=client.get('https://api.github.com/'+path,headers={'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'OpportunityOS-public-evidence'})
    if r.status_code==403 or r.status_code==429:raise ValueError('GitHub public API rate limit reached; try later')
    if r.status_code!=200:raise ValueError('Public GitHub resource unavailable; private access is not attempted')
    if len(r.content)>1_000_000:raise ValueError('GitHub response exceeds the analysis limit')
    return r.json()

def repositories(login):
    login=identifier(login);items=request(f'users/{login}/repos?per_page=100&sort=updated')
    return [{'name':r['name'],'url':r['html_url'],'description':r.get('description'),'fork':r.get('fork',False),'language':r.get('language')} for r in items if not r.get('private')]

def inspect(db,login,repo,consent):
    if not consent:raise ValueError('Authorize analysis of this selected public repository first')
    login,repo=identifier(login),identifier(repo);meta=request(f'repos/{login}/{repo}')
    if meta.get('private'):raise ValueError('Private repository analysis is not enabled')
    url=f'https://github.com/{login}/{repo}';head=request(f'repos/{login}/{repo}/commits?per_page=1')[0]['sha']
    old=db.query(ResumeDocument).filter_by(profile_id=service.owner(db).id,sha256=intel.value_hash([url,head]),kind='GITHUB').first()
    if old:return old
    entries=request(f'repos/{login}/{repo}/contents?ref={head}')
    selected=[e for e in entries if e.get('type')=='file' and re.fullmatch(r'(?:README(?:\.md|\.rst|\.txt)?|package\.json|pyproject\.toml|requirements\.txt|Cargo\.toml|go\.mod)',e['name'],re.I)][:6]
    sources=[]
    for item in selected:
        if item.get('size',0)>100_000:continue
        path=item['name'];file=request(f'repos/{login}/{repo}/contents/{path}?ref={head}')
        content=base64.b64decode(file.get('content','')).decode('utf-8',errors='replace')[:100_000]
        sources.append({'path':path,'text':content,'sha':file.get('sha'),'source':f'{url}/blob/{head}/{path}'})
    observed='\n'.join(s['text'] for s in sources)
    languages=request(f'repos/{login}/{repo}/languages')
    signals={
        'apis':bool(re.search(r'fastapi|flask|django|express|rest api|graphql',observed,re.I)),
        'databases':bool(re.search(r'postgres|mysql|sqlite|mongodb|redis',observed,re.I)),
        'ml_models':bool(re.search(r'pytorch|tensorflow|scikit.learn|model training|classification|regression',observed,re.I)),
        'deployment_mentions':bool(re.search(r'docker|vercel|render.com|kubernetes|deploy',observed,re.I)),
        'testing_mentions':bool(re.search(r'pytest|vitest|unittest|test suite|benchmark',observed,re.I)),
        'documentation':any(s['path'].lower().startswith('readme') for s in sources),
    }
    parsed={'pages':[{'page':None,'text':observed,'method':'GITHUB_PUBLIC'}],'page_count':None,'warnings':['Repository contents show code and self-reported documentation; they do not establish your contribution, proficiency or production use.'],'repository':{'url':url,'commit':head,'fork':meta.get('fork',False),'languages':languages,'root_entries':[e['name'] for e in entries][:150],'files':[{'path':s['path'],'sha':s['sha'],'source':s['source']} for s in sources]},'status':'PARSED'}
    parsed['repository']['signals']=signals
    parsed['repository']['interpretation']='Signals are mentions in bounded root files, not verified execution, deployment, depth, completed work or personal contribution.'
    d=ResumeDocument(profile_id=service.owner(db).id,kind='GITHUB',filename=f'{login}/{repo}',sha256=intel.value_hash([url,head]),status='PARSED',scan_status='NOT_APPLICABLE',parsed=parsed,options={'public_repository_consent':True,'external_ai_consent':False});db.add(d);db.flush()
    for source in sources:
        for skill in sorted(extract_skills_from_text(source['text'])):
            field='skills.'+skill;value=skill
            # Exact supporting line; do not call a dependency "advanced" or assert authorship.
            quote=next((line for line in source['text'].splitlines() if skill in extract_skills_from_text(line)),source['text'][:200])[:1500]
            db.add(ResumeClaim(document_id=d.id,field=field,category='skills',value=value,extracted_value=value,original_text=quote,source_kind='GITHUB',source_identifier=source['source'],confidence=.65,status='REQUIRES_CONFIRMATION',fingerprint=intel.value_hash([field,source['sha'],quote]),details={'skill_category':category(skill),'contribution':'UNKNOWN','observation':'Mentioned in a public repository; confirm your own use before inclusion'}))
    service.audit(db,d,'PUBLIC_REPOSITORY_INSPECTED',commit=head,file_count=len(sources));db.flush();service.questions(db,d);db.commit();return d
