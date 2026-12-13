"""LLM access through any OpenAI-compatible endpoint (Nebius Token Factory by default).

Every call returns the parsed JSON plus the model id and latency in milliseconds,
so the UI can show the model badge the Nebius power-up asks for.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Protocol


@dataclass
class LLMResult:
    data: dict
    model: str
    latency_ms: int


class LLM(Protocol):
    def json_call(self, system: str, user_text: str, image_b64: str | None = None,
                  max_tokens: int = 700) -> LLMResult: ...


def extract_json(text: str) -> dict:
    """Models sometimes wrap JSON in prose or ``` fences. Pull out the first object."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("Model reply contained no JSON object")
    return json.loads(text[start:end + 1])


class OpenAICompatibleLLM:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 14):
        from openai import OpenAI  # imported lazily so tests don't need a key

        self.model = model
        # Keep under 15 s so a slow model gives a clean error, not a silent hang.
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0)

    def json_call(self, system: str, user_text: str, image_b64: str | None = None,
                  max_tokens: int = 700) -> LLMResult:
        content: list[dict] = [{"type": "text", "text": user_text}]
        if image_b64:
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
            })
        started = time.perf_counter()
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0.2,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        text = response.choices[0].message.content or ""
        return LLMResult(data=extract_json(text), model=response.model or self.model,
                         latency_ms=latency_ms)


class MockLLM:
    """Offline stand-in (MOCK_LLM=1). Picks a job by keyword so you can build the UI
    without an API key. Never use it in production."""

    model = "mock-llm"

    def json_call(self, system: str, user_text: str, image_b64: str | None = None,
                  max_tokens: int = 700) -> LLMResult:
        from .knowledge import load_jobs

        if "CLASSIFY" in system:
            lowered = user_text.lower()
            if any(word in lowered for word in ("gas", "breaker panel", "rewire")):
                return LLMResult({"job_id": "other", "what_i_see": "Something risky",
                                  "fixture_details": "", "confidence": 0.9,
                                  "safety": "stop",
                                  "safety_reason": "Gas and panel work need a licensed pro."},
                                 self.model, 5)
            job_id = "faucet_cartridge"
            for jid, job in load_jobs().items():
                if any(k in lowered for k in job["keywords"]):
                    job_id = jid
                    break
            if "bike" in lowered:
                job_id = "other"
            return LLMResult({"job_id": job_id, "what_i_see": f"Looks like: {job_id}",
                              "fixture_details": "mock details", "confidence": 0.8,
                              "safety": "ok", "safety_reason": ""}, self.model, 5)
        return LLMResult({
            "name": "Mock generated repair",
            "difficulty": "easy", "time": "30 min",
            "tools": ["Screwdriver"], "materials": ["Replacement part"],
            "goes_wrong": [{"problem": "Part is stuck", "why": "Corrosion",
                            "plan_b_tool": "Penetrating oil", "tip": "Wait 10 minutes."}],
            "stop_and_call_pro": "If anything cracks, stop.",
        }, self.model, 5)
