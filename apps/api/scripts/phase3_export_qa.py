"""Synthetic, database-free export/accuracy acceptance artifacts. Never a user's resume.

Writes only into the artifact directory, by default docs/verification/phase3-exports.
Pass --out DIR to send the artifacts and the validation JSON to another directory, such as
a disposable temporary directory, so a run leaves the repository untouched.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from types import SimpleNamespace
from io import BytesIO
import argparse
import json
from app.resume import render,storage,intelligence as intel
from app.resume.extraction import extract

ROOT=Path(__file__).resolve().parents[3]
DEFAULT_OUT=ROOT/'docs/verification/phase3-exports'
DEFAULT_VALIDATION=ROOT/'docs/verification/PHASE_3_EXPORT_VALIDATION.json'
LINES=['QA Candidate','qa.candidate@example.org','Chennai, India','Education','QA Institute of Technology','B.Tech in Computer Science Engineering','Expected graduation 2027','Skills','Python, FastAPI, PostgreSQL, JavaScript','Projects','QA Sensor Pipeline | Academic prototype','- I built a Python prototype with FastAPI for a team of 3.','- Tested 12 synthetic inputs; no production deployment.','https://github.com/qa-fixture/pipeline','Certifications','QA Course Completion - synthetic test fixture']

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=DEFAULT_OUT,help='Artifact directory (default: docs/verification/phase3-exports)')
    args=parser.parse_args()
    OUT=args.out.resolve();OUT.mkdir(parents=True,exist_ok=True)
    validation=DEFAULT_VALIDATION if OUT==DEFAULT_OUT.resolve() else OUT/'PHASE_3_EXPORT_VALIDATION.json'
    from reportlab.pdfgen import canvas
    from docx import Document
    import pypdfium2 as pdfium
    from app.resume.worker import pdf,docx
    source=OUT/'SYNTHETIC-QA-source.pdf';c=canvas.Canvas(str(source),pagesize=(595.276,841.89));y=805
    for line in LINES:c.drawString(36,y,line);y-=20
    c.save();word=Document()
    for line in LINES:word.add_paragraph(line)
    word.save(OUT/'SYNTHETIC-QA-source.docx')
    report={'scope':'Synthetic QA fixtures only. No claim of accuracy on an actual user resume.','formats':{},'exports':[]}
    expected={'identity.name':'QA Candidate','identity.email':'qa.candidate@example.org','identity.current_city':'Chennai','education.0.graduation_year':2027,'skills.python':'python','skills.fastapi':'fastapi','skills.postgresql':'postgresql','skills.javascript':'javascript'}
    for format,parsed in [('pdf',pdf(source)),('docx',docx(OUT/'SYNTHETIC-QA-source.docx'))]:
        facts=extract(parsed['pages'],'synthetic-qa:'+format)['claims'];checks={key:any(c['field']==key and c['value']==value for c in facts) for key,value in expected.items()}
        report['formats'][format]={'expected_field_checks':checks,'correct':sum(checks.values()),'expected':len(checks),'claims':len(facts),'page_count':parsed['page_count'],'warnings':parsed['warnings']}
        if not all(checks.values()):raise RuntimeError('Synthetic extraction acceptance failed')
    for template,order in intel.TEMPLATES.items():
        facts=extract(pdf(source)['pages'],'synthetic-qa:pdf')['claims'];items=[{'claim_id':i+1,'field':c['field'],'category':c['category'],'text':str(c['value']),'included':True} for i,c in enumerate(facts)]
        v=SimpleNamespace(items=items,section_order=order,template=template)
        for format in ['pdf','docx']:
            data,validation_result=render.generate(v,format);path=OUT/f'SYNTHETIC-QA-{template}.{format}';path.write_bytes(data);report['exports'].append({'file':path.name,'validation':validation_result})
            if format=='pdf':
                with pdfium.PdfDocument(data) as document:
                    document[0].render(scale=1.2).to_pil().save(OUT/f'SYNTHETIC-QA-{template}-pdf.png')
    validation.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps({'expected_checks_passed':True,'exports_verified':len(report['exports']),'output':str(OUT),'validation':str(validation)}))

if __name__=='__main__':main()
