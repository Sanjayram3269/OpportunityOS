from types import SimpleNamespace

from app.models.company import Company
from app.models.lead import Lead
from app.models.message import Message
from app.models.opportunity import Opportunity

BASE = "/relationships"
SOURCE = {
    "url": "https://example.com/team",
    "title": "Public team page",
    "excerpt": "Casey Example, Technical Recruiter, professional email casey@example.com",
}


def result(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def fixture(client, db):
    company = Company(name="Fixture Employer")
    db.add(company)
    db.flush()
    opportunity = Opportunity(company_id=company.id, title="Engineering Internship", type="INTERNSHIP",
                              department="Software Engineering")
    db.add(opportunity)
    db.commit()
    contact = result(client.post(f"{BASE}/companies/{company.id}/contacts", json=SOURCE | {
        "name": "Casey Example", "role": "Technical Recruiter", "email": "casey@example.com",
        "department": "Software Engineering", "profile_url": "https://www.linkedin.com/in/fixture-casey/",
    }))
    return company.id, opportunity.id, contact["id"]


def verify(client, contact, source=SOURCE):
    return result(client.post(f"{BASE}/contacts/{contact}/verify", json={
        "state": "USER_CONFIRMED", "attested": True, "evidence": source,
    }))


def draft(client, contact, opportunity, channel="EMAIL", **options):
    item = result(client.post(f"{BASE}/contacts/{contact}/drafts", json={
        "channel": channel, "kind": "intro", "opportunity_id": opportunity, **options,
    }))
    return result(client.get(f"{BASE}/messages/{item['id']}"))


def ready(client, message):
    path = f"{BASE}/messages/{message['id']}"
    review = {"confirm": True, "digest": message["digest"]}
    result(client.post(path + "/decision/submit", json=review))
    result(client.post(path + "/decision/approve", json=review))
    message = result(client.post(path + "/decision/ready", json=review))
    assert message["approval_current"] is True
    return path, review


def test_research_and_rank(client, db, monkeypatch):
    company, job, contact = fixture(client, db)
    companies = result(client.get(BASE, params={"q": "Fixture"}))
    assert companies[0]["id"] == company
    path = f"{BASE}/companies/{company}/research"
    payload = SOURCE | {"topic": "engineering", "excerpt": "Engineering teams own the public API."}
    observation = result(client.post(path, json=payload))
    assert result(client.post(path, json=payload))["id"] == observation["id"]
    result(client.post(path, json=payload | {"excerpt": "The public API team runs scheduled reviews."}))
    dossier = result(client.get(f"{BASE}/companies/{company}"))
    assert len(dossier["research"]) == 2
    result(client.post(f"{BASE}/contacts/{contact}/associate", json={
        "opportunity_id": job, "reason": "Potential hiring contact for the engineering department",
    }))
    item = result(client.get(f"{BASE}/opportunities/{job}/contacts"))[0]
    assert item["association"] == "OWNER_LINKED"
    assert "requires explicit source evidence" in item["uncertainty"]
    result(client.post(f"{BASE}/companies/{company}/refresh", json={"url": "https://127.0.0.1/test"}), 422)
    monkeypatch.setattr("app.api.routes.relationships.fetch_page", lambda url: SimpleNamespace(
        title="Support Engineer Intern", description="Structured listing excerpt"))
    official = Company(name="Amazon")
    db.add(official)
    db.commit()
    official_url = "https://www.amazon.jobs/en-gb/jobs/10498163/support-engineer-intern-2027"
    observed = result(client.post(f"{BASE}/companies/{official.id}/refresh", json={"url": official_url}))
    assert observed["confidence"] == "OFFICIAL_LISTING"
    assert observed["verified_at"]


def test_public_import_conflicts_and_correction(client, db):
    company, _, contact = fixture(client, db)
    path = f"{BASE}/companies/{company}"
    result(client.post(path + "/contacts", json=SOURCE | {
        "name": "Someone Example", "role": "Recruiter", "email": "guessed@example.com",
    }), 422)
    imported = result(client.post(path + "/discover", json=SOURCE | {
        "csv_text": "name,role\nDifferent Example,Engineering Manager\nUnrelated Example,Designer",
    }))
    assert imported["ignored_unrelated"] == 1
    assert len(imported["contacts"]) == 1
    conflict = result(client.post(path + "/contacts", json=SOURCE | {"name": "Casey Example", "role": "Recruiter"}))
    assert conflict["metadata"]["verification"] == "CONFLICTING_INFORMATION"
    revision = result(client.put(f"{BASE}/contacts/{contact}/details", json=SOURCE | {
        "name": "Casey Example", "role": "Technical Recruiter", "email": "casey@example.com", "attested": True,
    }))
    assert revision["metadata"]["verification"] == "NEEDS_VERIFICATION"
    events = result(client.get(f"{BASE}/contacts/{contact}"))["events"]
    assert {"CONTACT_DISCOVERED", "CONTACT_CONFLICT", "CONTACT_CORRECTED"} <= {event["type"] for event in events}


def test_delivery_rechecks_recipient_and_do_not_contact(client, db):
    _, job, contact = fixture(client, db)
    draft_without_verification = draft(client, contact, job)
    assert draft_without_verification["digest"] is None
    verify(client, contact)
    path, review = ready(client, result(client.get(f"{BASE}/messages/{draft_without_verification['id']}")))
    lead = db.get(Lead, contact)
    lead.email = "changed@example.com"
    db.commit()
    result(client.post(path + "/delivery", json=review | {"mode": "MANUAL"}), 409)
    lead = db.get(Lead, contact)
    lead.email = "casey@example.com"
    db.commit()
    result(client.put(f"{BASE}/contacts/{contact}/relationship", json={"stage": "DO_NOT_CONTACT"}))
    result(client.post(path + "/delivery", json=review | {"mode": "MANUAL"}), 409)
    assert result(client.get(f"{BASE}/opportunities/{job}/contacts")) == []


def test_full_manual_workflow_and_response_cancels_reminder(client, db):
    company, job, contact = fixture(client, db)
    verify(client, contact)
    observation = result(client.post(f"{BASE}/companies/{company}/research", json=SOURCE | {
        "topic": "engineering", "excerpt": "The public team page explains who handles campus recruiting.",
    }))
    message = draft(client, contact, job, "LINKEDIN", research_id=observation["id"], length="medium")
    assert message["review"]["research"]["id"] == observation["id"]
    path, review = ready(client, message)
    result(client.post(path + "/manual-sent", json=review), 409)
    handoff = result(client.post(path + "/delivery", json=review | {"mode": "MANUAL"}))
    assert handoff["status"] == "READY_TO_SEND"
    assert handoff["handoff_at"]
    assert result(client.post(path + "/delivery", json=review | {"mode": "MANUAL"}))["handoff_at"] == handoff["handoff_at"]
    assert result(client.post(path + "/manual-sent", json=review))["status"] == "SENT"
    result(client.post(path + "/manual-sent", json=review), 409)
    followup = f"{BASE}/contacts/{contact}/followups"
    assert result(client.post(followup, json={"message_id": message["id"]}))["status"] == "PENDING"
    relationship = result(client.post(f"{BASE}/contacts/{contact}/responses", json={
        "message_id": message["id"], "outcome": "INTERVIEW_INVITATION", "channel": "LINKEDIN", "summary": "Owner reported a reply.",
    }))
    assert relationship["contact"]["status"] == "INTERVIEW_CONNECTED"
    assert relationship["reminders"][0]["status"] == "CANCELLED"
    result(client.post(followup, json={"message_id": message["id"]}), 409)


def test_suppression_matches_linkedin_aliases_across_lead_records(client, db):
    company, job, contact = fixture(client, db)
    verify(client, contact)
    path, approval = ready(client, draft(client, contact, job, "LINKEDIN"))
    db.add(Lead(company_id=company, name="Suppressed fixture", status="DO_NOT_CONTACT",
                linkedin_url="https://uk.linkedin.com/in/%66ixture-casey?source=fixture"))
    db.commit()
    result(client.post(path + "/delivery", json=approval | {"mode": "MANUAL"}), 409)


def test_managed_message_has_one_action_center_review(client, db):
    from datetime import datetime, timezone

    from app.models.application import Action
    from app.services.action_center import _generate_outreach_actions, get_action_summary, list_actions

    _, job, contact = fixture(client, db)
    verify(client, contact)
    message = draft(client, contact, job)
    path = f"{BASE}/messages/{message['id']}"
    result(client.post(path + "/decision/submit", json={"confirm": True, "digest": message["digest"]}))
    duplicates = _generate_outreach_actions(db, datetime.now(timezone.utc), dry_run=True)
    assert not any(action.entity_id == message["id"] for action in duplicates)
    action = db.query(Action).filter_by(entity_type="relationship_message", entity_id=message["id"], status="OPEN").one()
    assert action.title == "Outreach draft requires review"
    action_id = action.id
    decision = {"confirm": True, "digest": message["digest"]}
    result(client.post(path + "/decision/approve", json=decision))
    assert db.get(Action, action_id).completed_at is not None
    result(client.post(path + "/decision/ready", json=decision))
    assert db.get(Action, action_id).status == "OPEN"
    assert db.get(Action, action_id).completed_at is None
    result(client.put(path, json={"subject": "Revised synthetic message", "body": message["body"]}))
    tasks = db.query(Action).filter_by(entity_type="relationship_message", entity_id=message["id"]).all()
    assert [task.id for task in tasks] == [action_id]

    # Old workflows may already have separate historical tasks.
    original_summary = get_action_summary(db)
    db.add(Action(action_type="REVIEW_OUTREACH", entity_type="relationship_message", entity_id=message["id"],
                  title=tasks[0].title, status="OPEN", priority=tasks[0].priority))
    db.flush()
    visible = list_actions(db, entity_type="relationship_message")
    assert len(visible) == 1 and visible[0].id > action_id
    assert get_action_summary(db) == original_summary


def test_edits_invalidate_review_and_legacy_path_cannot_send(client, db):
    _, job, contact = fixture(client, db)
    verify(client, contact)
    message = draft(client, contact, job)
    path, review = ready(client, message)
    edited = result(client.put(path, json={"subject": "New subject", "body": "Revised exact content"}))
    assert edited["status"] == "DRAFT"
    assert edited["digest"] != review["digest"]
    assert not edited["approval_current"]
    result(client.post(path + "/decision/submit", json=review), 409)
    result(client.post(f"/outreach/drafts/{message['id']}/submit"), 409)
    legacy = Message(lead_id=contact, subject="Legacy draft", body="Legacy draft body", channel="EMAIL",
                     direction="OUTBOUND", status="READY_TO_SEND")
    db.add(legacy)
    db.commit()
    adopted = result(client.post(f"{BASE}/messages/{legacy.id}/adopt"))
    assert adopted["status"] == "DRAFT"
    assert adopted["approval_current"] is False


def test_mocked_smtp_uses_exact_snapshot_and_never_retries_uncertain_delivery(client, db, monkeypatch):
    _, job, contact = fixture(client, db)
    verify(client, contact)
    settings = SimpleNamespace(email_host="fixture.invalid", email_from_address="owner@example.org", email_use_tls=True, relationship_daily_send_limit=10)
    monkeypatch.setattr("app.api.routes.relationships.get_settings", lambda: settings)
    calls = []

    def send(**data):
        calls.append(data)
        return SimpleNamespace(success=False)

    monkeypatch.setattr("app.services.outreach._get_email_provider", lambda: SimpleNamespace(send_email=send))
    message = draft(client, contact, job)
    path, review = ready(client, message)
    result(client.post(path + "/delivery", json=review | {"confirm": False, "mode": "SMTP"}), 422)
    assert calls == []
    attempted = result(client.post(path + "/delivery", json=review | {"mode": "SMTP"}))
    assert attempted["status"] == "DELIVERY_UNKNOWN"
    assert calls == [{"to_address": "casey@example.com", "subject": message["subject"], "body": message["body"]}]
    result(client.post(path + "/delivery", json=review | {"mode": "SMTP"}), 409)
    other = draft(client, contact, job, motivation="A different review.")
    other_path, other_review = ready(client, other)
    result(client.post(other_path + "/delivery", json=other_review | {"mode": "SMTP"}), 409)
    assert len(calls) == 1


def test_official_people_search_is_bounded_to_employer_and_public_evidence(client, db, monkeypatch):
    company = Company(name="Stripe")
    db.add(company)
    db.commit()
    expected = [
        {"name": "Public Fixture", "jobTitle": "Technical Recruiter", "worksFor": {"name": "Stripe"},
         "sameAs": ["https://www.linkedin.com/in/public-fixture/"], "email": "mailto:recruiting@stripe.com"},
        {"name": "Other Fixture", "jobTitle": "Engineering Manager", "worksFor": "Other employer"},
        {"name": "Designer Fixture", "jobTitle": "Designer", "worksFor": "Stripe"},
    ]
    monkeypatch.setattr("app.api.routes.relationships.public_people", lambda url: expected)
    path = f"{BASE}/companies/{company.id}/discover-official"
    result(client.post(path, json={"url": "https://www.linkedin.com/company/stripe/people"}), 422)
    results = result(client.post(path, json={"url": "https://stripe.com/company"}))
    assert results["records_parsed"] == 3
    assert len(results["contacts"]) == 1
    assert results["contacts"][0]["metadata"]["verification"] == "SOURCE_VERIFIED"


def test_mx_dns_watch_and_route_authentication(client, db, monkeypatch):
    _, _, contact = fixture(client, db)
    path = f"{BASE}/contacts/{contact}"
    result(client.post(path + "/mx"), 409)
    verify(client, contact)
    lookups = []

    def resolve(domain, kind, **options):
        lookups.append((domain, kind))
        return [SimpleNamespace(exchange=SimpleNamespace(to_text=lambda: "mx.example.com."))]

    monkeypatch.setattr("app.api.routes.relationships.dns.resolver.resolve", resolve)
    for _ in range(2):
        assert result(client.post(path + "/mx"))["metadata"]["email_mx"] == "AVAILABLE"
    assert lookups == [("example.com.", "MX")]
    result(client.put(path + "/relationship", json={"stage": "RESEARCHED", "watch": True}))
    assert result(client.get(BASE + "/watch"))[0]["id"] == contact
    assert client.get(path, headers={"Authorization": "Bearer invalid-test-token"}).status_code == 401


def test_approved_resume_facts_are_opt_in_and_revocation_blocks_handoff(client, db, tmp_path, monkeypatch):
    from app.core.config import get_settings
    from app.models.profile import Profile
    from app.models.application import Action
    from test_resume_intelligence import confirm_all, draft as resume_draft, upload

    monkeypatch.setattr(get_settings(), "resume_storage_dir", str(tmp_path / "private-vault"))
    db.add(Profile(name="Outreach Fixture", email="owner@example.org"))
    db.flush()
    _, job, contact = fixture(client, db)
    verify(client, contact)
    document = upload(client, data=None)
    confirm_all(client, document)
    version = resume_draft(client, document)
    if version["changes"]:
        edits = [{"claim_id": entry["claim_id"], "decision": "ACCEPT"} for entry in version["changes"]]
        result(client.patch(f"/resumes/versions/{version['id']}", json={"edits": edits}))
    result(client.post(f"/resumes/versions/{version['id']}/approve"))
    selectable = result(client.get(BASE + "/evidence"))[0]["items"]
    claim = next(item for item in selectable if "FastAPI for a team" in item["text"])
    assert not any("@" in item["text"] or "https://" in item["text"] for item in selectable)
    message = draft(client, contact, job, resume_id=version["id"], claim_ids=[claim["id"]], length="medium")
    assert message["review"]["evidence"] == [{"claim_id": claim["id"], "text": claim["text"]}]
    assert claim["text"] in message["body"]
    assert "qa.candidate@example.org" not in message["body"]
    path, approval = ready(client, message)
    before = db.query(Action).filter_by(entity_type="relationship_message", entity_id=message["id"]).one()
    assert before.title == "Approved outreach is ready for delivery"
    result(client.patch(f"/resumes/claims/{claim['id']}", json={"status": "REJECTED"}))
    after = db.query(Action).filter_by(entity_type="relationship_message", entity_id=message["id"]).one()
    assert after.id == before.id and after.status == "OPEN"
    assert after.title == "Create a new outreach draft with current résumé evidence"
    result(client.post(path + "/delivery", json=approval | {"mode": "MANUAL"}), 409)
    result(client.put(path, json={"subject": message["subject"], "body": message["body"] + "\n\nEdited."}), 409)
