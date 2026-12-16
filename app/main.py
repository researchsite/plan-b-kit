"""Plan B Kit web API + static site.

Run locally:  uvicorn app.main:app --reload
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import kb
from .config import ROOT, get_settings
from .knowledge import load_jobs
from .llm import MockLLM, OpenAICompatibleLLM
from .planner import build_plan
from .tracking import report_user

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("planb")

settings = get_settings()
app = FastAPI(title="Plan B Kit", version="0.1.0")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

_llm = None
_usage: dict[tuple[str, str], int] = defaultdict(int)


def get_llm():
    global _llm
    if _llm is None:
        if settings.mock_llm:
            _llm = MockLLM()
        elif settings.llm_ready:
            _llm = OpenAICompatibleLLM(settings.llm_base_url, settings.llm_api_key,
                                       settings.llm_model, settings.llm_timeout_seconds)
        else:
            raise HTTPException(503, "AI is not configured yet. Set NEBIUS_* in .env "
                                     "or MOCK_LLM=1 for local testing.")
    return _llm


def check_rate_limit(request: Request) -> None:
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
        request.client.host if request.client else "unknown")
    key = (ip, date.today().isoformat())
    _usage[key] += 1
    if _usage[key] > settings.daily_limit_per_ip:
        raise HTTPException(429, "Daily limit reached. Please come back tomorrow.")


def run_plan(user_text: str, image_b64: str | None, progress=None) -> dict:
    try:
        return build_plan(get_llm(), user_text, image_b64, progress)
    except HTTPException:
        raise
    except (ValueError, KeyError) as exc:
        log.warning("Could not parse model reply: %s", exc)
        raise HTTPException(502, "The AI reply was garbled. Please try again.") from exc
    except Exception as exc:  # network/provider errors
        log.exception("LLM call failed")
        if image_b64:
            # A photo the model can't read (odd format, too big) must not strand the person.
            if (user_text or "").strip():
                if progress:
                    progress("I couldn't read that photo, so I'm using your description only")
                return run_plan(user_text, None, progress)
            raise HTTPException(502, "I couldn't read that photo. Try another photo, or describe the job in words.") from exc
        raise HTTPException(502, "The AI service didn't answer. Please try again.") from exc


def _credits_url() -> str:
    """Public link to the Library's credits, only for a plain https URL without credentials."""
    parts = urlparse(settings.kb_url)
    if parts.scheme != "https" or "@" in parts.netloc:
        return ""
    return f"{settings.kb_url}/v1/attribution.json"


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "ai_ready": settings.llm_ready, "simulated": settings.mock_llm,
            "agent_state": os.environ.get("PLANB_AGENT_STATE", "not launched by start.py"),
            "library": {"enabled": bool(settings.kb_url),
                        "base_url_host": urlparse(settings.kb_url).hostname or "",
                        "credits_url": _credits_url()},
            "model": "mock-llm" if settings.mock_llm else settings.llm_model,
            "jobs": len(load_jobs())}


@app.get("/api/library/status")
def library_status() -> dict:
    """For judges and debugging: is the optional Plumbing Plan B Library reachable?"""
    return kb.status()


@app.get("/api/library/parts")
def library_parts() -> list[dict]:
    """Known plumbing parts for the 'pick your part' chips. Empty when the Library is off."""
    return kb.parts()


@app.get("/api/jobs")
def jobs() -> list[dict]:
    return [{"id": j["id"], "name": j["name"], "verified": j["verified"]}
            for j in load_jobs().values()]


async def _read_job(image: UploadFile | None, note: str) -> str | None:
    """Validate the upload and return it as base64 (or None for a text-only job)."""
    image_b64 = None
    if image is not None and image.filename:
        if not (image.content_type or "").startswith("image/"):
            raise HTTPException(400, "Please upload a photo.")
        raw = await image.read()
        if len(raw) > settings.max_upload_bytes:
            raise HTTPException(413, "Photo is too large. Try again; the app shrinks photos.")
        image_b64 = base64.b64encode(raw).decode()
    if not image_b64 and not note.strip():
        raise HTTPException(400, "Add a photo or describe the job.")
    return image_b64


@app.post("/api/analyze")
async def analyze(request: Request, image: UploadFile | None = File(None),
                  note: str = Form("")) -> dict:
    check_rate_limit(request)
    return run_plan(note, await _read_job(image, note))


@app.post("/api/analyze/stream")
async def analyze_stream(request: Request, image: UploadFile | None = File(None),
                         note: str = Form("")) -> StreamingResponse:
    """Same job as /api/analyze, but sends one JSON line per real step, then the result."""
    check_rate_limit(request)
    image_b64 = await _read_job(image, note)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def put(event: dict | None) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, event)

    def work() -> None:
        try:
            put({"event": "result", "data": run_plan(
                note, image_b64, lambda text: put({"event": "step", "text": text}))})
        except HTTPException as exc:
            put({"event": "error", "detail": exc.detail, "status": exc.status_code})
        finally:
            put(None)

    async def lines():
        task = asyncio.create_task(asyncio.to_thread(work))
        while (event := await queue.get()) is not None:
            yield json.dumps(event) + "\n"
        await task

    return StreamingResponse(lines(), media_type="application/x-ndjson")


class TextRequest(BaseModel):
    description: str = Field(min_length=3, max_length=500)


@app.post("/api/plan-text")
async def plan_text(body: TextRequest, request: Request,
                    x_agent_secret: str = Header(""), x_sender: str = Header("")) -> dict:
    """Used by the Fetch.ai agent. Protected by a shared secret when one is set."""
    if settings.agent_shared_secret and x_agent_secret != settings.agent_shared_secret:
        raise HTTPException(401, "Unauthorized")
    check_rate_limit(request)
    result = run_plan(body.description, None)
    await report_user(settings.ms_ingest_url, settings.ms_project_id,
                      settings.ms_ingest_key, x_sender, channel="fetch")
    return result


class Feedback(BaseModel):
    job_id: str = Field(max_length=60)
    helpful: bool
    comment: str = Field("", max_length=500)


@app.post("/api/feedback")
def feedback(body: Feedback) -> dict:
    """Stored locally; read it when you plan the next version (the 'Ship 1' step)."""
    with (DATA_DIR / "feedback.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": int(time.time()), **body.model_dump()}) + "\n")
    return {"ok": True}
