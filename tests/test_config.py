from app.config import NEBIUS_DEFAULT_BASE_URL, get_settings


def test_nebius_base_url_defaults_when_empty(monkeypatch):
    monkeypatch.setenv("NEBIUS_BASE_URL", "")
    assert get_settings().llm_base_url == NEBIUS_DEFAULT_BASE_URL
    assert NEBIUS_DEFAULT_BASE_URL == "https://api.tokenfactory.nebius.com/v1"


def test_llm_timeout_is_capped_at_15_seconds(monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "60")
    assert get_settings().llm_timeout_seconds == 15.0
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "")
    assert get_settings().llm_timeout_seconds == 14.0
