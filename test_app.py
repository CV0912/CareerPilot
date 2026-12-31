"""Offline integration tests using synthetic data and an isolated database."""

import os
import uuid
from io import BytesIO
from tempfile import TemporaryDirectory

from docx import Document
from fastapi.testclient import TestClient

temp = TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(
    DATABASE_URL="sqlite:///" + temp.name + "/test.db",
    SEMANTIC="0",
    GEMINI_FDE_TALENT_HUNT_KEY="",
    MCP_URL="",
)
from server import app
import jobs


def test_chat_and_feedback():
    client = TestClient(app)
    query = dict(chat=str(uuid.uuid4()), question="How long is the AI FDE Accelerator?")
    assert client.post("/api/chat", data=query).is_success
    turn = client.get("/api/history").json()[0]
    assert "6-week" in turn["sources"][0][1]
    client.post(f"/api/rate/{turn['id']}", data={"rating": "Happy"})
    assert client.get("/api/history").json()[0]["rating"] == "Happy"
    assert TestClient(app).get("/api/history").json() == []


def test_upload_and_ranking(monkeypatch):
    async def search(name, query):
        assert name == "search_jobs_by_resume"
        assert "Python" in query and "Alice" not in query
        job = dict(title="Python SQL", url="https://example.org/1")
        return [dict(title="React", url="https://example.org/2"), job, job]

    monkeypatch.setenv("MCP_URL", "mock")
    monkeypatch.setattr(jobs, "_search", search)
    client = TestClient(app)
    doc = Document()
    doc.add_paragraph("Alice, BTech, Python, 2 years")
    stream = BytesIO()
    doc.save(stream)
    response = client.post(
        "/api/chat",
        data=dict(chat=str(uuid.uuid4()), question="Match my résumé"),
        files={"resume": ("test.docx", stream.getvalue())},
    )
    assert response.is_success
    turn = client.get("/api/history").json()[0]
    assert len(turn["jobs"]) == 2
    assert turn["jobs"][0]["gaps"] == ["SQL"]
    assert "Alice" not in str(turn)


def test_standard_pricing(monkeypatch):
    from assistant_core import estimate_cost
    from pytest import approx

    monkeypatch.setenv("INPUT_RATE", "0.30")
    monkeypatch.setenv("CACHED_INPUT_RATE", "0.03")
    monkeypatch.setenv("OUTPUT_RATE", "2.50")
    assert estimate_cost(977, 82) == approx(0.0004981)
    assert estimate_cost(1000, 100, 500) == approx(0.000415)


def test_markdown_job_cards():
    rows = jobs.parse_listings("""1. **Engineer** at Example
    Experience: 2-5 yrs | Location: Hyderabad | Skills: Python, SQL
    Apply: https://example.org/job
    2. **Intern**
    Mode: hybrid | Location: Mumbai | Experience: Fresher
    Apply: https://example.org/intern""")
    ranked = jobs.rank(rows, dict(skills=["Python"], years=2), "Hyderabad")
    assert [job["minimum"] for job in ranked] == [2, 0]
    assert ranked[0]["gaps"] == ["SQL"]
