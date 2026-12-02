from app.models.company import Company
from app.models.opportunity import Opportunity

PREFIX = "/application-workspace"


def make_application(client, db):
    company = Company(name="Isolated phase four fixture")
    db.add(company)
    db.flush()
    opportunity = Opportunity(
        company_id=company.id, type="INTERNSHIP", title="Isolated engineering intern",
        description="Required: cover letter. Preferred: Python.",
        source_url="https://example.org/jobs/engineering", requirements={"required_skills": ["python"]},
        match_score=72,
    )
    db.add(opportunity)
    db.flush()
    created = client.post(f"{PREFIX}/prepare/{opportunity.id}")
    assert created.status_code == 200, created.text
    app_id = created.json()["application_id"]
    assert client.post(f"{PREFIX}/prepare/{opportunity.id}").json()["application_id"] == app_id
    assert opportunity.match_score == 72
    return f"{PREFIX}/{app_id}", app_id


def step(client, path, action, packet, **extras):
    return client.post(f"{path}/{action}", json={"digest": packet["digest"], "confirm": True} | extras)


def test_manual_handoff_receipt_and_timeline(client, db):
    path, app_id = make_application(client, db)
    packet = client.get(path).json()
    assert packet["snapshot"]["eligibility"]["stated_eligibility"] == "UNKNOWN"
    assert packet["snapshot"]["requirements"][0]["value"] == ["python"]
    assert step(client, path, "handoff", packet, key="test-submission-01").status_code == 409
    assert client.post(path + "/receipt", json={"confirm": True, "reference": "test"}).status_code == 409
    draft = packet["draft"] | {"letter": "Engineering application letter for QA."}
    saved = client.put(path, json=draft)
    assert saved.status_code == 200, saved.text
    packet = saved.json()
    review = step(client, path, "review", packet)
    assert review.status_code == 200, review.text
    approved = step(client, path, "approve", review.json())
    assert approved.status_code == 200, approved.text
    packet = approved.json()
    for method, magic in [("pdf", b"%PDF"), ("docx", b"PK")]:
        exported = client.get(f"{path}/letter/{method}")
        assert exported.status_code == 200 and exported.content.startswith(magic)
    handoff = step(client, path, "handoff", packet, key="test-submission-01")
    assert handoff.status_code == 200, handoff.text
    assert handoff.json()["status"] == "CONFIRMATION_PENDING"
    assert client.get(path).json()["tracking_status"] == "NOT_APPLIED"
    assert client.get(path).json()["approved_at"]
    assert client.get(path + "/letter/pdf").status_code == 200
    assert step(client, path, "handoff", packet, key="test-submission-01").status_code == 200
    assert step(client, path, "handoff", packet, key="test-duplicate-01").status_code == 409
    receipt = {"confirm": True, "reference": "Mock portal receipt 12"}
    result = client.post(path + "/receipt", json=receipt)
    assert result.status_code == 200, result.text
    assert result.json()["tracking_status"] == "APPLIED"
    assert result.json()["submission"]["receipt"]["source"] == "USER_REPORTED"
    assert client.post(path + "/receipt", json=receipt).status_code == 200
    events = client.get(f"/applications/{app_id}/timeline").json()["events"]
    assert sum(event["event_type"] == "RECEIPT_RECORDED" for event in events) == 1


def test_missing_fields_and_material_edits_invalidate_review(client, db):
    path, _ = make_application(client, db)
    packet = client.get(path).json()
    draft = packet["draft"]
    draft["letter"] = "Cover letter supplied for this test."
    draft["fields"] = [{"label": "Work authorization", "required": True}]
    packet = client.put(path, json=draft).json()
    assert "Work authorization" in packet["blockers"]
    assert step(client, path, "review", packet).status_code == 409
    missing = client.post(path + "/generate", json={"kind": "answer", "question": "Work authorization?"})
    assert missing.json()["text"] == ""
    draft["fields"][0]["answer"] = "Confirmed for this fixture."
    packet = client.put(path, json=draft).json()
    current = step(client, path, "review", packet).json()
    approved = step(client, path, "approve", current).json()
    draft["letter"] = "Changed after approval"
    updated = client.put(path, json=draft)
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "PREPARING"
    assert step(client, path, "handoff", approved, key="test-submission-02").status_code == 409


def test_reapproval_reopens_the_existing_action_center_task(client, db):
    path, app_id = make_application(client, db)
    packet = client.get(path).json()
    draft = packet["draft"] | {"letter": "Original synthetic cover letter."}
    packet = client.put(path, json=draft).json()
    assert step(client, path, "review", packet).status_code == 200
    assert step(client, path, "approve", packet).status_code == 200

    def approval_task():
        response = client.get("/actions", params={"action_type": "APPLICATION_APPROVAL_PENDING"})
        assert response.status_code == 200
        [task] = [row for row in response.json() if row["entity_id"] == app_id]
        return task

    original = approval_task()
    assert original["status"] == "COMPLETED"

    revised = client.put(path, json=draft | {"letter": "Revised synthetic cover letter."}).json()
    assert step(client, path, "review", revised).status_code == 200
    reopened = approval_task()
    assert reopened["id"] == original["id"]
    assert reopened["status"] == "OPEN"
    assert reopened["completed_at"] is None
    assert step(client, path, "approve", revised).status_code == 200
    assert approval_task()["status"] == "COMPLETED"


