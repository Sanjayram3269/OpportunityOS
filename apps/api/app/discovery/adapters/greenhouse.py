"""Public read-only Greenhouse Job Board API. No application submission code."""
import re
from urllib.parse import urlsplit

import httpx

from app.discovery.adapters.base import SourceAdapter
from app.discovery.models import RawOpportunity
from app.services.internship_intelligence import classify, plain


def fetch_json(path, params=None):
    from app.discovery.control import get
    response=get("https://boards-api.greenhouse.io/v1/boards/"+path,params=params,_bounded=15_000_000)
    response.raise_for_status()
    return response.json()


def parse_job(job, board, company=None):
    title = plain(job.get("title"))
    if not title or not job.get("absolute_url"):
        raise ValueError("Source record is missing title or application URL")
    from datetime import datetime
    deadline = job.get("application_deadline")
    return RawOpportunity(source_name="greenhouse", external_id=f"{board}:{job['id']}",
                          source_url=job["absolute_url"], company_name=company or job.get("company_name") or board,
                          title=title[:300], description=plain(job.get("content")),
                          location=(job.get("location") or {}).get("name"),
                          opportunity_type=classify(title),
                          deadline=datetime.fromisoformat(deadline.replace("Z", "+00:00")) if deadline else None,
                          metadata={"official_source": True, "board": board, "source_updated_at": job.get("updated_at")})


def import_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in {None, 443}:
        raise ValueError("Use an HTTPS public Greenhouse listing URL")
    if parsed.hostname not in {"boards.greenhouse.io", "job-boards.greenhouse.io"}:
        raise ValueError("URL import currently supports public Greenhouse listings. Use a company-provided Greenhouse URL.")
    match = re.fullmatch(r"/([a-zA-Z0-9_-]{1,80})/jobs/(\d+)/?", parsed.path)
    if not match:
        raise ValueError("Expected /company/jobs/id")
    board, job_id = match.groups()
    return parse_job(fetch_json(f"{board}/jobs/{job_id}"), board)


class GreenhouseAdapter(SourceAdapter):
    source_name = "greenhouse"

    def __init__(self, boards=None):
        self.boards = boards if boards is not None else ["stripe", "rubrik"]

    def discover(self):
        items = []
        failures = []
        for board in self.boards:
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", board):
                raise ValueError("Invalid board token")
            try:
                company = fetch_json(board).get("name") or board
                data = fetch_json(f"{board}/jobs", {"content": "true"})
                for job in data["jobs"]:
                    if classify(job.get("title", "")) in {"INTERNSHIP", "RESEARCH_INTERNSHIP"}:
                        items.append(parse_job(job, board, company))
            except (httpx.HTTPError, ValueError, KeyError):
                failures.append(board)
        # Partial failures must be visible; do not silently report a healthy source.
        self.errors = [f"Greenhouse board could not be fetched: {b}" for b in failures]
        return items
