"""Save a measurement together with what is needed to repeat or doubt it."""
import json
import math
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/measurements"


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank: always a value that was really measured, never one in between."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


def summary(values: list[float]) -> dict:
    return {"runs": len(values), "median": percentile(values, 50), "p95": percentile(values, 95), "min": min(values), "max": max(values)}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


# Read when the script starts: files edited while it runs aren't what was measured.
COMMIT = _git("rev-parse", "HEAD")
UNCOMMITTED = bool(_git("status", "--porcelain", "--untracked-files=no", "--", "backend"))


def save(name: str, result: dict) -> Path:
    now = datetime.now(timezone.utc)
    record = {
        "measured_at": now.isoformat(timespec="seconds"),
        "commit": COMMIT,
        "uncommitted_changes": UNCOMMITTED,
        "machine": f"{platform.system()} {platform.release()}, {platform.processor() or platform.machine()}, {os.cpu_count()} CPUs",
        **result,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}-{now:%Y-%m-%d}.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"saved {path.relative_to(ROOT)}")
    return path
