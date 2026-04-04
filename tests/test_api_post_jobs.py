"""API tests for POST /jobs (requires DATABASE_URL like other tool tests)."""

import uuid

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

load_dotenv()


@pytest.fixture
def client():
    from hiring_assistant.main import app

    with TestClient(app) as c:
        yield c


def test_post_jobs_creates_and_returns_id(client):
    title = f"API Test Role {uuid.uuid4().hex[:8]}"
    res = client.post(
        "/jobs",
        json={
            "title": title,
            "description": "Created via POST /jobs test.",
            "requirements": ["pytest", "FastAPI"],
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert "job_id" in data
    assert len(data["job_id"]) == 36
    assert title in data["message"]
    del_res = client.delete(f"/jobs/{data['job_id']}")
    assert del_res.status_code == 200, del_res.text


def test_post_jobs_rejects_empty_title(client):
    res = client.post(
        "/jobs",
        json={"title": "   ", "description": "", "requirements": []},
    )
    assert res.status_code == 422


def test_jd_polish_rejects_invalid_seniority(client):
    res = client.post(
        "/jd/polish",
        json={
            "title": "Engineer",
            "seniority": "guru",
            "remote_policy": "remote_friendly",
            "must_have": [],
            "nice_to_have": [],
        },
    )
    assert res.status_code == 422


def test_get_job_detail_and_delete(client):
    title = f"GET DELETE {uuid.uuid4().hex[:8]}"
    desc = "Full JD body for API test."
    reqs = ["One", "Nice to have: Two"]
    create = client.post(
        "/jobs",
        json={"title": title, "description": desc, "requirements": reqs},
    )
    assert create.status_code == 200, create.text
    job_id = create.json()["job_id"]

    get_res = client.get(f"/jobs/{job_id}")
    assert get_res.status_code == 200, get_res.text
    body = get_res.json()
    assert body["title"] == title
    assert body["description"] == desc
    assert body["requirements"] == reqs
    assert body["job_id"] == job_id
    assert body["status"] in ("open", "closed", "draft", "paused")

    del_res = client.delete(f"/jobs/{job_id}")
    assert del_res.status_code == 200, del_res.text
    assert "deleted" in del_res.json()["message"].lower()

    missing = client.get(f"/jobs/{job_id}")
    assert missing.status_code == 404


def test_get_job_not_found(client):
    ghost = "00000000-0000-0000-0000-000000000099"
    res = client.get(f"/jobs/{ghost}")
    assert res.status_code == 404


def test_delete_candidate(client):
    job_title = f"Candidate delete test {uuid.uuid4().hex[:8]}"
    create_job = client.post(
        "/jobs",
        json={"title": job_title, "description": "For DELETE candidate test.", "requirements": []},
    )
    assert create_job.status_code == 200, create_job.text
    job_id = create_job.json()["job_id"]

    email = f"del_{uuid.uuid4().hex[:8]}@gmail.com"
    create_c = client.post(
        "/candidates",
        json={"name": "Delete Me", "email": email, "job_id": job_id},
    )
    assert create_c.status_code == 200, create_c.text
    cid = create_c.json()["candidate_id"]

    del_res = client.delete(f"/candidates/{cid}")
    assert del_res.status_code == 200, del_res.text
    assert "deleted" in del_res.json()["message"].lower()

    again = client.delete(f"/candidates/{cid}")
    assert again.status_code == 404

    client.delete(f"/jobs/{job_id}")


def test_get_and_patch_candidate_json(client):
    job_title = f"Patch candidate {uuid.uuid4().hex[:8]}"
    create_job = client.post(
        "/jobs",
        json={"title": job_title, "description": "For PATCH candidate test.", "requirements": []},
    )
    assert create_job.status_code == 200, create_job.text
    job_id = create_job.json()["job_id"]

    email = f"patch_{uuid.uuid4().hex[:8]}@gmail.com"
    create_c = client.post(
        "/candidates",
        json={"name": "Patchy McGee", "email": email, "job_id": job_id},
    )
    assert create_c.status_code == 200, create_c.text
    cid = create_c.json()["candidate_id"]

    get_res = client.get(f"/candidates/{cid}")
    assert get_res.status_code == 200, get_res.text
    body = get_res.json()
    assert body["candidate_id"] == cid
    assert body["name"] == "Patchy McGee"
    assert body["email"] == email
    assert body["status"] == "Applied"
    assert body["job_id"] == job_id

    patch = client.patch(
        f"/candidates/{cid}",
        json={
            "name": "Patchy Updated",
            "notes": "Met at career fair.",
            "status": "Screening",
        },
    )
    assert patch.status_code == 200, patch.text
    updated = patch.json()
    assert updated["name"] == "Patchy Updated"
    assert updated["notes"] == "Met at career fair."
    assert updated["status"] == "Screening"

    empty = client.patch(f"/candidates/{cid}", json={})
    assert empty.status_code == 422

    client.delete(f"/candidates/{cid}")
    client.delete(f"/jobs/{job_id}")
