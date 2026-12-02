"""Parse professional Person records from supported public company pages."""
import json
from urllib.parse import urlsplit

from app.discovery.adapters.official_pages import COMPANIES, PageParser
from app.discovery.control import get


def official_people_page(url, company_name):
    try:
        page = urlsplit(url)
        expected = COMPANIES.get(page.hostname, "")
        if (page.scheme != "https" or page.port not in {None, 443} or page.username or page.password
            or page.query or page.fragment or expected.casefold() != company_name.casefold()
            or not any(part in {"team", "people", "leadership", "about", "company", "careers"} for part in page.path.split("/"))
            or any(part in {".", ".."} for part in page.path.split("/")) or "%" in page.path or "\\" in url):
            raise ValueError
    except ValueError:
        raise ValueError("Use an approved public team, company or careers page for this employer") from None
    return page


def person_records(node, depth=0):
    if depth >= 10:
        return
    if isinstance(node, list):
        for item in node:
            yield from person_records(item, depth + 1)
    elif isinstance(node, dict):
        kind = node.get("@type")
        if kind == "Person" or isinstance(kind, list) and "Person" in kind:
            yield node
        for key in ("@graph", "member", "employee", "itemListElement", "item", "mainEntity"):
            if key in node:
                yield from person_records(node[key], depth + 1)


def public_people(url):
    response = get(url, headers={"User-Agent": "OpportunityOS (public structured company reader)"}, _bounded=2_000_000)
    response.raise_for_status()
    if "html" not in response.headers.get("Content-Type", "").casefold():
        raise ValueError("Only public HTML company pages are supported")
    parser = PageParser()
    parser.feed(response.text)
    found = []
    for script in parser.jsonld:
        try:
            records = person_records(json.loads(script))
            for record in records:
                found.append(record)
                if len(found) == 40:
                    return found
        except (ValueError, RecursionError):
            continue
    return found
