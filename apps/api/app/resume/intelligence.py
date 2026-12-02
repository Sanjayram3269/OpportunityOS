"""Local, explainable analysis. Scores are resume diagnostics, never hiring odds."""
import hashlib
import json
import re
from collections import Counter
from app.matching.normalizer import extract_skills_from_text, normalize_skill

TEMPLATES={
 'minimal': ['identity','summary','education','experience','projects','skills','certifications','awards','leadership','volunteering','competitions','coursework','research','publications'],
 'technical': ['identity','summary','skills','projects','experience','education','research','certifications','awards','leadership','volunteering','competitions','coursework','publications'],
 'research': ['identity','summary','education','research','publications','projects','experience','skills','awards','certifications','coursework','leadership','volunteering','competitions'],
 'aiml': ['identity','summary','skills','research','projects','education','experience','publications','certifications','awards','leadership','volunteering','competitions','coursework'],
 'software': ['identity','summary','skills','experience','projects','education','research','certifications','publications','awards','leadership','volunteering','competitions','coursework'],
}

def value_hash(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=True).encode()).hexdigest()

def skills(claims):
    result={}
    for c in claims:
        if c.status=='REJECTED':continue
        if c.field.startswith('skills.') or c.field.endswith('.technology'):
            name=normalize_skill(str(c.value));entry=result.setdefault(name,{'name':name,'category':c.details.get('skill_category','Tools'),'proficiency':'NOT_ASSESSED','confirmed':False,'evidence':[]})
            entry['confirmed'] |= c.status=='USER_CONFIRMED'
            if c.status=='USER_CONFIRMED' and c.proficiency!='NOT_ASSESSED':entry['proficiency']=c.proficiency
            entry['evidence'].append({'claim_id':c.id,'context':c.category,'status':c.status,'source':c.source_identifier})
    return list(result.values())

def analyze(claims,parsed,weights=None):
    active=[c for c in claims if c.status!='REJECTED'];confirmed=[c for c in active if c.status=='USER_CONFIRMED']
    cats={c.category for c in active};text='\n'.join(str(c.value) for c in active)
    fields={c.field for c in active};bullets=[c for c in active if c.field.endswith('.bullet')]
    checks={
      'completeness':round(100*sum([bool('identity.name' in fields),bool('identity.email' in fields),'education' in cats,'skills' in cats,bool(cats&{'experience','projects','research'})])/5),
      'evidence':round(100*len(confirmed)/len(active)) if active else 0,
      'clarity':round(100*sum(len(str(c.value).split())<=40 for c in active)/len(active)) if active else 0,
      'impact':round(100*sum(bool(re.search(r'\d|tested|measured|evaluated|validated',str(c.value),re.I)) for c in bullets)/len(bullets)) if bullets else 0,
      'ats':0 if not parsed.get('pages') else max(0,100-20*len(parsed.get('warnings',[]))-40*(parsed.get('status')=='NEEDS_OCR')),
    }
    weights=weights or {'completeness':25,'evidence':30,'clarity':15,'impact':15,'ats':15}
    if set(weights)!=set(checks) or any(not isinstance(v,(int,float)) or not 0<=v<=100 for v in weights.values()) or sum(weights.values())<=0:raise ValueError('Provide nonnegative weights for all five dimensions with a positive total')
    score=round(sum(checks[k]*weights[k] for k in checks)/sum(weights.values()))
    issues=[]
    if not active:issues.append('No readable evidence yet. Upload a readable document or supply evidence.')
    if 'identity.email' not in fields:issues.append('Contact email is missing.')
    if 'education' not in cats:issues.append('Education information needs review.')
    if len(confirmed)<len(active):issues.append(f'{len(active)-len(confirmed)} claims still need your confirmation.')
    if bullets and checks['impact']<50:issues.append('Where you have measured results, provide the actual result and measurement method. Leave unmeasured results qualitative.')
    if any(re.search(r'\b(expert|mastered|world.class)\b',str(c.value),re.I) for c in active):issues.append('Review strong proficiency wording against your actual experience.')
    if len(text.split())>650:issues.append('Content may exceed one A4 page; select the strongest relevant evidence.')
    repeated=[value for value,count in Counter(str(c.value).casefold() for c in bullets).items() if count>1]
    weak=[c.id for c in bullets if re.match(r'^(?:I\s+)?(?:worked on|helped|responsible for|involved in)',str(c.value),re.I)]
    if repeated:issues.append(f'{len(repeated)} repeated bullet(s) reduce clarity; consider selecting only one supported instance.')
    if weak:issues.append('Some bullets describe responsibilities without your specific contribution. Supply your actual role and implementation details.')
    formatting=parsed.get('formatting',{})
    if len(formatting.get('font_names',[]))>3:issues.append('Several font families were detected; use consistent typography in the generated version.')
    if parsed.get('page_count') and parsed['page_count']>1:issues.append('The source has multiple pages; review content selection for the one-page export.')
    graph=skills(active);supported=[s['name'] for s in graph if any(e['context'] in {'projects','experience','research'} for e in s['evidence'])]
    diagnostics={'structure':{'sections':sorted(cats),'repeated_bullets':repeated,'weak_bullet_claim_ids':weak},'technical':{'project_supported_skills':supported,'listed_without_project_context':[s['name'] for s in graph if s['name'] not in supported]},'formatting':formatting|{'source_page_count':parsed.get('page_count'),'link_validation':'Syntax/source preservation only; external URLs are not opened automatically'},'project_depth':{'project_groups':len({'.'.join(c.field.split('.')[:2]) for c in active if c.category=='projects'}),'implementation_bullets':sum(c.category=='projects' for c in bullets),'research_claims':sum(c.category in {'research','publications'} for c in active),'leadership_claims':sum(c.category=='leadership' for c in active)},'limitations':['No unverified depth, authorship, metric or proficiency is inferred','Source dates do not establish current availability or work authorization']}
    return {'score':score,'dimensions':checks,'weights':weights,'issues':issues,'claim_count':len(active),'confirmed_count':len(confirmed),'word_count':len(text.split()),'method':'Local evidence rubric v1','disclaimer':'Diagnostic score, not a hiring probability. Keyword presence is not demonstrated proficiency.','skills':graph,'diagnostics':diagnostics}

