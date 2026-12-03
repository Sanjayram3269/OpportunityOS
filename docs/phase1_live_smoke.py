"""Exercise the running localhost BFF and API without printing tokens or creating fake records.

Run from repository root: apps/api/.venv/Scripts/python.exe docs/phase1_live_smoke.py
Requires the API on :8000 and OpportunityOS frontend on :3001.
Overwrites docs/PHASE_1_HTTP_VERIFICATION.json, a local evidence file that is not committed.
"""
import json
from pathlib import Path
import sys

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://localhost:3001"
checks = []


def check(name, ok):
    checks.append({"name": name, "passed": bool(ok)})
    print(("PASS " if ok else "FAIL ") + name)


def main():
    config = dotenv_values(ROOT / "apps/web/.env.local")
    with httpx.Client(base_url=BASE, headers={"Origin": BASE}, timeout=30) as client:
        check("Frontend responds", client.get("/").status_code == 200)
        check("BFF denies unsigned requests", client.get("/api/bff/preferences").status_code == 401)
        login = client.post("/api/auth/login", json={"token": config.get("BFF_LOGIN_TOKEN")})
        check("Existing owner login succeeds", login.status_code == 200)
        check("Session is HttpOnly", "httponly" in login.headers.get("set-cookie", "").lower())
        if login.status_code != 200:
            return 1
        # Explicit cookie header is needed by non-browser HTTP clients when
        # testing production Secure cookies over plain HTTP localhost.
        cookie = login.headers["set-cookie"].split(";", 1)[0]
        headers = {"Cookie": cookie}
        response = client.get("/api/bff/preferences", headers=headers)
        check("Read saved preferences", response.status_code == 200)
        preferences = response.json()["preferences"]
        check("Paid minimum defaults applied", preferences["payment"] == "PAID_ONLY" and preferences["minimum_monthly_inr"] == 10000 and preferences["exclude_unpaid"])
        saved = client.put("/api/bff/preferences", headers=headers, json=preferences)
        check("BFF saves the same preferences", saved.status_code == 200)
        denied = client.put("/api/bff/preferences", headers={**headers, "Origin": "https://untrusted.invalid"}, json=preferences)
        check("CSRF rejects unrelated origin", denied.status_code == 403)
        response = client.get("/api/bff/internships/dashboard", headers=headers)
        check("Dashboard responds", response.status_code == 200)
        dashboard = response.json()
        check("Seven real-data groups", len(dashboard.get("groups", [])) == 7)
        response = client.get("/api/bff/internships?explore=true&page_size=3", headers=headers)
        check("Paginated discovery responds", response.status_code == 200)
        items = response.json().get("items", [])
        check("Pagination limits record count", len(items) <= 3)
        if items:
            detail = client.get(f"/api/bff/internships/{items[0]['id']}", headers=headers)
            check("Real opportunity details", detail.status_code == 200 and "intelligence" in detail.json())
        response = client.get("/api/bff/discovery/health", headers=headers)
        check("Source health has execution evidence", response.status_code == 200 and "source_results" in response.json())
        for page in ["/preferences", "/internships", "/saved", "/freelance", "/discover", "/notifications"]:
            check("Frontend route " + page, client.get(page, headers=headers).status_code == 200)
    with httpx.Client(timeout=10) as client:
        check("API readiness connects to PostgreSQL", client.get("http://localhost:8000/health/ready").status_code == 200)
        check("API rejects missing token", client.get("http://localhost:8000/preferences").status_code == 401)
    (ROOT / "docs/PHASE_1_HTTP_VERIFICATION.json").write_text(json.dumps({"checks": checks, "passed": sum(c["passed"] for c in checks), "total": len(checks)}, indent=2), encoding="utf-8")
    return int(any(not c["passed"] for c in checks))


if __name__ == "__main__":
    sys.exit(main())
