"""Documented GET-only ATS board APIs. No guessed HTML or application endpoints."""
import re
from urllib.parse import urlsplit
import httpx
from app.discovery.adapters.base import SourceAdapter
from app.discovery.models import RawOpportunity
from app.discovery.control import get, SourceUnavailable
from app.services.internship_intelligence import classify, plain


def token(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}",value):raise ValueError("Invalid board identifier")
    return value


def json_get(url,params=None,headers=None):
    r=get(url,params=params,headers=headers or {},_bounded=15_000_000)
    r.raise_for_status();return r.json()


def parse_job(provider,board,company,job):
    title=plain(job.get("text") if provider=="lever" else job.get("name") if provider=="smartrecruiters" else job.get("title"))
    if not title:raise ValueError("Missing source role title")
    categories=job.get("categories") or {}
    location=categories.get("location") if provider=="lever" else job.get("location")
    if isinstance(location,dict):location=", ".join(str(location[k]) for k in ["city","region","country"] if location.get(k))
    url=job.get("hostedUrl") if provider=="lever" else job.get("jobUrl") if provider=="ashby" else job.get("applyUrl")
    if not url and provider=="smartrecruiters":url=f"https://jobs.smartrecruiters.com/{board}/{job['id']}"
    description=job.get("descriptionPlain") or job.get("description") or job.get("descriptionHtml")
    if provider=="lever":description=plain(description)+" "+" ".join(plain(x.get("text"))+" "+plain(x.get("content")) for x in job.get("lists",[]))
    if provider=="smartrecruiters":description=" ".join(plain(v.get("text")) for v in (job.get("jobAd",{}).get("sections") or {}).values())
    meta={"official_source":True,"board":board,"requisition_id":str(job.get("requisitionId") or job.get("id") or ""),"published_at":job.get("publishedAt") or job.get("releasedDate")}
    if job.get("isRemote") is True or job.get("workplaceType","").lower()=="remote":meta["remote"]=True
    source_type=str(job.get("employmentType") or categories.get("commitment") or (job.get("typeOfEmployment") or {}).get("label") or "")
    kind=classify(title,"INTERNSHIP" if source_type.lower() in {"intern","internship"} else "CONTRACT" if "contract" in source_type.lower() else "OTHER")
    salary=job.get("salaryRange") or {}
    if salary.get("min") is not None and salary.get("currency"):
        meta["salary_text"]=f"{salary['currency']} {salary['min']} - {salary.get('max') or salary['min']} {salary.get('interval') or ''}"
    compensation=job.get("compensation") or {}
    if isinstance(compensation,dict):
        for tier in compensation.get("compensationTiers",[]):
            for c in tier.get("components",[]):
                if c.get("compensationType")=="Salary" and c.get("minValue") is not None and c.get("currencyCode"):
                    meta["salary_text"]=f"{c['currencyCode']} {c['minValue']} - {c.get('maxValue') or c['minValue']} {c.get('interval') or ''}"
    return RawOpportunity(source_name=provider,external_id=f"{board}:{job['id']}",source_url=url,
                          company_name=(job.get("company") or {}).get("name") or company,
                          title=title[:300],description=plain(description),location=(location or None),opportunity_type=kind,metadata=meta)