def match(claims,opportunity):
    confirmed=[c for c in claims if c.status=='USER_CONFIRMED']
    required=extract_skills_from_text(' '.join(str(getattr(opportunity,k,'') or '') for k in ['title','description','requirements','eligibility_text']))
    known=set().union(*(extract_skills_from_text(str(c.value)) for c in confirmed)) if confirmed else set()
    matched=sorted(required&known);missing=sorted(required-known)
    return {'opportunity_id':opportunity.id,'title':opportunity.title,'required_keywords':sorted(required),'matched_keywords':matched,'missing_keywords':missing,'skill_coverage':round(100*len(matched)/len(required)) if required else None,'evidence':{k:[c.id for c in confirmed if k in extract_skills_from_text(str(c.value))] for k in matched},'canonical_match_score':getattr(opportunity,'match_score',None),'eligibility_status':opportunity.eligibility_status or 'UNKNOWN','eligible_countries':opportunity.eligible_countries,'remote_scope':opportunity.remote_scope,'eligibility_evidence':opportunity.eligibility_text,'eligibility':'Review the canonical opportunity eligibility and work authorization evidence; a resume score cannot override restrictions.','limitations':['Keyword coverage uses only user-confirmed evidence','Missing keywords are gaps, never credentials to add automatically','Company headquarters does not establish remote eligibility']}

def safe_rewrite(original,proposed):
    """Allow presentation edits only: no new facts, dropped qualifiers or new metrics."""
    if re.search(r'[\w.+-]+@[\w.-]+|https?://',original,re.I):return original.strip()==proposed.strip()
    def tokens(s):return re.findall(r"[\w+#]+(?:[./%-][\w]+)*",s.casefold())
    a,b=tokens(original),tokens(proposed)
    # Conservative multiset equivalence preserves negation, team scope, dates and results.
    if a and a[0]=='i':a=a[1:]
    if b and b[0]=='i':b=b[1:]
    return bool(proposed.strip()) and a==b

def proposal(c):
    text=str(c.value).strip();text=re.sub(r'^I\s+','',text)
    return text[:1].upper()+text[1:]

def question_specs(claims):
    fields={c.field for c in claims if c.status!='REJECTED'};result=[]
    for key,label in [('identity.name','What name should appear on your resume?'),('identity.email','Which contact email should recruiters use?'),('education.0.institution','What is your institution?'),('education.0.degree','What degree are you pursuing?'),('education.0.graduation_year','What is your expected graduation year?')]:
        if key not in fields:result.append((key,label,'HIGH',None))
    for c in claims:
        if c.status in {'INFERRED','REQUIRES_CONFIRMATION'} and (c.confidence<.8 or c.source_kind=='GITHUB'):
            result.append((f'confirm:{c.id}',f'Confirm or correct this evidence: {str(c.value)[:350]}','HIGH' if c.category in {'identity','education'} else 'MEDIUM',c.id))
        if c.field.endswith('.bullet') and not re.search(r'\d',str(c.value)):
            result.append((f'impact:{c.id}','Was this result measured? Give the actual result and method if known; otherwise mark not applicable.','LOW',c.id))
    return result[:100]
