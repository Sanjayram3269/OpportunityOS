"""Bounded public company-page imports, with an explicit host allowlist.

Only GET requests; redirects, credentials, arbitrary hosts and application submissions are rejected.
"""
import json
import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx

from app.discovery.adapters.base import SourceAdapter
from app.discovery.models import RawOpportunity
from app.services.internship_intelligence import classify, plain

COMPANIES = {
    "www.alehar.com": "Alehar", "alehar.com": "Alehar",
    "www.amazon.jobs": "Amazon", "amazon.jobs": "Amazon",
    "stripe.com": "Stripe",
}
DEFAULT_PAGES = ["https://www.alehar.com/about/careers/tech-intern", "https://www.amazon.jobs/en-gb/jobs/10498163/support-engineer-intern-2027"]


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.heading = []; self.text = []; self.jsonld = []; self.h1 = False; self.script = False; self.skip = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "h1": self.h1 = True
        if tag in {"style", "script"}: self.skip += 1
        if tag == "script" and attrs.get("type") == "application/ld+json": self.script = True; self.jsonld.append("")

    def handle_endtag(self, tag):
        if tag == "h1": self.h1 = False
        if tag in {"script", "style"}: self.skip = max(0, self.skip - 1)
        if tag == "script": self.script = False

    def handle_data(self, data):
        if self.script: self.jsonld[-1] += data
        if not self.skip:
            self.text.append(data)
            if self.h1: self.heading.append(data)


def validate_page(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in COMPANIES or parsed.port not in {None, 443} or parsed.username or parsed.password:
        raise ValueError("Company URL is not supported. Supported hosts: Amazon.jobs, stripe.com, www.alehar.com, and public Greenhouse listings.")
    if not re.search(r"/(?:jobs/[^?]*\d|(?:careers/)?listing/|about/careers/)", parsed.path):
        raise ValueError("Use a specific company job listing, not a company homepage")
    return parsed


def fetch_page(url):
    parsed = validate_page(url)
    from app.discovery.control import get
    response=get(url,headers={"User-Agent":"OpportunityOS/0.3 (public-career-listing-reader)"},_bounded=3_000_000)
    response.raise_for_status()
    content=response.content
    try: decoded=content.decode("utf-8")
    except UnicodeDecodeError: decoded=content.decode("cp1252",errors="replace")
    parser = PageParser(); parser.feed(decoded)
    job = None
    def find_job(value):
        if isinstance(value, list):
            return next((found for v in value if (found := find_job(v))), None)
        if isinstance(value, dict):
            if value.get("@type") == "JobPosting": return value
            return find_job(value.get("@graph", []))
        return None
    for script in parser.jsonld:
        try: job = find_job(json.loads(script)) or job
        except (ValueError, TypeError): pass
    job = job or {}
    title = plain(job.get("title") or " ".join(parser.heading))
    if classify(title) not in {"INTERNSHIP", "RESEARCH_INTERNSHIP"}:
        raise ValueError("Page does not contain an identifiable internship listing")
    description = plain(job.get("description") or " ".join(parser.text))
    location = None
    locations = job.get("jobLocation") or []
    if isinstance(locations, dict): locations = [locations]
    if locations:
        address = locations[0].get("address") or {}
        location = ", ".join(str(address[k]) for k in ["addressLocality", "addressRegion", "addressCountry"] if isinstance(address.get(k), str)) or None
    # Explicitly sourced header location for the supported Alehar page.
    if parsed.hostname.endswith("alehar.com") and re.search(r"Bangalore,?\s+India", description):
        location = "Bangalore, India"
    if COMPANIES[parsed.hostname] == "Amazon":
        loc = re.search(r"(?:includes but is not limited to)\s+([^.]+)", description, re.I)
        if loc: location = loc[1].strip() + ", India"
    metadata = {"official_source": True}
    if job.get("jobLocationType") == "TELECOMMUTE":
        metadata["remote"] = True
        allowed = job.get("applicantLocationRequirements") or []
        if isinstance(allowed, dict): allowed = [allowed]
        metadata["eligible_countries"] = ", ".join(v["name"] for v in allowed if isinstance(v, dict) and isinstance(v.get("name"), str))
    salary = job.get("baseSalary") or {}
    value = salary.get("value", {}) if isinstance(salary, dict) else {}
    if isinstance(value, dict) and value.get("value") is not None:
        metadata["salary_text"] = f"{salary.get('currency','')} {value['value']} {value.get('unitText','')}"
    deadline = job.get("validThrough")
    try: deadline = datetime.fromisoformat(deadline.replace("Z", "+00:00")) if deadline else None
    except (ValueError, AttributeError): deadline = None
    return RawOpportunity(source_name="official_pages", external_id=url, source_url=url,
                          company_name=COMPANIES[parsed.hostname], title=title[:300],
                          description=description, location=location, opportunity_type=classify(title),
                          deadline=deadline, metadata=metadata)


class OfficialPagesAdapter(SourceAdapter):
    source_name = "official_pages"
    def __init__(self, urls=None): self.urls = DEFAULT_PAGES if urls is None else urls
    def discover(self):
        items = []; self.errors = []
        for url in self.urls:
            try: items.append(fetch_page(url))
            except (httpx.HTTPError, ValueError): self.errors.append("Company page could not be verified: " + urlsplit(url).hostname)
        return items
