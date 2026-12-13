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
