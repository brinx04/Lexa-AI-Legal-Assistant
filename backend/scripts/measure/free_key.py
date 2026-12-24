"""
Measuring with a free Gemini key, without the free key deciding the result.

- One model, and no fallback: a result never mixes two.
- A document counts only if it was read completely. If a limit got in the way it is tried
  again later, never scored as a wrong answer.
- Progress is saved after every document. When the daily limit is reached the script stops;
  the same command goes on from there the next day.
- Progress belongs to one version of the pipeline. After a change it starts from nothing,
  because results from two versions can't be added up.

Import this before anything from `app`: it sets the model.
"""
import json
import os
import subprocess
import time
from pathlib import Path

from common import ROOT

MODEL = "gemini-3.5-flash-lite"
os.environ.update(LLM_MODEL_PRIMARY=MODEL, LLM_MODEL_FALLBACK="", KAFKA_ENABLED="false", OTEL_ENABLED="false", KANOON_API_TOKEN="", REDIS_PORT="1")

# US dollars per million tokens (input, output with thinking), paid tier, https://ai.google.dev/gemini-api/docs/pricing
LIST_PRICE = {"model": MODEL, "input": 0.30, "output": 2.50, "checked": "2026-12-24"}
MAX_TRIES = 4  # per document and day; then something else is wrong


class DailyLimit(Exception):
    pass


def list_price_usd(usage: dict) -> float:
    return (usage["input_tokens"] * LIST_PRICE["input"] + usage["output_tokens"] * LIST_PRICE["output"]) / 1e6


def pipeline_version() -> str:
    """Git's fingerprint of backend/app. Refuses to measure code that isn't committed."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()

    if git("status", "--porcelain", "--", "backend/app", "backend/evals"):
        raise SystemExit("Commit the changes in backend/app and backend/evals first: a result must belong to one version.")
    return f"{git('rev-parse', 'HEAD:backend/app')[:12]}-{git('rev-parse', 'HEAD:backend/evals')[:12]}"


class Progress:
    def __init__(self, name: str, folder: Path = ROOT / "backend/evals/progress", version: str | None = None):
        self.path = folder / f"{name}.json"
        self.version = version or pipeline_version()
        self.data = {"version": self.version, "model": MODEL, "done": {}, "interrupted": []}
        if self.path.exists():
            old = json.loads(self.path.read_text(encoding="utf-8"))
            if (old["version"], old["model"]) == (self.version, MODEL):
                self.data = old
                print(f"continuing: {len(self.done)} done earlier")
            else:
                self.path.rename(self.path.with_name(f"{name}-{old['version']}.json"))
                print("the pipeline changed, so starting again; the old progress was kept next to it")

    @property
    def done(self) -> dict:
        return self.data["done"]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = self.path.with_suffix(".tmp")
        new.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8")
        new.replace(self.path)  # never half a file, even if stopped here


def read_once(text: str, reader: str = "", read=None) -> dict:
    """One attempt: {"ok", "out", "usage", "seconds", "why"}. Raises DailyLimit when today is over."""
    if read is None:
        from evals.run_evals import read
    from app.services.llm import LLMConfigError, Usage

    usage, started, out, why = Usage(), time.monotonic(), None, None
    try:
        out, _ = read(text, reader, usage)
    except LLMConfigError:
        raise
    except Exception as exc:
        why = type(exc).__name__  # not its text: Google's messages name the project
    seconds, used = round(time.monotonic() - started, 1), usage.as_dict()
    if usage.daily_limit:
        raise DailyLimit
    if out is not None:
        stats = out.get("stats", {})
        if any(stats.get(k) for k in ("window_failures", "unassessed", "gaps_failed", "overview_failed")):
            why = "incomplete"
    others = [m for m in used["models"] if not m.startswith(MODEL)]
    if others:
        raise SystemExit(f"Google answered with {others}, not {MODEL}. Stopping, so models aren't mixed.")
    return {"ok": why is None, "out": out, "usage": used, "seconds": seconds, "why": why}


def stop_for_today(done: int, total: int) -> None:
    print(f"\nDaily limit reached: {done} of {total} done and saved.")
    print("Run the same command again after the limit resets, at midnight Pacific time (13:30 in India in winter).")
