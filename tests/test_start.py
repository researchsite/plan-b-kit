"""Hosting launcher: the agent talks to the web app inside the same container. Offline."""
import start


def test_agent_points_at_the_local_web_app():
    env = start.agent_env("10000", {"AGENT_SEED": "x", "RENDER_EXTERNAL_URL": "https://example.onrender.com"})
    assert env["PLANB_API_URL"] == "http://127.0.0.1:10000"
    assert env["PLANB_WEB_URL"] == "https://example.onrender.com"
    assert env["AGENT_SEED"] == "x"  # passed through to the agent, never printed


def test_explicit_web_url_is_kept():
    env = start.agent_env("10000", {"PLANB_WEB_URL": "https://mine.example", "RENDER_EXTERNAL_URL": "https://other"})
    assert env["PLANB_WEB_URL"] == "https://mine.example"


def test_no_web_url_is_invented_locally():
    assert "PLANB_WEB_URL" not in start.agent_env("8000", {})


def test_state_is_reported_in_health(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.delenv("PLANB_AGENT_STATE", raising=False)
    assert TestClient(app).get("/api/health").json()["agent_state"] == "not launched by start.py"
    start.set_state("running")
    assert TestClient(app).get("/api/health").json()["agent_state"] == "running"
