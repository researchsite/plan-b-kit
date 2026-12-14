"""The chat agent shows the API's optional `library` block, with credits. Offline."""
import os
import sys
from pathlib import Path

os.environ.setdefault("AGENT_SEED", "test-seed-not-real")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "fetch-agent"))
import agent  # noqa: E402

PLAN = {"name": "Replace shower cartridge", "difficulty": "medium", "time": "1 hour",
        "tools": ["Pliers"], "materials": ["Cartridge"], "stop_and_call_pro": "If the valve body cracks.",
        "goes_wrong": [{"problem": "Stuck", "why": "", "plan_b_tool": "Puller", "tip": "Go slow."}]}
FIXTURE = {"fixture_id": "moen_positemp_1222", "part": "Moen Posi-Temp", "oem_part_number": "1222",
           "part_number_verified": True, "url": "https://kb.example/#moen_positemp_1222"}
LIBRARY = {"label": "Extra from the Plumbing Plan B Library", "ambiguous": False, "fixtures": [FIXTURE],
           "highlights": [{"title": "Cartridge will not pull out", "point_of_no_return": "Do not pry the valve body.",
                           "sources": [{"source_author": "Jimmy", "source_license": "CC BY-SA 3.0",
                                        "source_url": "https://diy.stackexchange.com/q/1"}]}],
           "license": {"required_notice": "Paraphrased from DIY Stack Exchange.", "disclaimer": "General guidance."}}


def test_reply_includes_library_with_credits():
    text = agent.format_plan({"status": "ok", "source": "curated", "plan": PLAN, "library": LIBRARY})
    assert "Extra from the Plumbing Plan B Library" in text
    assert "Jimmy (CC BY-SA 3.0) https://diy.stackexchange.com/q/1" in text
    assert "Paraphrased from DIY Stack Exchange." in text and "General guidance." in text
    assert "https://kb.example/#moen_positemp_1222" in text
    assert text.index("What usually goes wrong") < text.index("Extra from") < text.index("Tools:")


def test_reply_is_unchanged_without_library():
    assert "Library" not in agent.format_plan({"status": "ok", "source": "curated", "plan": PLAN})


def test_ambiguous_match_shows_links_only():
    lib = {**LIBRARY, "ambiguous": True, "highlights": [], "fixtures": [FIXTURE, {**FIXTURE, "part": "Other"}]}
    text = agent.format_library(lib)
    assert "might be yours" in text and "Point of no return" not in text and "Credit" not in text


def test_stop_reply_includes_the_hint():
    text = agent.format_plan({"status": "stop", "stop_reason": "Gas appliance.", "stop_hint": "Say which part."})
    assert "Please call a licensed professional." in text and "Say which part." in text


def test_stop_result_never_shows_library():
    stop = {"status": "stop", "stop_reason": "Gas.", "library": LIBRARY}
    assert "Library" not in agent.format_plan(stop)


# ---- chat handling: session frames and the city reply ----
from uagents_core.contrib.protocols.chat import EndSessionContent, StartSessionContent, TextContent  # noqa: E402


def test_session_frames_have_no_text():
    assert agent.chat_text([StartSessionContent(type="start-session")]) == ""
    assert agent.chat_text([EndSessionContent(type="end-session")]) == ""
    assert agent.chat_text([TextContent(type="text", text="   ")]) == ""


def test_chat_text_keeps_the_users_words():
    content = [StartSessionContent(type="start-session"), TextContent(type="text", text=" fix my toilet ")]
    assert agent.chat_text(content) == "fix my toilet"


def test_geocoding_tries_us_zip_first_and_drops_extra_parts():
    assert agent.geocode_attempts("98101")[0] == {"q": "98101", "countrycodes": "us"}
    assert agent.geocode_attempts("Seattle, WA, USA")[-1] == {"q": "Seattle"}
    assert agent.geocode_attempts("Austin") == [{"q": "Austin"}]


def test_city_replies_are_places_and_new_jobs_are_not():
    for place in ["Seattle", "98101", "Austin, TX", "New York"]:
        assert agent.looks_like_place(place), place
    for job in ["fix a running toilet", "my moen 1222 shower cartridge is stuck", "replace the wax ring"]:
        assert not agent.looks_like_place(job), job
