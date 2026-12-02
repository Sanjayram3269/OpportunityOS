"""Isolated, time-bounded document reader. JSON output is captured privately by parent."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

MAX_PAGES=30
MAX_TEXT=200_000

def pdf(path,ocr=False,tesseract=None):
    from pypdf import PdfReader,overwrite_configuration
    overwrite_configuration(maximum_declared_stream_length=8_000_000,zlib_maximum_output_length=8_000_000,lzw_maximum_output_length=8_000_000,array_based_stream_maximum_output_length=8_000_000,run_length_maximum_output_length=8_000_000,stream_decoding_work_maximum_length=30_000_000,stream_parsing_work_maximum_count=200000,page_tree_maximum_entries=200,outline_maximum_entries=1000,xform_maximum_invocations_per_extraction=100)
    reader=PdfReader(path,strict=False)
    if reader.is_encrypted:raise ValueError('Password-protected PDFs are not supported; upload an unlocked copy')
    if len(reader.pages)>MAX_PAGES:raise ValueError('Resume exceeds the 30-page processing limit')
    root=reader.trailer['/Root']
    # Inspect reachable PDF dictionaries without executing actions or decoding assets.
    seen=set();stack=[(root,0)];visited=0
    while stack:
        node,depth=stack.pop()
        if depth>40:raise ValueError('PDF object nesting exceeds the processing limit')
        if hasattr(node,'get_object'):node=node.get_object()
        if id(node) in seen:continue
        seen.add(id(node));visited+=1
        if visited>50000:raise ValueError('PDF object count exceeds the processing limit')
        if isinstance(node,dict):
            if set(node)&{'/JS','/JavaScript','/EmbeddedFiles','/XFA','/RichMedia','/AA'} or node.get('/S') in {'/JavaScript','/Launch','/SubmitForm','/ImportData','/GoToR','/GoToE','/Rendition'}:raise ValueError('Active PDF content, external actions or embedded attachments are not supported')
            stack.extend((value,depth+1) for value in node.values() if hasattr(value,'get_object') or isinstance(value,(dict,list)))
        elif isinstance(node,list):stack.extend((value,depth+1) for value in node)
    pages=[];warnings=[];fonts=set();sizes=[];empty=[]
    for index,page in enumerate(reader.pages,1):
        content=page.get_contents()
        if content and len(content.get_data())>8_000_000:raise ValueError('PDF page content exceeds the processing limit')
        for annotation in page.get('/Annots',[]):
            a=annotation.get_object().get('/A')
            if a and a.get('/S') in {'/JavaScript','/Launch','/SubmitForm','/ImportData'}:raise ValueError('Active PDF actions are not supported')
        def visitor(text,cm,tm,font,size):
            if font:fonts.add(str(font.get('/BaseFont','Unknown')))
            if text.strip():sizes.append(float(size))
        page.extract_text(visitor_text=visitor)
        text=page.extract_text(extraction_mode='layout',layout_mode_space_vertically=False) or ''
        method='PDF_TEXT'
        if len(re.sub(r'\W','',text))<15:
            if ocr and tesseract:
                import pypdfium2 as pdfium
                with pdfium.PdfDocument(path) as source:
                    with source[index-1] as p:
                        with p.render(scale=2) as bitmap:
                            with tempfile.TemporaryDirectory() as tmp:
                                image=Path(tmp)/'page.png';bitmap.to_pil().save(image)
                                result=subprocess.run([tesseract,str(image),'stdout','--psm','6'],capture_output=True,timeout=15)
                                if result.returncode:raise ValueError('Local OCR failed; no full parse was reported')
                                text=result.stdout.decode('utf-8',errors='replace');method='LOCAL_OCR'
            if len(re.sub(r'\W','',text))<15:empty.append(index)
        if re.search(r'\S.{0,80}\s{8,}\S',text):warnings.append(f'Page {index}: possible multi-column layout; verify reading order')
        pages.append({'page':index,'text':text,'method':method,'width':float(page.mediabox.width),'height':float(page.mediabox.height)})
        if sum(len(p['text']) for p in pages)>MAX_TEXT:raise ValueError('Extracted text exceeds the safe processing limit')
    if empty:warnings.append('Pages requiring OCR or manual transcription: '+', '.join(map(str,empty)))
    return {'pages':pages,'page_count':len(pages),'status':'NEEDS_OCR' if len(empty)==len(pages) else 'PARTIAL' if empty or warnings else 'PARSED','warnings':list(dict.fromkeys(warnings)),'formatting':{'font_names':sorted(fonts)[:30],'font_sizes':sorted(set(round(s,1) for s in sizes))[:40],'source_format':'PDF','source_page_count_verified':True},'ocr_available':bool(tesseract)}

def docx(path):
    from docx import Document
    from docx.text.paragraph import Paragraph
    from docx.table import Table
    doc=Document(path);lines=[];fonts=set();sizes=[];links=[]
    for block in doc.iter_inner_content():
        if isinstance(block,Paragraph):
            if block.text.strip():lines.append(block.text)
            for run in block.runs:
                if run.font.name:fonts.add(run.font.name)
                if run.font.size:sizes.append(run.font.size.pt)
        elif isinstance(block,Table):
            for row in block.rows:
                texts=list(dict.fromkeys(c.text.strip() for c in row.cells if c.text.strip()))
                if texts:lines.append(' | '.join(texts))
    for relation in doc.part.rels.values():
        if relation.reltype.endswith('/hyperlink') and relation.is_external:links.append(str(relation.target_ref))
    text='\n'.join(lines)
    if len(text)>MAX_TEXT:raise ValueError('Extracted text exceeds the safe processing limit')
    if not text.strip():raise ValueError('No readable document text found')
    sections=[{'width':s.page_width.pt,'height':s.page_height.pt,'left_margin':s.left_margin.pt,'right_margin':s.right_margin.pt} for s in doc.sections]
    return {'pages':[{'page':None,'text':text,'method':'DOCX_XML'}],'page_count':None,'status':'PARSED','warnings':['DOCX source page numbers require a layout engine; paragraph/table order was retained'],'formatting':{'font_names':sorted(fonts),'font_sizes':sorted(set(sizes)),'sections':sections,'hyperlinks':links[:60],'source_format':'DOCX','source_page_count_verified':False}}

def main():
    try:
        request=json.loads(sys.stdin.buffer.read(10000))
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,768*1024*1024))
            resource.setrlimit(resource.RLIMIT_CPU,(35,35))
        except ImportError:pass
        result=pdf(request['path'],request.get('ocr',False),request.get('tesseract')) if request['media_type']=='application/pdf' else docx(request['path'])
    except ValueError as e:result={'error':str(e)}
    except Exception:result={'error':'Document could not be read safely; it may be damaged or unsupported'}
    sys.stdout.write(json.dumps(result,ensure_ascii=True))

if __name__=='__main__':main()
