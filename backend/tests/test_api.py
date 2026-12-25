from fastapi.testclient import TestClient
import pytest

from app import main
from app.config import Settings
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def use_local_extraction(monkeypatch):
    monkeypatch.setattr(main, "settings", Settings(extraction_mode="local"))


def test_health_and_example():
    assert client.get("/health").status_code == 200
    example = client.get("/example").json()
    assert example["engine"] == "local"
    assert example["analysis"]["readiness"] == {
        "confirmed": 2, "total": 7, "unclear": 2, "missing": 3, "percentage": 28.6}


def test_analyse_preserves_source_and_returns_structured_fields():
    text = "  We need a bakery website with online ordering.\nLaunch in two weeks.  "
    response = client.post("/analyse", json={"client_text": text, "project_type": "web"})
    assert response.status_code == 200
    data = response.json()
    assert data["client_text"] == text
    assert data["analysis"]["readiness"]["confirmed"] == 3
    assert all(evidence["quote"] in text for field in data["analysis"]["confirmed"] for evidence in field["evidence"])


def test_reply_and_reviewed_fields():
    response = client.post("/analyse", json={"client_text": "We need a website. Launch in two weeks; launch in two months.",
        "reply_text": "Launch in three weeks.", "reviewed_fields": {"budget": "$5,000"}})
    assert response.status_code == 200
    confirmed = {item["field"]: item for item in response.json()["analysis"]["confirmed"]}
    assert any(entry["source"] == "reply" for entry in confirmed["launch_date"]["evidence"])
    assert any(entry["source"] == "client" and not entry["active"] for entry in confirmed["launch_date"]["evidence"])
    unclear = {item["field"]: item for item in response.json()["analysis"]["unclear"]}
    assert unclear["budget"]["reviewed"] and unclear["budget"]["verification"] == "unsupported"


def test_invalid_inputs():
    for payload in ({"client_text": " "}, {"client_text": "x", "project_type": "unknown"},
                    {"client_text": "x", "reviewed_fields": {"platform": "iOS"}},
                    {"client_text": "x", "reviewed_fields": {"budget": "x" * 501}}):
        assert client.post("/analyse", json=payload).status_code == 422


def test_frontend_is_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "Turn requests into clear briefs" in response.text
