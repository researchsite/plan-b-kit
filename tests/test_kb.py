"""The Plumbing Plan B Library supplement (app/kb.py). Offline: a fake site, never the network."""
import json
import os
import sys
from pathlib import Path

os.environ["MOCK_LLM"] = "1"

import httpx  # noqa: E402
import pytest  # noqa: E402

from app import kb  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
KB_DIR = ROOT / "plumbing-kb"
sys.path.insert(0, str(KB_DIR / "scripts"))
import build_dist  # noqa: E402

CATALOG, FIXTURES = build_dist.load_kb(KB_DIR)
TOOLS = build_dist.tool_lookup(CATALOG)
INDEX = [build_dist.index_row(f, TOOLS) for f in FIXTURES]
LICENSE = build_dist.load_license(KB_DIR)
BY_ID = {f["fixture_id"]: build_dist.with_license(f, LICENSE) for f in FIXTURES}  # as served by the real build
TOOLS_FILE = json.loads((KB_DIR / "data" / "tools_catalog.json").read_text(encoding="utf-8"))
BASE = "https://kb.example"


def fake_site(url, timeout):
    path = url.removeprefix(BASE)
    if path == "/v1/fixtures_index.json":
        return INDEX
    if path == "/v1/tools_catalog.json":
        return TOOLS_FILE
    if path == "/v1/meta.json":
        return {"api_version": "v1", "counts": {"fixtures": len(INDEX)}, "license": {"name": "CC BY-SA 4.0"}}
    if path.startswith("/v1/fixtures/"):
        return BY_ID[path.rsplit("/", 1)[1][:-5]]
    raise httpx.HTTPError("unknown path " + path)


@pytest.fixture(autouse=True)
def library_on(monkeypatch):
    monkeypatch.setenv("PLUMBING_KB_URL", BASE)
    monkeypatch.setattr(kb, "_get", fake_site)
    kb._cache.update(at=0.0, index=None, tools={}, fixtures={}, down_until=0.0)


def test_a_dead_library_is_not_retried_on_every_request(monkeypatch):
    calls = []

    def boom(url, timeout):
        calls.append(url)
        raise httpx.ConnectError("down")

    monkeypatch.setattr(kb, "_get", boom)
    assert kb.lookup("my moen 1222 shower cartridge") is None
    assert kb.lookup("my moen 1222 shower cartridge") is None
    assert len(calls) == 1


def test_disabled_when_url_is_empty(monkeypatch):
    monkeypatch.setenv("PLUMBING_KB_URL", "")
    assert kb.lookup("my moen 1222 shower cartridge is stuck") is None
    assert kb.status() == {"enabled": False}


def test_network_error_returns_none(monkeypatch):
    def boom(url, timeout):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(kb, "_get", boom)
    assert kb.lookup("my moen 1222 shower cartridge is stuck") is None
    assert kb.status() == {"enabled": True, "ok": False}


def test_bad_json_shape_returns_none(monkeypatch):
    monkeypatch.setattr(kb, "_get", lambda url, timeout: {"oops": 1})
    assert kb.lookup("my moen 1222 shower cartridge is stuck") is None


def test_one_clear_part_with_credits():
    block = kb.lookup("my moen 1222 shower cartridge is stuck")
    assert block["ambiguous"] is False
    assert [f["fixture_id"] for f in block["fixtures"]] == ["moen_positemp_1222"]
    assert block["fixtures"][0]["url"] == f"{BASE}/#moen_positemp_1222"
    assert 1 <= len(block["highlights"]) <= 2
    first = block["highlights"][0]
    assert first["point_of_no_return"] and first["plan_b_steps"]
    source = first["sources"][0]
    assert source["source_author"] and source["source_license"].startswith("CC BY-SA")
    assert source["source_url"].startswith("https://")
    assert block["license"]["required_notice"] and block["license"]["disclaimer"]


def test_match_uses_what_i_see_and_details():
    block = kb.lookup("it is stuck", what_i_see="a shower valve", fixture_details="Moen 1222")
    assert block and block["fixtures"][0]["fixture_id"] == "moen_positemp_1222"


def test_brand_only_is_ambiguous_links_only():
    block = kb.lookup("moen shower cartridge")
    assert block["ambiguous"] is True and block["highlights"] == []
    assert len(block["fixtures"]) == 2 and "license" not in block


@pytest.mark.parametrize("text", ["fix a dripping faucet", "patch a hole in drywall", "replace the toilet seat"])
def test_vague_jobs_match_nothing(text):
    assert kb.lookup(text) is None


