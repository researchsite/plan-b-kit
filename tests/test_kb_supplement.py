"""The plumbing-kb supplement must only ever add to a reply, and never break one. Offline."""
import asyncio
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "fetch-agent"))
import kb_supplement as kb  # noqa: E402

KB_DIR = ROOT / "plumbing-kb"
sys.path.insert(0, str(KB_DIR / "scripts"))
import build_dist  # noqa: E402

CATALOG, FIXTURES = build_dist.load_kb(KB_DIR)
TOOLS = build_dist.tool_lookup(CATALOG)
INDEX = [build_dist.index_row(f, TOOLS) for f in FIXTURES]
BY_ID = {f["fixture_id"]: f for f in FIXTURES}


def ids(text):
    return [r["fixture_id"] for r in kb.match_fixtures(text, INDEX)]


def test_specific_part_matches_one():
    assert ids("my moen 1222 shower cartridge is stuck") == ["moen_positemp_1222"]
    assert ids("delta 1700 shower cartridge") == ["delta_monitor_1700"]
    assert ids("replace the wax ring on my toilet flange") == ["toilet_wax_ring_flange"]
    assert ids("kohler gp800820") == ["kohler_ritetemp_gp800820"]


def test_vague_text_matches_nothing():
    assert ids("fix a dripping faucet") == []
    assert ids("patch a hole in drywall") == []
    assert ids("replace the toilet seat") == []


def test_brand_only_is_ambiguous_and_shows_links_only():
    rows = kb.match_fixtures("moen shower cartridge", INDEX)
    assert len(rows) == 2
    text = kb.format_supplement(rows, None, "https://kb.example")
    assert "might be yours" in text and "Point of no return" not in text


def test_single_match_text_is_labelled_and_short():
    fx = BY_ID["moen_positemp_1222"]
    text = kb.format_supplement([INDEX[[r["fixture_id"] for r in INDEX].index("moen_positemp_1222")]], fx, "https://kb.example")
    assert "adds to the plan above" in text and "check part numbers" in text
    assert "https://kb.example/#moen_positemp_1222" in text
    assert text.count("Point of no return") <= 2


def test_disabled_without_url():
    assert asyncio.run(kb.kb_supplement("moen 1222", base="")) is None


def test_network_failure_returns_none(monkeypatch):
    kb._cache.update(at=0.0, index=None)

    async def boom(client, url):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(kb, "_get", boom)
    assert asyncio.run(kb.kb_supplement("moen 1222", base="https://kb.example")) is None


def test_happy_path_with_fake_site(monkeypatch):
    kb._cache.update(at=0.0, index=None)

    async def fake(client, url):
        if url.endswith("fixtures_index.json"):
            return INDEX
        return BY_ID[url.rsplit("/", 1)[1][:-5]]

    monkeypatch.setattr(kb, "_get", fake)
    out = asyncio.run(kb.kb_supplement("kohler gp800820 stuck", base="https://kb.example"))
    assert out and "Kohler" in out and "Extra from the Plumbing Plan B Library" in out


def test_credit_line_when_a_source_is_shown():
    fx = BY_ID["moen_positemp_1222"]  # its first (high-chance) failure cites a CC BY-SA answer
    row = next(r for r in INDEX if r["fixture_id"] == "moen_positemp_1222")
    text = kb.format_supplement([row], fx, "https://kb.example")
    assert "Credit:" in text and "CC BY-SA" in text and "https://diy.stackexchange.com" in text


def test_no_credit_line_without_sources():
    fx = BY_ID["kohler_ritetemp_gp800820"]  # no community sources
    row = next(r for r in INDEX if r["fixture_id"] == "kohler_ritetemp_gp800820")
    assert "Credit:" not in kb.format_supplement([row], fx, "https://kb.example")
