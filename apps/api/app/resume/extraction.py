"""Evidence-first heuristics. Ambiguous grouping stays reviewable, not confirmed."""
import hashlib
import json
import re
from app.matching.normalizer import extract_skills_from_text,normalize_skill

SECTIONS={
 'education':['education','academic background','academic qualifications'],
 'experience':['experience','work experience','professional experience','internships'],
 'projects':['projects','personal projects','technical projects','academic projects','featured projects'],
 'skills':['skills','technical skills','technical expertise','technologies'],
 'certifications':['certifications','certificates','licenses'],
 'publications':['publications','papers'], 'research':['research','research experience'],
 'awards':['awards','honors','achievements','academic achievements'],
 'leadership':['leadership','positions of responsibility'], 'volunteering':['volunteering','volunteer experience'],
 'competitions':['competitions','hackathons'], 'coursework':['relevant coursework','coursework'],
 'summary':['summary','professional summary','about me','profile'],
}

def clean(text):return re.sub(r'\s+',' ',re.sub(r'^[#*•\-–\s]+|[*`]+','',text)).strip()

def category(skill):
    groups={
      'Programming languages':{'python','javascript','typescript','java','c','c++','c#','go','rust','ruby','sql','r','matlab'},
      'Frameworks':{'fastapi','django','flask','react','reactjs','nextjs','angular','spring','vuejs'},
      'Libraries':{'numpy','pandas','pytorch','tensorflow','keras','scikit-learn','opencv'},
      'Databases':{'postgresql','mysql','sqlite','mongodb','redis','elasticsearch'},
      'Cloud':{'amazon web services','microsoft azure','google cloud platform','vercel'},
      'DevOps':{'docker','kubernetes','terraform','ci cd','github actions','linux'},
      'AI and ML':{'machine learning','artificial intelligence','deep learning','computer vision','natural language processing'},
      'Cybersecurity':{'cybersecurity','penetration testing','cryptography','network security'},
      'Data engineering':{'spark','apache kafka','airflow','etl','data engineering'},
      'Electronics and embedded systems':{'arduino','raspberry pi','embedded systems','verilog','vhdl','iot'},
      'Research methods':{'statistics','research','statistical analysis','experimental design'},
      'Soft skills':{'leadership','communication','teamwork'},
    }
    return next((name for name,skills in groups.items() if skill in skills),'Tools')

