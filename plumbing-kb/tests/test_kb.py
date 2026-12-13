"""Offline tests for the plumbing KB. Run: pytest plumbing-kb/tests -q"""
import sys
from pathlib import Path

KB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KB / "scripts"))

import build_dist  # noqa: E402
import validate_kb  # noqa: E402


def test_kb_validates():
    errors, _ = validate_kb.validate()
    assert errors == []


def test_every_task_has_plan_b_and_pro_line():
    _, fixtures = build_dist.load_kb()
    assert len(fixtures) >= 10
    for fx in fixtures:
        for t in fx["tasks"]:
            assert any(r["tier"] == "PRE_JOB_INSURANCE" for r in t["tools"]), fx["fixture_id"]
            assert t["stop_and_call_pro"], fx["fixture_id"]


def test_linter_blocks_bad_advice():
    assert validate_kb.lint_text("Smear Vaseline on the rubber O-ring.")
    assert validate_kb.lint_text("Use a propane torch to loosen the PEX fitting.")
    assert validate_kb.lint_text("Mix bleach with ammonia for a stronger cleaner.")
    assert validate_kb.lint_text("Spray WD-40 on the seals.")


def test_linter_allows_warnings():
    assert not validate_kb.lint_text("Never use petroleum jelly on rubber seals.")
    assert not validate_kb.lint_text("Do not use a torch near CPVC.")
    assert not validate_kb.lint_text("Never mix bleach with ammonia.")


def test_cc_by_sa_requires_attribution(tmp_path):
    import json, shutil
    root = tmp_path / "kb"
    shutil.copytree(KB / "schema", root / "schema")
    shutil.copytree(KB / "data", root / "data")
    p = root / "data" / "fixtures" / "toilet_wax_ring_flange.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["images"][0]["source_license"] = "CC BY-SA 4.0"
    p.write_text(json.dumps(d), encoding="utf-8")
    errors, _ = validate_kb.validate(root)
    assert any("requires source_url" in e for e in errors)
    assert any("requires source_author" in e for e in errors)


def test_unknown_tool_reference_fails(tmp_path):
    import json, shutil
    root = tmp_path / "kb"
    shutil.copytree(KB / "schema", root / "schema")
    shutil.copytree(KB / "data", root / "data")
    p = root / "data" / "fixtures" / "toilet_wax_ring_flange.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["tasks"][0]["tools"][0]["tool_id"] = "does_not_exist"
    p.write_text(json.dumps(d), encoding="utf-8")
    errors, _ = validate_kb.validate(root)
    assert any("unknown tool_id" in e for e in errors)


def test_index_rows_searchable():
    catalog, fixtures = build_dist.load_kb()
    tools = build_dist.tool_lookup(catalog)
    rows = [build_dist.index_row(f, tools) for f in fixtures]
    moen = [r for r in rows if "moen" in r["search_text"]]
    assert len(moen) == 2 and all(r["insurance_tool_ids"] for r in rows)


def test_demo_identify_endpoint():
    import pytest
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    import importlib.util
    spec = importlib.util.spec_from_file_location("kb_app", KB / "app" / "main.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    import os
    for k in ("GEMINI_API_KEY", "OPENAI_API_KEY"):
        os.environ.pop(k, None)
    c = TestClient(mod.app)
    r = c.post("/api/identify", files={"image": ("a.jpg", b"\xff\xd8fake", "image/jpeg")}, data={"hint": "moen shower cartridge stuck"})
    j = r.json()
    assert r.status_code == 200 and j["demo"] and j["matched"] and j["fixture_id"].startswith("moen")
    assert j["pre_job_insurance_tools"] and j["point_of_no_return_warnings"] and j["stop_and_call_pro"]
    assert c.post("/api/identify", files={"image": ("a.txt", b"x", "text/plain")}).status_code == 415


def test_sourced_failures_carry_attribution():
    _, fixtures = build_dist.load_kb()
    rows = build_dist.attribution(fixtures)
    assert len(rows) >= 20
    for r in rows:
        assert r["source_url"].startswith("https://") and r["source_author"] and r["source_license"].startswith("CC BY-SA")
        assert r["used_in"]


def test_tools_are_brand_neutral():
    catalog, _ = build_dist.load_kb()
    ids = {t["tool_id"] for t in catalog["tools"]}
    assert "cartridge_puller" in ids
    assert not any(b in i for i in ids for b in ("moen", "delta", "ona_", "fluidmaster", "sharkbite"))


def test_missing_attribution_on_source_fails(tmp_path):
    import json, shutil
    root = tmp_path / "kb"
    shutil.copytree(KB / "schema", root / "schema")
    shutil.copytree(KB / "data", root / "data")
    p = root / "data" / "fixtures" / "bathtub_drain_stopper_strainer.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    del d["tasks"][0]["failure_modes"][0]["sources"][0]["source_author"]
    p.write_text(json.dumps(d), encoding="utf-8")
    errors, _ = validate_kb.validate(root)
    assert any("source_author" in e for e in errors)


def test_index_has_review_fields():
    catalog, fixtures = build_dist.load_kb()
    tools = build_dist.tool_lookup(catalog)
    rows = {r["fixture_id"]: r for r in (build_dist.index_row(f, tools) for f in fixtures)}
    assert all(isinstance(r["has_real_photos"], bool) and isinstance(r["unverified_tools"], list) for r in rows.values())
    assert any("Cartridge puller" in n for n in rows["moen_positemp_1222"]["unverified_tools"])
    assert rows["bathtub_drain_stopper_strainer"]["sourced_failures"] == 3


def test_license_in_every_served_file(tmp_path):
    import json, shutil
    root = tmp_path / "kb"
    for d in ("schema", "data", "site", "scripts"):
        shutil.copytree(KB / d, root / d)
    dist = build_dist.build(root)
    v1 = dist / "v1"
    lic = json.loads((v1 / "license.json").read_text(encoding="utf-8"))
    assert lic["dataset_license"]["name"].startswith("CC BY-SA") and lic["attribution_rules"] and lic["disclaimer"]
    assert json.loads((v1 / "meta.json").read_text(encoding="utf-8"))["license"]["required_notice"]
    for f in (v1 / "fixtures").glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        assert d["license"]["required_notice"] and d["license"]["disclaimer"]
        has_sources = any(fm.get("sources") for t in d["tasks"] for fm in t["failure_modes"])
        assert d["license"]["requires_attribution"] == has_sources or any(i["requires_attribution"] and i["display_ok"] for i in d["images"])
        assert all("display_ok" in i for i in d["images"])
    idx = json.loads((v1 / "fixtures_index.json").read_text(encoding="utf-8"))
    assert all("requires_attribution" in r for r in idx)


def test_verified_image_needs_real_licence_and_credit(tmp_path):
    import json, shutil
    root = tmp_path / "kb"
    shutil.copytree(KB / "schema", root / "schema")
    shutil.copytree(KB / "data", root / "data")
    p = root / "data" / "fixtures" / "toilet_wax_ring_flange.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["images"][0].pop("needs_url_verification")  # still PLACEHOLDER + example.com
    p.write_text(json.dumps(d), encoding="utf-8")
    assert any("verified image needs a real licence" in e for e in validate_kb.validate(root)[0])
    d["images"][0].update({"url": "https://upload.example.org/a.jpg", "source_license": "CC BY 4.0"})
    p.write_text(json.dumps(d), encoding="utf-8")
    errs = validate_kb.validate(root)[0]
    assert any("requires source_author" in e for e in errs) and any("requires source_url" in e for e in errs)