def test_rescue_names_skipped_when_catalog_missing(monkeypatch):
    def site_without_tools(url, timeout):
        if url.endswith("tools_catalog.json"):
            raise httpx.ConnectError("no catalog")
        return fake_site(url, timeout)

    monkeypatch.setattr(kb, "_get", site_without_tools)
    block = kb.lookup("my moen 1222 shower cartridge is stuck")
    assert block and all(h["rescue_tools"] == [] for h in block["highlights"])


def test_status_reports_counts():
    out = kb.status()
    assert out["enabled"] and out["ok"] and out["api_version"] == "v1" and out["counts"]["fixtures"] == len(INDEX)


def ids(text):
    return [r["fixture_id"] for r in kb.match_fixtures(text, INDEX)]


def test_specific_parts_match_exactly_one():
    assert ids("my moen 1222 shower cartridge is stuck") == ["moen_positemp_1222"]
    assert ids("delta 1700 shower cartridge") == ["delta_monitor_1700"]
    assert ids("replace the wax ring on my toilet flange") == ["toilet_wax_ring_flange"]
    assert ids("kohler gp800820") == ["kohler_ritetemp_gp800820"]


# ---- through the API (MOCK_LLM=1, fake library) ----
from fastapi.testclient import TestClient  # noqa: E402

import app.main as main  # noqa: E402

client = TestClient(main.app)
STUCK = {"description": "my moen 1222 shower cartridge is stuck"}


def post(body):
    main._usage.clear()  # the per-IP daily limit is not what these tests are about
    headers = {"X-Agent-Secret": main.settings.agent_shared_secret}
    return client.post("/api/plan-text", json=body, headers=headers).json()


def test_api_adds_library_and_never_changes_the_plan(monkeypatch):
    with_library = post(STUCK)
    monkeypatch.setenv("PLUMBING_KB_URL", "")
    without = post(STUCK)
    assert "library" in with_library and "library" not in without
    assert with_library["plan"] == without["plan"]
    assert {k: v for k, v in with_library.items() if k != "library"} == without


def test_api_has_no_library_key_for_vague_jobs():
    assert "library" not in post({"description": "fix a dripping faucet"})


def test_stop_result_never_carries_library():
    result = post({"description": "gas line smell near my moen 1222 shower cartridge"})
    assert result["status"] == "stop" and "library" not in result


def test_health_and_library_status():
    assert client.get("/api/health").json()["library"]["enabled"] in (True, False)
    assert client.get("/api/library/status").json()["ok"] is True


def test_every_part_chip_finds_exactly_its_own_part():
    chips = kb.parts()
    assert len(chips) == len(INDEX) and all(c["topic"] != "Other" for c in chips)
    for chip in chips:
        assert ids(chip["query"]) == [chip["fixture_id"]], chip


def test_chips_empty_when_library_off(monkeypatch):
    monkeypatch.setenv("PLUMBING_KB_URL", "")
    assert kb.parts() == []
    main._usage.clear()
    assert client.get("/api/library/parts").json() == []


def test_chips_endpoint_lists_parts():
    assert len(client.get("/api/library/parts").json()) == len(INDEX)


# ---- live progress steps ----
def stream_events(**form):
    main._usage.clear()
    response = client.post("/api/analyze/stream", data=form)
    return [json.loads(line) for line in response.text.splitlines() if line]


def test_stream_sends_real_steps_then_the_same_result():
    note = "my moen 1222 shower cartridge is stuck"
    events = stream_events(note=note)
    steps = [e["text"] for e in events if e["event"] == "step"]
    assert events[-1]["event"] == "result" and len(steps) >= 4
    assert any("Safety check" in s for s in steps) and any("Found tips for" in s for s in steps)
    main._usage.clear()
    assert events[-1]["data"] == client.post("/api/analyze", data={"note": note}).json()


def test_stream_says_when_a_vague_job_has_no_part_match():
    steps = [e["text"] for e in stream_events(note="fix a dripping faucet") if e["event"] == "step"]
    assert any("No part-specific match" in s for s in steps)


def test_stream_errors_arrive_as_an_event():
    original = main._llm

    class Bad:
        def json_call(self, *args, **kwargs):
            raise ValueError("garbled")

    main._llm = Bad()
    try:
        events = stream_events(note="dripping faucet")
    finally:
        main._llm = original
    assert events[-1]["event"] == "error" and events[-1]["status"] == 502


def test_stream_rejects_an_empty_job():
    main._usage.clear()
    assert client.post("/api/analyze/stream", data={"note": ""}).status_code == 400