class CompanyBoardAdapter(SourceAdapter):
    source_name="company_board"
    def __init__(self,boards=None):self.boards=boards or [];self.errors=[];self.pagination={"pages":0,"has_more":False};self.invalid_count=0;self.fetched_count=0
    def discover(self):
        if not self.boards:raise SourceUnavailable("Add an enabled company to the watchlist for this provider","NOT_CONFIGURED")
        result=[]
        for company in self.boards:
            board=token(company["board_identifier"])
            try:
                for page in range(3):
                    if self.source_name=="lever":
                        jobs=json_get(f"https://api.lever.co/v0/postings/{board}",{"mode":"json","limit":100,"skip":page*100})
                        if not isinstance(jobs,list):raise ValueError("Malformed Lever response")
                        more=len(jobs)==100
                    elif self.source_name=="ashby":
                        jobs=json_get(f"https://api.ashbyhq.com/posting-api/job-board/{board}",{"includeCompensation":"true"})["jobs"];more=False
                    elif self.source_name=="smartrecruiters":
                        response=json_get(f"https://api.smartrecruiters.com/v1/companies/{board}/postings",{"limit":20,"offset":page*20,"q":"intern"})
                        jobs=response["content"];more=(page+1)*20<response.get("totalFound",len(jobs))
                    elif self.source_name=="workable":
                        from app.core.config import get_settings
                        credential=get_settings().workable_api_token
                        if not credential:raise SourceUnavailable("Workable requires an authorized account API token","AUTHENTICATION_REQUIRED")
                        response=json_get(f"https://{board}.workable.com/spi/v3/jobs",{"limit":100,"offset":page*100},{"Authorization":"Bearer "+credential})
                        jobs=response["jobs"];more=bool(response.get("paging",{}).get("next"))
                    self.pagination={"pages":self.pagination["pages"]+1,"has_more":more,"next_offset":(page+1)*100 if more else None}
                    self.fetched_count+=len(jobs)
                    for job in jobs:
                        try:
                            if job.get("isListed") is False:continue
                            raw_title=str(job.get("text") or job.get("name") or job.get("title") or "")
                            kind=classify(raw_title)
                            if kind not in {"INTERNSHIP","RESEARCH_INTERNSHIP"} and not re.search(r"\bfreelanc|\bcontract",raw_title,re.I):continue
                            if self.source_name=="smartrecruiters":job=json_get(f"https://api.smartrecruiters.com/v1/companies/{board}/postings/{token(str(job['id']))}")
                            result.append(parse_job(self.source_name,board,company["name"],job))
                        except (ValueError,KeyError,TypeError):self.invalid_count+=1
                    if not more:break
            except (httpx.HTTPError,ValueError,KeyError,TypeError) as exc:
                if isinstance(exc,SourceUnavailable):self.errors.append(str(exc))
                elif isinstance(exc,httpx.HTTPStatusError):self.errors.append(f"Company board returned HTTP {exc.response.status_code}: {company['name']}")
                else:self.errors.append(f"Company board data could not be parsed ({type(exc).__name__}): {company['name']}")
        return result


class LeverAdapter(CompanyBoardAdapter):source_name="lever"
class AshbyAdapter(CompanyBoardAdapter):source_name="ashby"
class SmartRecruitersAdapter(CompanyBoardAdapter):source_name="smartrecruiters"
class WorkableAdapter(CompanyBoardAdapter):source_name="workable"


def import_board_url(url):
    p=urlsplit(url)
    if p.scheme!="https" or p.username or p.password or p.port not in {None,443}:raise ValueError("Use a public HTTPS company listing")
    parts=p.path.strip("/").split("/")
    if len(parts)<2:raise ValueError("Use a specific company job URL")
    board=token(parts[0]);identifier=parts[1]
    if p.hostname=="jobs.lever.co":
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",identifier):raise ValueError("Invalid job identifier")
        return parse_job("lever",board,board,json_get(f"https://api.lever.co/v0/postings/{board}/{identifier}"))
    if p.hostname=="jobs.ashbyhq.com":
        data=json_get(f"https://api.ashbyhq.com/posting-api/job-board/{board}",{"includeCompensation":"true"})
        job=next((j for j in data["jobs"] if str(j["id"])==identifier),None)
        if not job:raise ValueError("Job is not published on this board")
        return parse_job("ashby",board,board,job)
    if p.hostname=="jobs.smartrecruiters.com":
        identifier=token(identifier.split("-")[0])
        return parse_job("smartrecruiters",board,board,json_get(f"https://api.smartrecruiters.com/v1/companies/{board}/postings/{identifier}"))
    raise ValueError("Unsupported company board hostname")
