export interface Evidence {id:number;field:string;category:string;value:string|number;extracted_value:string|number;original_text:string;source_kind:string;source_identifier:string;page:number|null;confidence:number;status:string;proficiency:string;details:Record<string,unknown>}
export interface ResumeDocument {id:number;filename:string;kind:string;status:string;scan_status:string;expires_at:string|null;page_count:number|null;warnings:string[];options:Record<string,unknown>}
export interface ResumeQuestion {id:number;question:string;priority:string;status:string;answer:string|null;claim_id:number|null}
export interface ResumeItem {claim_id:number;field:string;category:string;text:string;included:boolean}
export interface ResumeChange {claim_id:number;original:string;proposed:string;reason:string;status:string;alternative:string}
export interface ResumeVersion {id:number;label:string;status:string;template:string;opportunity_id:number|null;parent_id:number|null;created_at:string;items:ResumeItem[];changes:ResumeChange[];analysis:Record<string,unknown>}
export interface ResumeAnalysis {score:number;dimensions:Record<string,number>;weights:Record<string,number>;issues:string[];word_count:number;confirmed_count:number;claim_count:number;method:string;disclaimer:string;skills:{name:string;category:string;proficiency:string;confirmed:boolean;evidence:{claim_id:number;context:string;status:string;source:string}[]}[]}
export interface ResumeDetail {document:ResumeDocument;parsed:{pages:{page:number|null;text:string;method:string}[];repository?:Record<string,unknown>;extraction_limitations?:string[]};claims:Evidence[];questions:ResumeQuestion[];analysis:ResumeAnalysis;reconciliation:{claim_id:number;target:string;existing:string|null;proposed:string;conflict:boolean;status:string}[];versions:ResumeVersion[]}
export interface ResumeIndex {documents:ResumeDocument[];templates:string[];capabilities:{ocr:boolean;malware_scanner:boolean;docx_layout:boolean;ai_allowed:boolean;ai_configured:boolean;ai_destination:string;processing:string;upload_limit_mb:number}}
export async function resumeRequest<T>(path:string,method="GET",body?:unknown):Promise<T>{
 const res=await fetch('/api/bff/resumes'+path,{method,credentials:'same-origin',headers:body instanceof FormData?undefined:{'Content-Type':'application/json'},body:body===undefined?undefined:body instanceof FormData?body:JSON.stringify(body),cache:'no-store'});
 if(!res.ok){let message=`Request failed (${res.status})`;try{const error=await res.json();message=typeof error.detail==='string'?error.detail:Array.isArray(error.detail)?error.detail.map((x:{msg:string})=>x.msg).join('; '):message;}catch{}throw new Error(message);}return res.json();
}
export async function resumePreview(id:number,two:boolean):Promise<{url:string;pages:string|null}>{
 const res=await fetch(`/api/bff/resumes/versions/${id}/preview`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({format:'pdf',allow_two_pages:two})});
 if(!res.ok){const error=await res.json();throw new Error(error.detail||'Preview failed');}return {url:URL.createObjectURL(await res.blob()),pages:res.headers.get('x-page-count')};
}