def extract(pages,source_identifier,source_kind='RESUME'):
    facts=[];sections=[];current={'category':'identity','title':'Contact information','lines':[]};sections.append(current)
    def add(field,value,line,page,confidence=.85,inferred=False,details=None):
        if value is None or value=='':return
        key=hashlib.sha256(json.dumps([field,value,line,page,source_identifier],sort_keys=True).encode()).hexdigest()
        facts.append({'field':field,'category':field.split('.')[0],'value':value,'extracted_value':value,'original_text':line,'page':page,'confidence':min(confidence,.65) if source_kind=='LOCAL_OCR' else confidence,'source_kind':source_kind,'source_identifier':source_identifier,'fingerprint':key,'status':'INFERRED' if inferred else 'REQUIRES_CONFIRMATION','details':details or {}})
    header=[]
    for page in pages:
        for raw in page['text'].splitlines():
            text=clean(raw)
            if not text:continue
            lowered=text.lower().rstrip(':')
            section=next((k for k,labels in SECTIONS.items() if lowered in labels),None)
            if section:
                current={'category':section,'title':text,'lines':[]};sections.append(current);continue
            current['lines'].append({'text':text,'original':raw,'page':page.get('page'),'method':page.get('method')})
            if len(header)<12 and current['category']=='identity':header.append((text,raw,page.get('page')))
            for email in re.finditer(r'(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',raw):add('identity.email',email[0],raw,page.get('page'),.98)
            for url in re.finditer(r'(?:https?://|www\.)[^\s<>\[\]()]+|(?:github\.com|linkedin\.com/in)/[\w./-]+',raw):
                value=url[0].rstrip('.,;');value=value if value.startswith('https://') else 'https://'+value.removeprefix('http://')
                field='github_url' if 'github.com' in value else 'linkedin_url' if 'linkedin.com/in/' in value else 'portfolio_url'
                # Project links remain project evidence, not the owner's personal URL.
                if current['category'] not in {'projects','experience'}:add('identity.'+field,value,raw,page.get('page'),.9)
            if current['category']=='identity':
                phone=re.search(r'(?:\+\d{1,3}[ -]?)?(?:\(?\d{3,5}\)?[ -])?\d[\d ()-]{7,17}\d',raw)
                if phone and 10<=len(re.sub(r'\D','',phone[0]))<=15:add('identity.phone',phone[0].strip(),raw,page.get('page'),.75)
                location=re.search(r'\b(Chennai|Bengaluru|Bangalore|Hyderabad|Mumbai|Pune|Delhi|Gurugram|Noida|Kolkata)\b(?:\s*,?\s*(India))?',text,re.I)
                if location:
                    add('identity.current_city',location[1],raw,page.get('page'),.75)
                    if location[2]:add('identity.country','India',raw,page.get('page'),.98)
    for text,raw,page in header[:5]:
        if re.fullmatch(r'[A-Za-z][A-Za-z .\'-]{2,90}',text) and 2<=len(text.split())<=5 and not re.search(r'resume|curriculum|student|engineer|developer|portfolio|education',text,re.I):
            add('identity.name',text,raw,page,.65);break
    for section in sections:
        kind=section['category'];lines=section['lines']
        if kind=='education':
            education=0
            for line in lines:
                text,raw,page=line['text'],line['original'],line['page']
                if re.search(r'\b(?:university|institute|college|school)\b',text,re.I):add(f'education.{education}.institution',text,raw,page,.88)
                degree=re.search(r'\b(?:B\.?\s?Tech|B\.?\s?E\.?|B\.?Sc|Bachelor[^|,;]*|M\.?\s?Tech|M\.?Sc|Master[^|,;]*|Ph\.?D\.?)\b',text,re.I)
                if degree:add(f'education.{education}.degree',degree[0],raw,page,.9)
                field=re.search(r'(?:in\s+)?((?:Computer Science|Electronics|Electrical|Mechanical|Civil|Information Technology|Data Science|Artificial Intelligence)(?:\s+(?:and|&)\s+(?:Computer|Communication|Electronics))?(?:\s+(?:Science|Engineering|Technology))?)',text,re.I)
                if field:add(f'education.{education}.field_of_study',field[1],raw,page,.85)
                years=re.search(r'\b(20\d{2})\s*[-–—]\s*(20\d{2})\b',text)
                if years:
                    add(f'education.{education}.start_year',int(years[1]),raw,page,.95)
                    add(f'education.{education}.graduation_year',int(years[2]),raw,page,.75,True)
                graduation=re.search(r'(?:graduat(?:ion|ing|e)|expected|class of)[^\d\n]{0,30}(20\d{2})',text,re.I)
                if graduation:add(f'education.{education}.graduation_year',int(graduation[1]),raw,page,.95)
                gpa=re.search(r'\b(?:CGPA|GPA)\s*[:=]?\s*(\d+(?:\.\d+)?)(?:\s*/\s*(\d+(?:\.\d+)?))?',text,re.I)
                if gpa:add(f'education.{education}.cgpa',float(gpa[1]),raw,page,.95,details={'scale':float(gpa[2]) if gpa[2] else None})
                add(f'education.{education}.text',text,raw,page,.95)
        elif kind in {'projects','experience','research'}:
            index=-1
            for line in lines:
                raw=line['original'];text=line['text'];page=line['page']
                is_bullet=bool(re.match(r'^\s*[•*\-–]',raw))
                if index<0 or (not is_bullet and len(text)<140 and not re.match(r'^(?:technologies|tech stack|https?://|github\.com)',text,re.I) and (index<0 or '|' in text)):
                    index+=1;field='title' if kind!='experience' else 'role'
                    add(f'{kind}.{index}.{field}',text,raw,page,.7,details={'grouping':'HEURISTIC_REVIEW_REQUIRED'})
                    if kind=='experience' and '|' in text:
                        parts=[p.strip() for p in text.split('|')];add(f'{kind}.{index}.organization',parts[1],raw,page,.65)
                else:add(f'{kind}.{max(index,0)}.bullet',text,raw,page,.92)
                for skill in sorted(extract_skills_from_text(text)):add(f'{kind}.{max(index,0)}.technology',skill,raw,page,.9,details={'skill_category':category(skill),'proficiency':'NOT_ASSESSED'})
                for url in re.findall(r'https?://[^\s<>]+',text):add(f'{kind}.{max(index,0)}.url',url.rstrip('.,)'),raw,page,.95)
                dates=re.search(r'((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+20\d{2})\s*[-–—]\s*((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+20\d{2}|Present)',text,re.I)
                if dates:
                    add(f'{kind}.{max(index,0)}.start_date',dates[1],raw,page,.9);add(f'{kind}.{max(index,0)}.end_date',dates[2],raw,page,.9)
        elif kind not in {'identity','skills'}:
            for index,line in enumerate(lines):add(f'{kind}.{index}.text',line['text'],line['original'],line['page'],.9)
        for line in lines:
            if kind=='skills':
                for skill in sorted(extract_skills_from_text(line['text'])):add('skills.'+normalize_skill(skill),skill,line['original'],line['page'],.9,details={'skill_category':category(skill),'proficiency':'NOT_ASSESSED'})
    # A bounded, explicit source reference for all content preserves unknown sections.
    return {'sections':sections,'claims':list({f['fingerprint']:f for f in facts}.values())[:700],'method':'deterministic evidence extraction v1','limitations':['Grouping of projects/experience is heuristic and requires review','Keyword presence does not establish proficiency or authorship','Unknown academic dates and metrics remain unknown']}
