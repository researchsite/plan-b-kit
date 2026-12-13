"""Standalone demo: photograph a plumbing part, get its Plan B.

Run (from plumbing-kb/):  uvicorn app.main:app --reload
Data comes from KB_BASE_URL (e.g. the GitHub Pages site), else ../dist/v1, else it is
built in memory from ../data. With no GEMINI_API_KEY or OPENAI_API_KEY the app runs in
an offline DEMO mode that matches by a typed hint (or a stable guess) and says so.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

import requests
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse

KB_ROOT = Path(__file__).resolve().parent.parent  # plumbing-kb/
sys.path.insert(0, str(KB_ROOT / "scripts"))
import build_dist  # noqa: E402  (reuse the exact index builder the static site uses)


def _load_env_file() -> None:
    """Tiny .env reader so the app has no extra dependency. Never prints values."""
    path = Path(__file__).resolve().parent / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env_file()

MAX_BYTES = 8 * 1024 * 1024
ALLOWED = {"image/jpeg", "image/png", "image/webp"}
STATES = ["OEM_CLEAN", "INSTALLED_INTACT", "CALCIFIED_STUCK", "BROKEN_INSIDE_VALVE"]

app = FastAPI(title="Plumbing Plan B: photo identify demo", version="1.0.0")


# --------------------------------------------------------------------- data
@lru_cache(maxsize=1)
def load_kb() -> dict:
    base = os.getenv("KB_BASE_URL", "").rstrip("/")
    if base:
        get = lambda p: requests.get(f"{base}/v1/{p}", timeout=15).json()  # noqa: E731
        source = base
        index, catalog = get("fixtures_index.json"), get("tools_catalog.json")
        fetch_fixture = lambda fid: get(f"fixtures/{fid}.json")  # noqa: E731
    else:
        v1 = KB_ROOT / "dist" / "v1"
        if (v1 / "fixtures_index.json").exists():
            source = str(v1)
            index = json.loads((v1 / "fixtures_index.json").read_text(encoding="utf-8"))
            catalog = json.loads((v1 / "tools_catalog.json").read_text(encoding="utf-8"))
            fetch_fixture = lambda fid: json.loads((v1 / "fixtures" / f"{fid}.json").read_text(encoding="utf-8"))  # noqa: E731
        else:
            source = str(KB_ROOT / "data") + " (built in memory)"
            catalog, fixtures = build_dist.load_kb(KB_ROOT)
            tools = build_dist.tool_lookup(catalog)
            index = [build_dist.index_row(f, tools) for f in fixtures]
            by_id = {f["fixture_id"]: f for f in fixtures}
            fetch_fixture = lambda fid: by_id[fid]  # noqa: E731
    return {"index": index, "tools": {t["tool_id"]: t for t in catalog["tools"]}, "fetch": fetch_fixture, "source": source}


def provider() -> str:
    if os.getenv("GEMINI_API_KEY"):
        return "gemini"
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    return "demo"


# ------------------------------------------------------------------ matching
VISION_PROMPT = """You identify a plumbing part from a photo for a DIY helper.
Choose the best match from this list (fixture_id: description) or "unknown".
%s
Also pick the part's condition: one of OEM_CLEAN, INSTALLED_INTACT, CALCIFIED_STUCK, BROKEN_INSIDE_VALVE.
Reply with JSON only: {"fixture_id": "...", "state": "...", "confidence": 0.0-1.0, "reason": "one short sentence"}"""


def llm_match(image: bytes, mime: str, index: list[dict]) -> dict:
    catalog = "\n".join(f"- {r['fixture_id']}: {r['brand']} {r['model_series']}; " + "; ".join(r["visual_identifiers"][:3]) for r in index)
    prompt = VISION_PROMPT % catalog
    which = provider()
    if which == "gemini":
        model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
            json={"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": mime, "data": base64.b64encode(image).decode()}}]}],
                  "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 300}},
            timeout=40,
        )
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    else:
        r = requests.post(
            os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1") + "/chat/completions",
            headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
            json={"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "response_format": {"type": "json_object"}, "max_tokens": 300,
                  "messages": [{"role": "user", "content": [
                      {"type": "text", "text": prompt},
                      {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(image).decode()}"}}]}]},
            timeout=40,
        )
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
    return json.loads(text)


def demo_match(image: bytes, hint: str, index: list[dict]) -> dict:
    """Offline: score the typed hint against the index; otherwise pick a stable guess from the image bytes."""
    words = [w for w in re.findall(r"[a-z0-9]+", hint.lower()) if len(w) > 1]
    best, score = None, 0
    for row in index:
        ident = f"{row['brand']} {row['model_series']} {row['oem_part_number']}".lower()
        s = sum(3 if w in ident else 1 for w in words if w in row["search_text"])
        if s > score:
            best, score = row, s
    state = "CALCIFIED_STUCK" if re.search(r"stuck|seiz|crust|scale|calcif|won'?t", hint.lower()) else "INSTALLED_INTACT"
    if best:
        return {"fixture_id": best["fixture_id"], "state": state, "confidence": min(0.9, 0.2 + 0.1 * score),
                "reason": "Matched your typed description (demo mode, the photo was not analysed)."}
    pick = index[int(hashlib.sha256(image).hexdigest(), 16) % len(index)]
    return {"fixture_id": pick["fixture_id"], "state": state, "confidence": 0.1,
            "reason": "Demo mode: no AI key is set, so this is only a placeholder guess. Type a hint like 'moen shower stuck'."}


def build_result(match: dict, kb: dict, mode: str) -> dict:
    ids = {r["fixture_id"] for r in kb["index"]}
    fid = match.get("fixture_id")
    state = match.get("state") if match.get("state") in STATES else "INSTALLED_INTACT"
    try:
        conf = max(0.0, min(1.0, float(match.get("confidence", 0))))
    except (TypeError, ValueError):
        conf = 0.0
    base = {"mode": mode, "demo": mode == "demo", "confidence": conf, "reason": str(match.get("reason", ""))[:300],
            "disclaimer": "General guidance, not professional advice. Check part numbers with the maker."}
    if fid not in ids:
        return {**base, "matched": False, "message": "I could not match this to a known part. Try a clearer photo of the part, or describe it."}

    fx = kb["fetch"](fid)
    tools = kb["tools"]
    insurance, mandatory, warnings, stops = [], [], [], []
    seen: set[str] = set()
    for task in fx["tasks"]:
        for ref in task["tools"]:
            t = tools.get(ref["tool_id"])
            if not t:
                continue
            entry = {"tool_id": ref["tool_id"], "name": t["canonical_name"], "avg_cost_usd": t["avg_cost_usd"], "rentable": t["rentable"], "why": ref.get("why", "")}
            if ref["tier"] == "PRE_JOB_INSURANCE" and ref["tool_id"] not in {i["tool_id"] for i in insurance}:
                insurance.append(entry)
            elif ref["tier"] == "MANDATORY" and ref["tool_id"] not in seen:
                mandatory.append(entry)
                seen.add(ref["tool_id"])
        for f in task["failure_modes"]:
            warnings.append({"failure": f["title"], "likelihood": f.get("likelihood", ""), "point_of_no_return": f["point_of_no_return_warning"],
                             "plan_b_steps": f["contingency_steps"],
                             "rescue_tools": [tools[i]["canonical_name"] for i in f.get("rescue_tool_ids", []) if i in tools]})
        stops += task["stop_and_call_pro"]
    # Condition-specific nudge: a stuck part means the rescue tools are not optional.
    note = "Your part looks stuck. Treat the Plan B tools as required before you start." if state in ("CALCIFIED_STUCK", "BROKEN_INSIDE_VALVE") else ""
    return {**base, "matched": True, "fixture_id": fid, "part": f"{fx['brand']} {fx['model_series']}", "oem_part_number": fx["oem_part_number"],
            "part_number_verified": fx.get("part_number_verified", False), "condition": state, "condition_note": note,
            "task": fx["tasks"][0]["task_name"], "mandatory_tools": mandatory, "pre_job_insurance_tools": insurance,
            "insurance_cost_usd": round(sum(i["avg_cost_usd"] for i in insurance), 2),
            "point_of_no_return_warnings": warnings, "stop_and_call_pro": list(dict.fromkeys(stops))}


# ----------------------------------------------------------------------- API
@app.get("/api/health")
def health():
    kb = load_kb()
    return {"ok": True, "provider": provider(), "fixtures": len(kb["index"]), "kb_source": kb["source"]}


@app.get("/api/fixtures")
def fixtures():
    return [{k: r[k] for k in ("fixture_id", "brand", "model_series", "oem_part_number", "category")} for r in load_kb()["index"]]


@app.post("/api/identify")
async def identify(image: UploadFile = File(...), hint: str = Form("")):
    if image.content_type not in ALLOWED:
        raise HTTPException(415, "Upload a JPEG, PNG or WebP photo.")
    data = await image.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(400, "Empty file.")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Photo is over 8 MB. Shrink it and try again.")
    kb = load_kb()
    mode = provider()
    if mode == "demo":
        match = demo_match(data, hint[:200], kb["index"])
    else:
        try:
            match = llm_match(data, image.content_type, kb["index"])
        except (requests.RequestException, ValueError, KeyError, IndexError):
            # Never echo upstream bodies: they can contain request details.
            match = demo_match(data, hint[:200], kb["index"])
            match["reason"] = "The AI service did not answer, so this is a demo-mode guess. " + match["reason"]
            mode = "demo"
    return build_result(match, kb, mode)


@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Plumbing Plan B: photo check</title>
<style>
:root{--bg:#f6f1e9;--panel:#fffdf9;--ink:#241f1a;--muted:#6b6258;--line:#e2d8c8;--accent:#c2410c;--bad:#b42318;--bad-bg:#fdecea;--ok:#177a4a;--ok-bg:#e8f5ee;--warn-bg:#fff4d6}
@media(prefers-color-scheme:dark){:root{--bg:#16130f;--panel:#201b16;--ink:#f1eadf;--muted:#a79b8b;--line:#3a3229;--accent:#f08a4b;--bad:#ff8f84;--bad-bg:#3a1f1c;--ok:#5fd49a;--ok-bg:#16301f;--warn-bg:#352b12}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:760px;margin:0 auto;padding:20px 16px 60px}h1{margin:0 0 4px}h1 span{color:var(--accent)}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px;margin:14px 0}
input[type=text]{width:100%;font:inherit;padding:10px;border-radius:10px;border:2px solid var(--line);background:var(--bg);color:var(--ink);margin:8px 0}
button.go{font:inherit;background:var(--accent);color:#fff;border:0;border-radius:10px;padding:11px 18px;cursor:pointer;font-weight:600}
button.go:disabled{opacity:.5}img#pv{max-width:100%;max-height:260px;border-radius:10px;margin-top:10px;display:none}
.banner{background:var(--warn-bg);border-radius:10px;padding:8px 12px;font-size:.9rem;margin:10px 0}
.pnr{background:var(--bad-bg);color:var(--bad);border-radius:10px;padding:8px 12px;margin:8px 0;font-size:.92rem}
.ins{background:var(--ok-bg);border:1px solid var(--ok);border-radius:12px;padding:12px}
.ins li{margin:4px 0}.muted{color:var(--muted);font-size:.88rem}h3{margin:14px 0 6px}
.conf{height:8px;border-radius:4px;background:var(--line);overflow:hidden}.conf i{display:block;height:100%;background:var(--accent)}
</style></head><body><main>
<h1>Plumbing <span>Plan B</span>: photo check</h1>
<p class="muted">Take a photo of the part. I'll tell you what it is, the cheap tool to buy before you start, and where it can go wrong.</p>
<div class="card">
<input id="file" type="file" accept="image/*" capture="environment">
<img id="pv" alt="Your photo">
<input id="hint" type="text" maxlength="200" placeholder="Optional: describe it, e.g. 'moen shower, handle stuck'">
<button class="go" id="go" disabled>Check my part</button>
</div>
<div id="out"></div>
<p class="muted">General guidance, not professional advice. Gas, electrical panel and structural work: call a licensed pro.</p>
</main><script>
"use strict";
function el(t,c,x){var n=document.createElement(t);if(c)n.className=c;if(x!=null)n.textContent=x;return n}
var file=document.getElementById("file"),go=document.getElementById("go"),out=document.getElementById("out"),pv=document.getElementById("pv");
function shrink(f,cb){var img=new Image();img.onload=function(){var s=Math.min(1,1024/Math.max(img.width,img.height));var c=document.createElement("canvas");c.width=img.width*s;c.height=img.height*s;c.getContext("2d").drawImage(img,0,0,c.width,c.height);c.toBlob(cb,"image/jpeg",.85)};img.src=URL.createObjectURL(f)}
file.addEventListener("change",function(){var f=file.files[0];go.disabled=!f;if(f){pv.src=URL.createObjectURL(f);pv.style.display="block"}});
function money(n){return "$"+(Math.round(n*100)/100)}
function tools(list){var u=el("ul");list.forEach(function(t){u.appendChild(el("li",null,t.name+" ("+money(t.avg_cost_usd)+(t.rentable?", can rent":"")+")"+(t.why?" - "+t.why:"")))});return u}
function show(r){out.textContent="";var c=el("div","card");out.appendChild(c);
 if(r.demo)c.appendChild(el("div","banner","DEMO MODE: no AI key is set, so the photo was not analysed. Add GEMINI_API_KEY or OPENAI_API_KEY for real matching."));
 if(!r.matched){c.appendChild(el("p",null,r.message));return}
 c.appendChild(el("h2",null,r.part));c.appendChild(el("div","muted","Part "+r.oem_part_number+(r.part_number_verified?"":" (unverified) - check with the maker")+" - job: "+r.task));
 var cf=el("div","conf");var i=el("i");i.style.width=Math.round(r.confidence*100)+"%";cf.appendChild(i);c.appendChild(cf);
 c.appendChild(el("div","muted","Confidence "+Math.round(r.confidence*100)+"%. Condition: "+r.condition.replace(/_/g," ").toLowerCase()+". "+r.reason));
 if(r.condition_note)c.appendChild(el("div","banner",r.condition_note));
 c.appendChild(el("h3",null,"Plan B: buy these on the same trip (about "+money(r.insurance_cost_usd)+")"));
 var b=el("div","ins");b.appendChild(tools(r.pre_job_insurance_tools));c.appendChild(b);
 c.appendChild(el("h3",null,"You'll also need"));c.appendChild(tools(r.mandatory_tools));
 c.appendChild(el("h3",null,"Where it can go wrong"));
 r.point_of_no_return_warnings.forEach(function(w){var d=el("div");d.appendChild(el("b",null,w.failure+(w.likelihood?" ("+w.likelihood+" chance)":"")));
  d.appendChild(el("div","pnr","Point of no return: "+w.point_of_no_return));var o=el("ol");w.plan_b_steps.forEach(function(s){o.appendChild(el("li",null,s))});d.appendChild(o);c.appendChild(d)});
 c.appendChild(el("h3",null,"Stop and call a pro if..."));var u=el("ul");r.stop_and_call_pro.forEach(function(s){u.appendChild(el("li",null,s))});c.appendChild(u);}
go.addEventListener("click",function(){var f=file.files[0];if(!f)return;go.disabled=true;go.textContent="Checking...";
 shrink(f,function(blob){var fd=new FormData();fd.append("image",blob,"part.jpg");fd.append("hint",document.getElementById("hint").value);
  fetch("/api/identify",{method:"POST",body:fd}).then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.detail||r.status);return j})})
  .then(show).catch(function(e){out.textContent="";var c=el("div","card","Something went wrong: "+e.message);out.appendChild(c)})
  .finally(function(){go.disabled=false;go.textContent="Check my part"})})});
</script></body></html>"""
