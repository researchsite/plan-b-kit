"""Run with:  pytest -q   (no API key needed; uses fakes)"""
import os

os.environ["MOCK_LLM"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.knowledge import load_jobs  # noqa: E402
from app.llm import LLMResult, MockLLM, extract_json  # noqa: E402
from app.main import app  # noqa: E402
from app.planner import build_plan  # noqa: E402
from app.tracking import build_payload, hashed_user  # noqa: E402

client = TestClient(app)


def test_knowledge_base_is_valid():
    jobs = load_jobs()
    assert len(jobs) >= 10
    for job in jobs.values():
        assert job["goes_wrong"], f"{job['id']} needs at least one Plan B"
        assert job["stop_and_call_pro"]


def test_known_job_uses_curated_plan_with_one_call():
    calls = []

    class CountingLLM(MockLLM):
        def json_call(self, *args, **kwargs):
            calls.append(1)
            return super().json_call(*args, **kwargs)

    result = build_plan(CountingLLM(), "my kitchen faucet drips")
    assert result["source"] == "curated"
    assert result["plan"]["id"] == "faucet_cartridge"
    assert len(calls) == 1  # no second AI call for known jobs


def test_typed_text_wins_over_photo():
    seen = []

    class SpyLLM(MockLLM):
        def json_call(self, system, user, *args, **kwargs):
            seen.append(user)
            return super().json_call(system, user, *args, **kwargs)

    build_plan(SpyLLM(), "kitchen faucet drips", image_b64="AAAA")
    assert "wins if the photo shows something else" in seen[0]
    assert "kitchen faucet drips" in seen[0]
    seen.clear()
    build_plan(SpyLLM(), "kitchen faucet drips")  # no photo: text is sent as typed
    assert seen[0] == "kitchen faucet drips"


def test_unknown_job_is_ai_generated_and_labeled():
    result = build_plan(MockLLM(), "fix my bike chain")
    assert result["source"] == "ai"
    assert result["plan"]["verified"] is False
    assert len(result["telemetry"]) == 2


def test_dangerous_job_stops():
    result = build_plan(MockLLM(), "move my gas line")
    assert result["status"] == "stop"
    assert "plan" not in result
    assert "air filter" in result["stop_hint"]  # a way forward, without weakening the stop


def test_low_confidence_is_flagged():
    class UnsureLLM:
        def json_call(self, *a, **k):
            return LLMResult({"job_id": "showerhead", "confidence": 0.2, "safety": "ok"},
                             "fake", 1)

    assert build_plan(UnsureLLM(), "something")["status"] == "unsure"


def test_extract_json_handles_fences_and_prose():
    assert extract_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here: {"b": 2} done') == {"b": 2}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_tracking_hash_never_contains_raw_sender():
    sender = "agent1qexampleaddress"
    payload = build_payload("plan-b-kit-55104e", "fetch", "secret-key", sender)
    assert payload["hashed_person_id"].startswith("u_")
    assert len(payload["hashed_person_id"]) == 26
    assert sender not in str(payload)


def test_tracking_hash_matches_official_snippet():
    # Same computation as the Merry Shipmas snippet (hmac.digest over project:channel:sender)
    import hmac as _hmac
    key, sender = "secret-key", "agent1qexampleaddress"
    expected = "u_" + _hmac.digest(key.encode(), f"plan-b-kit-55104e:fetch:{sender}".encode(),
                                   "sha256").hex()[:24]
    assert hashed_user(key, "plan-b-kit-55104e", "fetch", sender) == expected


def test_api_analyze_with_note_only():
    response = client.post("/api/analyze", data={"note": "running toilet"})
    assert response.status_code == 200
    assert response.json()["plan"]["id"] == "running_toilet"


def test_api_rejects_empty_request():
    assert client.post("/api/analyze", data={"note": ""}).status_code == 400


def test_api_rejects_non_image_upload():
    response = client.post("/api/analyze", files={"image": ("x.txt", b"hello", "text/plain")})
    assert response.status_code == 400


def test_api_plan_text_and_feedback():
    from app.main import settings
    headers = {"X-Agent-Secret": settings.agent_shared_secret}  # .env may set a secret
    assert client.post("/api/plan-text", json={"description": "clogged sink"},
                       headers=headers).status_code == 200
    assert client.post("/api/feedback", json={"job_id": "x", "helpful": True}).status_code == 200


def test_homepage_and_health():
    assert "Plan B Kit" in client.get("/").text
    assert client.get("/api/health").json()["ok"] is True


def test_unverified_plan_is_not_called_human_checked():
    steps = []
    result = build_plan(MockLLM(), "my kitchen faucet drips", progress=steps.append)
    assert result["source"] == "curated"
    matched = [s for s in steps if s.startswith("Matched a")][0]
    if result["plan"]["verified"]:
        assert "human-checked" in matched
    else:
        assert "human-checked" not in matched and "curated (draft)" in matched


def test_unreadable_photo_falls_back_to_the_typed_description(monkeypatch):
    import app.main as main

    class PhotoFails(MockLLM):
        def json_call(self, system, user, image_b64=None, max_tokens=700):
            if image_b64:
                raise RuntimeError("provider rejected the image")
            return super().json_call(system, user, None, max_tokens)

    monkeypatch.setattr(main, "get_llm", lambda: PhotoFails())
    steps = []
    result = main.run_plan("kitchen faucet drips", "AAAA", steps.append)
    assert result["plan"]["id"] == "faucet_cartridge"
    assert any("couldn't read that photo" in s for s in steps)

    with pytest.raises(main.HTTPException) as err:  # no words typed: a clear message, not a hang
        main.run_plan("", "AAAA")
    assert "photo" in err.value.detail
