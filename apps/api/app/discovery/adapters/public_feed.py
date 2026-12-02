"""Approved public RSS/Atom feed contract, initially WWR's documented RSS feed."""
import xml.etree.ElementTree as ET
from app.discovery.adapters.base import SourceAdapter
from app.discovery.models import RawOpportunity
from app.discovery.control import get
from app.services.internship_intelligence import classify,plain


class PublicFeedAdapter(SourceAdapter):
    source_name="public_feed"
    def __init__(self,feed_url="https://weworkremotely.com/remote-jobs.rss"):
        if feed_url!="https://weworkremotely.com/remote-jobs.rss":raise ValueError("This feed needs an approved host and documented access review")
        self.feed_url=feed_url;self.invalid_count=0;self.pagination={"pages":1,"has_more":False}
    def discover(self):
        response=get(self.feed_url,_bounded=3_000_000);response.raise_for_status()
        if b"<!DOCTYPE" in response.content.upper() or b"<!ENTITY" in response.content.upper():raise ValueError("Unsafe feed declarations")
        root=ET.fromstring(response.content);items=root.findall(".//item") or root.findall(".//{*}entry")
        self.fetched_count=len(items);result=[]
        for item in items[:200]:
            def value(tag):return item.findtext(tag) or item.findtext("{*}"+tag) or ""
            raw_title=plain(value("title"))
            if not raw_title:continue
            company,title=raw_title.split(":",1) if ":" in raw_title else (value("author") or "",raw_title)
            if not company.strip():self.invalid_count+=1;continue
            kind=classify(title,"CONTRACT" if "contract" in title.lower() or "freelance" in title.lower() else "OTHER")
            if kind not in {"INTERNSHIP","RESEARCH_INTERNSHIP","CONTRACT","FREELANCE"}:continue
            link=value("link")
            if not link:
                node=item.find("{*}link");link=node.attrib.get("href","") if node is not None else ""
            try:result.append(RawOpportunity(source_name=self.source_name,external_id=value("guid") or link,source_url=link,title=title.strip()[:300],company_name=company.strip()[:200],description=plain(value("description") or value("summary")),location=value("region") or "Remote",opportunity_type=kind,metadata={"remote":True,"feed_url":self.feed_url,"published_at":value("pubDate") or value("published")}))
            except ValueError:self.invalid_count+=1
        return result
