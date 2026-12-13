"""Nebius power-up checks. Offline: a fake model stands in for Token Factory."""
import os

os.environ["MOCK_LLM"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.main as main  # noqa: E402
from app.llm import LLMResult, extract_json  # noqa: E402

client = TestClient(main.app)


class BadModel:
    """Returns text that is not JSON, like a model that ignored the format."""
    def json_call(self, *args, **kwargs):
        return LLMResult(data=extract_json("Sorry, I cannot help with that."),
                         model="fake", latency_ms=1)


class LiveLookingModel:
    def json_call(self, system, user_text, image_b64=None, max_tokens=700):
        return LLMResult({"job_id": "faucet_cartridge", "what_i_see": "faucet",
                          "fixture_details": "", "confidence": 0.9,
                          "safety": "ok", "safety_reason": ""},
                         "real/model-name", 321)


@pytest.fixture
def swap_model():
    original = main._llm
    yield lambda model: setattr(main, "_llm", model)
    main._llm = original


def test_malformed_model_output_is_a_clean_502(swap_model):
    swap_model(BadModel())
    response = client.post("/api/analyze", data={"note": "dripping faucet"})
    assert response.status_code == 502
    assert "garbled" in response.json()["detail"]


def test_telemetry_reports_the_models_real_name_and_latency(swap_model):
    swap_model(LiveLookingModel())
    data = client.post("/api/analyze", data={"note": "dripping faucet"}).json()
    assert data["telemetry"][0]["model"] == "real/model-name"
    assert data["telemetry"][0]["latency_ms"] == 321


def test_mock_mode_is_flagged_as_simulated():
    assert client.get("/api/health").json()["simulated"] is True


def test_no_token_numbers_are_invented():
    data = client.post("/api/analyze", data={"note": "dripping faucet"}).json()
    assert "tokens" not in str(data).lower()