def test_legacy_apply_route_cannot_skip_workspace_review_and_receipt(client, db):
    path, app_id = make_application(client, db)
    assert client.post(f"/applications/{app_id}/ready").status_code == 200
    response = client.post(f"/applications/{app_id}/apply")
    assert response.status_code == 409
    assert "receipt" in response.json()["detail"].lower()
    packet = client.get(path).json()
    assert packet["tracking_status"] == "READY"
    assert packet["submission"] is None


def test_unsafe_link_blocked_and_auth_required(client, db):
    path, app_id = make_application(client, db)
    assert client.patch(f"/applications/{app_id}", json={"application_url": "https://trusted.example@evil.example/"}).status_code == 200
    packet = client.get(path).json()
    assert packet["snapshot"]["destination"] is None
    assert step(client, path, "review", packet).status_code == 409
    assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401

def test_form_import_and_archive_filter(client, db):
    path, app_id = make_application(client, db)
    extracted = client.post(path + "/form", data={"pasted": "Full name *\nWhy are you interested?\n:\n"})
    assert extracted.status_code == 200, extracted.text
    assert [field["label"] for field in extracted.json()["fields"]] == ["Full name", "Why are you interested?"]
    csv_form = client.post(path + "/form", files={"file": (
        "questions.csv", b"label,kind,required,options\nAvailability,select,true,June|July\n", "text/csv"
    )})
    assert csv_form.status_code == 200, csv_form.text
    assert csv_form.json()["fields"][0]["options"] == ["June", "July"]
    draft = client.get(path).json()["draft"]
    assert client.put(path, json=draft | {"archived": True}).status_code == 200
    assert app_id in {row["id"] for row in client.get(PREFIX, params={"status": "ARCHIVED"}).json()}

def test_approved_resume_generation_tracks_evidence(client, db, tmp_path, monkeypatch):
    from app.core.config import get_settings
    from app.models.profile import Profile
    from test_resume_intelligence import confirm_all, draft as make_version, upload

    monkeypatch.setattr(get_settings(), "resume_storage_dir", str(tmp_path / "vault"))
    db.add(Profile(name="Isolated Candidate", email="candidate@example.org"))
    db.flush()
    path, _ = make_application(client, db)
    document = upload(client)
    confirm_all(client, document)
    version = make_version(client, document)
    if version["changes"]:
        changes = [{"claim_id": change["claim_id"], "decision": "ACCEPT"} for change in version["changes"]]
        assert client.patch(f"/resumes/versions/{version['id']}", json={"edits": changes}).status_code == 200
    assert client.post(f"/resumes/versions/{version['id']}/approve").status_code == 200
    export = client.post(f"/resumes/versions/{version['id']}/export", json={"format": "pdf"}).json()
    packet = client.get(path).json()
    draft = packet["draft"] | {"resume_export_id": export["id"], "motivation": "I want to learn about the role."}
    saved = client.put(path, json=draft)
    assert saved.status_code == 200, saved.text
    assert saved.json()["snapshot"]["resume"]["version_id"] == version["id"]
    generated = client.post(path + "/generate", json={"kind": "letter"})
    assert generated.status_code == 200, generated.text
    letter = generated.json()
    assert "Isolated phase four fixture" in letter["text"] and letter["evidence"]
    packet = client.put(path, json=draft | {"letter": letter["text"]}).json()
    assert packet["snapshot"]["answer_evidence"]["letter"]
    review = step(client, path, "review", packet).json()
    approved = step(client, path, "approve", review)
    assert approved.status_code == 200, approved.text
    assert step(client, path, "handoff", approved.json(), key="test-submission-03").status_code == 200
    result = client.post(path + "/receipt", json={"confirm": True, "reference": "Simulated portal success"})
    assert result.status_code == 200, result.text


def test_tracking_reminder_rejects_naive_time(client, db):
    from datetime import datetime, timedelta, timezone

    path, _ = make_application(client, db)
    date = datetime.now(timezone.utc) + timedelta(days=2)
    assert client.post(path + "/reminders", json={"scheduled_at": date.replace(tzinfo=None).isoformat(),
                                                   "kind": "interview"}).status_code == 422
    result = client.post(path + "/reminders", json={"scheduled_at": date.isoformat(), "kind": "interview"})
    assert result.status_code == 200, result.text
    assert result.json()["location"] == "ACTION_CENTER"
