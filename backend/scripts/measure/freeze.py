"""
Does one slow answer in Ask Lexa stop the API from answering everyone else?

    python backend/scripts/measure/freeze.py              # about 2 minutes, plus building two images

Builds the last version before the fix and the current commit from Git, and treats both the
same: one person asks a question, the model takes 4 s, and half a second in, a health check is
sent. Ten times each. The model is a stand-in; the API, Postgres and Redis are real.
Uses only containers named lexa-measure-*, and removes them.
"""
import argparse
import io
import json
import subprocess
import tarfile
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import COMMIT, ROOT, save, summary

HERE = Path(__file__).resolve().parent
NET, PG, REDIS = "lexa-measure-net", "lexa-measure-pg", "lexa-measure-redis"
BEFORE = "4b741d8"  # parent of 1bf133c, "keep the API responsive"


def docker(*args: str, check: bool = True) -> str:
    r = subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode:
        raise RuntimeError(r.stderr[-1500:])
    return r.stdout.strip()


def build(commit: str) -> str:
    image = f"lexa/backend:measure-{commit[:7]}"
    source = subprocess.run(["git", "archive", commit, "backend"], cwd=ROOT, capture_output=True, check=True).stdout
    with tempfile.TemporaryDirectory() as tmp:
        tarfile.open(fileobj=io.BytesIO(source)).extractall(tmp, filter="data")
        docker("build", "-q", "-t", image, str(Path(tmp, "backend")))
    return image


def measure(name: str, image: str, runs: int) -> dict:
    api = f"lexa-measure-api-{name}"
    env = [x for kv in (
        f"POSTGRES_HOST={PG}", "POSTGRES_PORT=5432", "POSTGRES_USER=postgres", "POSTGRES_PASSWORD=measure", f"POSTGRES_DB={name}",
        f"REDIS_HOST={REDIS}", "REDIS_PORT=6379", "REDIS_PASSWORD=measure", "KAFKA_ENABLED=false", "OTEL_ENABLED=false",
        "GEMINI_API_KEY=unused", "LEXA_SECRET_API_KEY=measure-only", "PYTHONPATH=/measure:/app",
    ) for x in ("-e", kv)]
    docker("exec", PG, "createdb", "-U", "postgres", name)
    docker("run", "-d", "--name", api, "--network", NET, "-v", f"{HERE.as_posix()}:/measure:ro", *env, image,
           "sh", "-c", "alembic upgrade head && exec uvicorn freeze_app:app --host 0.0.0.0 --port 8000")
    for _ in range(120):
        if subprocess.run(["docker", "exec", api, "curl", "-sf", "http://127.0.0.1:8000/healthz"], capture_output=True).returncode == 0:
            break
        time.sleep(0.5)
    else:
        raise TimeoutError(docker("logs", "--tail", "20", api))
    return json.loads(docker("exec", api, "python", "/measure/freeze_client.py", str(runs)).splitlines()[-1])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=10)
    args = parser.parse_args()
    commits = {"before": BEFORE, "after": COMMIT}
    images = {name: build(commit) for name, commit in commits.items()}
    docker("network", "create", NET)
    try:
        docker("run", "-d", "--name", PG, "--network", NET, "-e", "POSTGRES_PASSWORD=measure", "postgres:15-alpine")
        docker("run", "-d", "--name", REDIS, "--network", NET, "redis:7-alpine", "redis-server", "--requirepass", "measure")
        while subprocess.run(["docker", "exec", PG, "psql", "-h", "127.0.0.1", "-U", "postgres", "-c", "select 1"], capture_output=True).returncode:
            time.sleep(0.5)
        # Side by side: both APIs spend nearly all their time waiting.
        with ThreadPoolExecutor(2) as pool:
            jobs = {name: pool.submit(measure, name, image, args.runs) for name, image in images.items()}
            times = {name: job.result() for name, job in jobs.items()}
    finally:
        docker("rm", "-f", "-v", "lexa-measure-api-before", "lexa-measure-api-after", PG, REDIS, check=False)
        docker("network", "rm", NET, check=False)
    result = {name: {"commit": commits[name], **{k: summary(v) for k, v in t.items()}} for name, t in times.items()}
    print(json.dumps(result, indent=1))
    save("api-freeze", {
        "what": "Seconds a health check takes, alone and 0.5 s into an answer that needs 4 s. The model is a stand-in.",
        "seconds": result, "every_run": times,
    })


if __name__ == "__main__":
    main()
