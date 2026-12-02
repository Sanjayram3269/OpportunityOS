"""Single-column A4 exports. Real PDF pagination; no hidden clipping/shrinking."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.sax.saxutils import escape,quoteattr
import re
import shutil
import subprocess
from pypdf import PdfReader
from app.core.config import get_settings
from app.resume import storage

LABELS={'identity':'Contact','summary':'Summary','education':'Education','experience':'Experience','projects':'Projects','skills':'Skills','research':'Research','publications':'Publications','certifications':'Certifications','awards':'Awards','leadership':'Leadership','volunteering':'Volunteering','competitions':'Competitions','coursework':'Coursework'}

def blocks(v):
    items=[i for i in v.items if i.get('included',True)];out=[];seen=set()
    for cat in v.section_order:
        selected=[i for i in items if i['category']==cat]
        if not selected:continue
        if cat!='identity':out.append(('heading',LABELS.get(cat,cat.title())))
        if cat=='identity':
            names=[i for i in selected if i['field']=='identity.name']
            for i in names:out.append(('name',i['text']))
            contacts=[i['text'] for i in selected if i['field']!='identity.name']
            if contacts:out.append(('text',' | '.join(dict.fromkeys(contacts))))
        elif cat=='skills':out.append(('text',', '.join(dict.fromkeys(i['text'] for i in selected))))
        elif cat in {'projects','experience','research'}:
            groups={}
            for i in selected:groups.setdefault('.'.join(i['field'].split('.')[:2]),[]).append(i)
            for group in groups.values():
                # Match ranking orders groups and bullets, while each group still needs its context first.
                context_order = {'title': 0, 'role': 0, 'organization': 1}
                ordered = sorted(group, key=lambda item: context_order.get(item['field'].rsplit('.', 1)[-1], 2))
                technologies=[];group_seen=set()
                for i in ordered:
                    if i['field'].endswith('.technology'):technologies.append(i['text']);continue
                    if i['text'] in group_seen:continue
                    group_seen.add(i['text'])
                    style='text' if i['text'].startswith('https://') else 'bullet' if i['field'].endswith('.bullet') else 'text'
                    out.append((style,i['text']))
                if technologies:out.append(('text','Technologies: '+', '.join(dict.fromkeys(technologies))))
        else:
            # Raw education lines already contain their derived degree/year/field facts.
            # Render the supported sentence once instead of repeating every subfield.
            raw=[i['text'] for i in selected if i['field'].endswith('.text')]
            canon=lambda s:re.sub(r'\s+',' ',s).casefold().strip()
            for i in selected:
                if i['field'].endswith('.technology'):continue
                if cat=='education' and not i['field'].endswith('.text') and any(canon(i['text']) in canon(t) for t in raw):continue
                if i['text'] in seen:continue
                seen.add(i['text'])
                style='text' if i['text'].startswith('https://') else 'bullet' if i['field'].endswith('.bullet') else 'text'
                out.append((style,i['text']))
            technologies=list(dict.fromkeys(i['text'] for i in selected if i['field'].endswith('.technology')))
            if technologies:out.append(('text','Technologies: '+', '.join(technologies)))
    return out

def pdf_bytes(v):
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,KeepTogether
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import reportlab
    fontdir=Path(reportlab.__file__).parent/'fonts'
    if 'ResumeVera' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('ResumeVera',str(fontdir/'Vera.ttf')))
        pdfmetrics.registerFont(TTFont('ResumeVeraBold',str(fontdir/'VeraBd.ttf')))
    styles={
      'name':ParagraphStyle('name',fontName='ResumeVeraBold',fontSize=17,leading=21,spaceAfter=5),
      'heading':ParagraphStyle('heading',fontName='ResumeVeraBold',fontSize=11,leading=14,spaceBefore=8,spaceAfter=3,keepWithNext=True),
      'text':ParagraphStyle('text',fontName='ResumeVera',fontSize=11,leading=14,spaceAfter=3,splitLongWords=True),
      'bullet':ParagraphStyle('bullet',fontName='ResumeVera',fontSize=11,leading=14,leftIndent=9,firstLineIndent=-8,spaceAfter=3),
    }
    font=pdfmetrics.getFont('ResumeVera').face.charToGlyph
    story=[]
    for style,value in blocks(v):
        if any(ord(c)>127 and ord(c) not in font for c in value):raise ValueError('This font cannot render some characters. Replace unsupported characters before export.')
        value=escape(value)
        # Link only literal HTTPS links; never fetch, embed or execute external content.
        value=re.sub(r'https://[^\s<\"\']+',lambda m:f'<link href={quoteattr(m[0])} color="#1d4ed8">{m[0]}</link>',value)
        story.append(Paragraph(('• ' if style=='bullet' else '')+value,styles[style]))
    out=BytesIO();SimpleDocTemplate(out,pagesize=A4,rightMargin=38,leftMargin=38,topMargin=32,bottomMargin=32,title='Resume',author='',pageCompression=1).build(story)
    return out.getvalue()

def docx_bytes(v):
    from docx import Document
    from docx.shared import Mm,Pt,RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.opc.constants import RELATIONSHIP_TYPE
    doc=Document();section=doc.sections[0];section.page_width=Mm(210);section.page_height=Mm(297)
    section.top_margin=Mm(11.3);section.bottom_margin=Mm(11.3);section.left_margin=Mm(13.4);section.right_margin=Mm(13.4)
    normal=doc.styles['Normal'];normal.font.name='Arial';normal.font.size=Pt(11);normal.paragraph_format.space_after=Pt(3);normal.paragraph_format.line_spacing=1.05
    for style,text in blocks(v):
        p=doc.add_paragraph();p.paragraph_format.keep_together=True
        if style=='heading':p.paragraph_format.space_before=Pt(8);p.paragraph_format.keep_with_next=True
        if style=='bullet':p.paragraph_format.left_indent=Mm(3);p.paragraph_format.first_line_indent=Mm(-3);text='• '+text
        # Preserve complete visible URL text and clickable relationship.
        for part in re.split(r'(https://[^\s]+)',text):
            if part.startswith('https://'):
                rel=doc.part.relate_to(part,RELATIONSHIP_TYPE.HYPERLINK,is_external=True);link=OxmlElement('w:hyperlink');link.set(qn('r:id'),rel)
                r=OxmlElement('w:r');t=OxmlElement('w:t');t.text=part;r.append(t);link.append(r);p._p.append(link)
            else:
                run=p.add_run(part);run.bold=style in {'name','heading'}
                if style=='name':run.font.size=Pt(17)
    doc.core_properties.author='';doc.core_properties.title='Resume';doc.core_properties.last_modified_by=''
    out=BytesIO();doc.save(out);return out.getvalue()

def soffice():
    configured=get_settings().resume_soffice_path
    if configured:return configured
    found=shutil.which('soffice') or shutil.which('soffice.exe')
    if found:return found
    cache=Path.home()/'.cache/opportunityos-tools/libreoffice'
    if cache.exists():return next((str(p) for p in cache.rglob('soffice.com')),None) or next((str(p) for p in cache.rglob('soffice.exe')),None)
    return None

def validate_pdf(data,v,allow_two=False):
    pdf=PdfReader(BytesIO(data));pages=len(pdf.pages);text='\n'.join(p.extract_text() or '' for p in pdf.pages)
    if pages<1 or pages>(2 if allow_two else 1):raise ValueError(f'Export needs {pages} pages at 11 pt. Remove lower-priority content or explicitly allow two pages.')
    norm=lambda s:re.sub(r'\s+','',s).casefold().replace('•','')
    missing=[textval for _,textval in blocks(v) if norm(textval) not in norm(text)]
    if missing:raise ValueError('Export text verification failed; content may be missing or unsupported')
    return {'page_count':pages,'page_count_verified':True,'text_extraction_verified':True,'a4':all(abs(float(p.mediabox.width)-595.276)<2 and abs(float(p.mediabox.height)-841.89)<2 for p in pdf.pages),'minimum_font_pt':11,'single_column':True,'layout_policy':'No clipping, hidden text, tables or automatic font shrinking','engine':'ReportLab / pypdf'}

def generate(v,format,allow_two=False):
    if format=='pdf':
        data=pdf_bytes(v);return data,validate_pdf(data,v,allow_two)
    data=docx_bytes(v);engine=soffice()
    if not engine:raise ValueError('DOCX export requires LibreOffice for verified pagination. Configure RESUME_SOFFICE_PATH; PDF export remains available.')
    with TemporaryDirectory(prefix='opportunityos-layout-') as tmp:
        folder=Path(tmp);source=folder/'resume.docx';source.write_bytes(data)
        try:
            result=subprocess.run([engine,'-env:UserInstallation='+ (folder/'lo-profile').as_uri(),'--headless','--norestore','--nofirststartwizard','--convert-to','pdf:writer_pdf_Export','--outdir',str(folder),str(source)],capture_output=True,timeout=45,cwd=Path(engine).parent)
        except (OSError,subprocess.TimeoutExpired):raise ValueError('DOCX layout validation could not complete') from None
        output=folder/'resume.pdf'
        if result.returncode or not output.exists():raise ValueError('DOCX layout engine could not render this document')
        validation=validate_pdf(output.read_bytes(),v,allow_two);validation['engine']='LibreOffice / pypdf'
    return data,validation
