"""Measuring with a free key: a limit must never look like a wrong answer. No model calls."""
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from app.services import llm

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def fk(monkeypatch):
    monkeypatch.syspath_prepend(str(BACKEND / "scripts/measure"))
    with patch.dict(os.environ):  # importing it chooses the model; undo that for the other tests
        import free_key
        yield free_key
    for name in ("free_key", "common", "reading_time"):
        sys.modules.pop(name, None)


class Limit(Exception):
    code = 429


def usage(**over) -> dict:
    return {**llm.Usage().as_dict(), "input_tokens": 1_000_000, "output_tokens": 100_000, "calls": 4, "models": ["gemini-3.5-flash-lite"], **over}


def attempt(ok=True, **over) -> dict:
    return {"ok": ok, "out": {"findings": [], "stats": {}}, "usage": usage(**over), "seconds": 9.0, "why": None if ok else "incomplete"}


def test_one_model_and_no_fallback(fk):
    assert os.environ["LLM_MODEL_PRIMARY"] == "gemini-3.5-flash-lite"
    assert os.environ["LLM_MODEL_FALLBACK"] == ""


def test_usage_tells_a_minute_limit_from_a_daily_one():
    u = llm.Usage()
    u.note_failure(TimeoutError())
    assert (u.retries, u.rate_limited, u.daily_limit) == (1, 0, False)
    u.note_failure(Limit("quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier"))
    assert (u.retries, u.rate_limited, u.daily_limit) == (2, 1, False)
    u.note_failure(Limit("quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier"))
    assert u.daily_limit


@pytest.mark.parametrize("flag", ["window_failures", "unassessed", "gaps_failed", "overview_failed"])
def test_a_reading_with_a_missing_part_is_not_ok(fk, flag):
    assert fk.read_once("x", read=lambda t, r, u: ({"stats": {flag: 1}}, {}))["ok"] is False
    assert fk.read_once("x", read=lambda t, r, u: ({"stats": {flag: 0}}, {}))["ok"] is True


def test_the_daily_limit_stops_the_run(fk):
    def read(text, reader, u):
        u.note_failure(Limit("GenerateRequestsPerDay"))
        raise RuntimeError("no windows read")
    with pytest.raises(fk.DailyLimit):
        fk.read_once("x", read=read)


def test_an_answer_from_another_model_stops_the_run(fk):
    with pytest.raises(SystemExit):
        fk.read_once("x", read=lambda t, r, u: (u.add("gemini-3.6-flash", 1, 1, 0, 1.0), ({"stats": {}}, {}))[1])


def test_a_limited_document_is_tried_again_and_the_next_day_goes_on(fk, tmp_path):
    from evals.run_evals import run

    cases = {n: {"text": n, "expected": []} for n in ("a", "b", "c")}
    answers = {"a": [attempt()], "b": [attempt(ok=False, rate_limited=1), fk.DailyLimit()], "c": [attempt()]}
    asked = []

    def read(text, reader):
        asked.append(text)
        r = answers[text].pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    progress = fk.Progress("t", tmp_path, "v1")
    assert run(cases, progress, 0, read) is False
    assert asked == ["a", "b", "c", "b"]
    assert set(progress.done) == {"a", "c"}, "b was limited: not scored"

    answers["b"] = [attempt()]
    asked.clear()
    tomorrow = fk.Progress("t", tmp_path, "v1")
    assert run(cases, tomorrow, 0, read) is True
    assert asked == ["b"]
    assert set(tomorrow.done) == {"a", "b", "c"}
    assert tomorrow.data["interrupted"][0]["rate_limited"] == 1


def test_results_of_two_versions_are_not_mixed(fk, tmp_path):
    old = fk.Progress("t", tmp_path, "v1")
    old.done["a"] = {}
    old.save()
    assert fk.Progress("t", tmp_path, "v2").done == {}
    assert json.loads((tmp_path / "t-v1.json").read_text())["done"] == {"a": {}}, "kept, not deleted"


def test_times_leave_out_limited_and_repeated_runs_and_count_them(fk):
    import reading_time

    def r(seconds, **over):
        return {"seconds": seconds, "ok": True, "cost_usd_at_list_price": 0.01, **usage(), **over}

    got = reading_time.result([r(10.0), r(12.0), r(70.0, retries=2, rate_limited=2), r(30.0, retries=1), r(5.0, ok=False)])
    assert got["attempted"] == 5
    assert got["excluded_from_times"] == {"rate_limited": 1, "other_retry_or_failure": 2}
    assert got["seconds"]["runs"] == 2 and got["seconds"]["max"] == 12.0


def test_cost_uses_the_paid_list_price(fk):
    assert fk.list_price_usd(usage()) == pytest.approx(0.30 + 0.25)
