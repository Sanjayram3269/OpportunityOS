"""Bound multipart bytes before Starlette can spool an oversized file to disk."""
import re
from starlette.responses import JSONResponse
from app.core.config import get_settings

class ResumeUploadLimit:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        path = scope.get('path', '')
        if path == '/resumes/upload':
            limit = get_settings().resume_max_upload_mb*1024*1024+256*1024
        elif re.fullmatch(r'/application-workspace/[0-9]+/form', path):
            limit = 2*1024*1024+256*1024
        elif path.startswith('/application-workspace/') and scope['method'] in {'POST', 'PUT'}:
            limit = 768*1024
        else:
            return await self.app(scope,receive,send)
        headers=dict(scope.get('headers',[]))
        try:declared=int(headers.get(b'content-length',b'0'))
        except ValueError:return await JSONResponse({'detail':'Invalid content length'},status_code=400)(scope,receive,send)
        if declared>limit:return await JSONResponse({'detail':'Request exceeds upload limit'},status_code=413)(scope,receive,send)
        messages=[];total=0
        while True:
            message=await receive()
            if message['type']=='http.disconnect':return
            total+=len(message.get('body',b''))
            if total>limit:return await JSONResponse({'detail':'Request exceeds upload limit'},status_code=413)(scope,receive,send)
            messages.append(message)
            if not message.get('more_body',False):break
        iterator=iter(messages)
        async def replay():
            try:return next(iterator)
            except StopIteration:return await receive()
        return await self.app(scope,replay,send)
