"""Opaque local files, strict signatures, no public paths and no network parsing."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import json
from uuid import uuid4
from zipfile import ZipFile,BadZipFile
from io import BytesIO
from app.core.config import get_settings

PDF="application/pdf"
DOCX="application/vnd.openxmlformats-officedocument.wordprocessingml.document"

def root():
    path=Path(get_settings().resume_storage_dir or Path.home()/'.opportunityos/resume-vault').resolve()
    web=Path(__file__).resolve().parents[3]/'web'
    if path==web.resolve() or web.resolve() in path.parents:raise ValueError('Resume storage cannot be inside the frontend')
    path.mkdir(parents=True,exist_ok=True,mode=0o700)
    return path

def file_path(key):
    if not re.fullmatch(r'[a-f0-9]{32}\.(pdf|docx|png)',key):raise ValueError('Invalid private artifact key')
    path=root()/key
    if path.is_symlink() or path.resolve().parent!=root():raise ValueError('Unsafe private artifact path')
    return path

def safe_name(name):
    name=Path((name or 'resume').replace('\\','/')).name
    return re.sub(r'[\x00-\x1f\x7f<>:"|?*]','_',name)[:240]

def validate(data,name,media_type):
    if not data or len(data)>get_settings().resume_max_upload_mb*1024*1024:raise ValueError('Resume must be nonempty and at most the configured upload limit')
    suffix=Path(name).suffix.lower()
    expected=PDF if suffix=='.pdf' else DOCX if suffix=='.docx' else None
    if not expected:raise ValueError('Only PDF and DOCX files are supported')
    if media_type not in {expected,'application/octet-stream'}:raise ValueError('File type and MIME declaration do not match')
    if expected==PDF:
        if not data.startswith(b'%PDF-'):raise ValueError('Invalid PDF signature')
    else:
        if not data.startswith(b'PK\x03\x04'):raise ValueError('Invalid DOCX signature')
        try:
            with ZipFile(BytesIO(data)) as z:
                info=z.infolist();names={i.filename for i in info}
                if len(info)>1500 or sum(i.file_size for i in info)>40_000_000:raise ValueError('DOCX archive expansion limit exceeded')
                if not {'[Content_Types].xml','word/document.xml'}.issubset(names):raise ValueError('Not a Word DOCX document')
                for i in info:
                    if i.flag_bits&1 or '\\' in i.filename or ':' in i.filename or i.filename.startswith('/') or '..' in Path(i.filename).parts:raise ValueError('Unsafe DOCX archive')
                    if re.search(r'vbaProject|activeX|embeddings/',i.filename,re.I):raise ValueError('Macros, embedded executables and active content are not supported')
                    if i.filename.endswith(('.xml','.rels')):
                        content=z.read(i)
                        if b'<!DOCTYPE' in content.upper() or b'<!ENTITY' in content.upper():raise ValueError('Unsafe XML declaration')
                        if i.filename.endswith('.rels'):
                            from defusedxml.ElementTree import fromstring
                            for link in fromstring(content):
                                if link.get('TargetMode')=='External' and not link.get('Type','').endswith('/hyperlink'):raise ValueError('Externally linked document assets are not permitted')
        except BadZipFile:raise ValueError('Corrupt DOCX archive') from None
    return expected

def save(data,suffix):
    key=uuid4().hex+'.'+suffix
    path=file_path(key)
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'wb') as f:f.write(data)
    return key

def remove(key):
    if key:file_path(key).unlink(missing_ok=True)

def scanner(path):
    command=get_settings().resume_clamscan_path or shutil.which('clamscan')
    if not command:return 'NOT_CONFIGURED'
    try:
        result=subprocess.run([command,'--no-summary',str(path)],capture_output=True,timeout=30)
        if result.returncode==1:raise ValueError('File rejected by malware scanner')
        if result.returncode!=0:raise ValueError('Configured malware scanner is unavailable; upload refused')
        return 'CLEAN'
    except (OSError,subprocess.TimeoutExpired):raise ValueError('Configured malware scanner could not complete; upload refused') from None

def parse_file(key,media_type,ocr=False):
    config=get_settings()
    # Only controlled paths/configuration reach the worker; resume contents never enter argv/logs.
    request={'path':str(file_path(key)),'media_type':media_type,'ocr':ocr,'tesseract':config.resume_tesseract_path or shutil.which('tesseract')}
    try:
        result=subprocess.run([sys.executable,'-m','app.resume.worker'],input=json.dumps(request).encode(),capture_output=True,timeout=config.resume_parse_timeout,cwd=Path(__file__).resolve().parents[2])
        if result.returncode or len(result.stdout)>3_000_000:raise ValueError('Document processing failed safely; no resume text was logged')
        parsed=json.loads(result.stdout)
        if parsed.get('error'):raise ValueError(parsed['error'])
        return parsed
    except subprocess.TimeoutExpired:raise ValueError('Document processing timed out; try a smaller document') from None

def digest(value):return hashlib.sha256(value).hexdigest()
