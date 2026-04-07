"""GET /analytics/dashboard (requires DATABASE_URL like other API tests)."""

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


def test_analytics_dashboard_all_returns_shape(client):
    res = client.get("/analytics/dashboard?job_id=all")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body.get("job_id") == "all"
    assert "metrics" in body
    m = body["metrics"]
    assert "total_applicants" in m
    assert "screened_count" in m
    assert "pipeline_status_counts" in body
    assert isinstance(body["candidates"], list)
    assert isinstance(body["top_skill_gaps"], list)
    assert "manual_hours_per_candidate" in body
    assert "hours_saved_estimate" in body


def test_analytics_dashboard_rejects_invalid_job_id(client):
    res = client.get("/analytics/dashboard?job_id=not-a-uuid")
    assert res.status_code == 400


def test_analytics_dashboard_unknown_job_not_found(client):
    res = client.get(f"/analytics/dashboard?job_id={uuid.uuid4()}")
    assert res.status_code == 404
