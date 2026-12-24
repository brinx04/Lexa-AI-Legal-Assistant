"""
How long does Lexa take to read a contract of about 10 pages, and what does it cost?

    python backend/scripts/measure/reading_time.py --runs 30

MAKES REAL MODEL CALLS, and with a free key (5 calls a minute) most of the time is waiting.
Use a paid key, or the result measures Google's limit rather than Lexa.

Uses the real pipeline in this process, one document at a time: finding the clauses, reading,
checking quotes and assessing. Leaves out uploading, the queue and search indexing.
Cost = billed tokens (thinking included) x the prices in PRICES. Check those first:
https://ai.google.dev/gemini-api/docs/pricing
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

from common import ROOT, save, summary

sys.path.insert(0, str(ROOT / "backend"))
os.environ.update(KAFKA_ENABLED="false", OTEL_ENABLED="false", KANOON_API_TOKEN="", REDIS_PORT="1")

CONTRACT = Path(__file__).with_name("contract_10_pages.json")
# US dollars per million tokens (input, output). Checked 2026-12-24; 3.6 Flash doubles on 2027-01-01.
PRICES = {"gemini-3.6-flash": (0.75, 3.75), "gemini-3.5-flash-lite": (0.30, 2.50)}


def cost(by_model: dict) -> float | None:
    """None, not a guess, when a price is unknown."""
    if not by_model or any(m not in PRICES for m in by_model):
        return None
    return sum(u["input_tokens"] * PRICES[m][0] + u["output_tokens"] * PRICES[m][1] for m, u in by_model.items()) / 1e6


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--pause", type=float, default=0, help="seconds between runs; not counted")
    args = parser.parse_args()
    from evals.run_evals import read

    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    runs = []
    for n in range(args.runs):
        started = time.monotonic()
        try:
            out, usage = read(contract["text"])
            incomplete = bool(out["stats"].get("window_failures") or out["stats"].get("unassessed"))
            runs.append({"seconds": round(time.monotonic() - started, 1), "complete": not incomplete,
                         "cost_usd": cost(usage["by_model"]), **usage})
        except Exception as exc:  # a failed run is a result too
            runs.append({"seconds": round(time.monotonic() - started, 1), "complete": False, "error": str(exc)[:200]})
        print(n + 1, runs[-1]["seconds"], "s", runs[-1].get("error", ""), flush=True)
        time.sleep(args.pause)
    good = [r for r in runs if r["complete"]]
    costs = [r["cost_usd"] for r in good if r["cost_usd"] is not None]
    save("reading-time", {
        "what": f"Seconds to read one contract of {len(contract['text'].split())} words, start to finish. Only complete readings are counted.",
        "contract": contract["source"], "attempted": len(runs), "complete": len(good),
        "seconds": summary([r["seconds"] for r in good]) if good else None,
        "cost_usd": summary(costs) if costs else None, "prices_usd_per_million": PRICES, "every_run": runs,
    })


if __name__ == "__main__":
    main()
