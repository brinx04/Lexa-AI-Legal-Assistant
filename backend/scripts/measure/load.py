"""
How many requests a second can the API answer, and how quickly?

    docker build -t lexa/backend:measure backend
    python backend/scripts/measure/load.py --rates 25,50,100,200

One API container with the production limits (512 MB) on 2 CPUs like the server, a real
Postgres and Redis, and 10,000 finished documents. k6 sends requests at a fixed rate whether
or not earlier ones were answered, so a slow API can't hide by slowing the test down.
No model calls. The rate limiter is on, but there are enough people that it rarely triggers.
A laptop isn't the server: its cores are faster than a t4g.medium's.
Uses only containers named lexa-measure-*, and removes them.
"""
import argparse
import json
import subprocess
import tempfile
import time
from pathlib import Path

from common import save

HERE = Path(__file__).resolve().parent
NET, PG, REDIS, API = "lexa-measure-net", "lexa-measure-pg", "lexa-measure-redis", "lexa-measure-api"
KEY = "measure-only-measure-only-measure-only"


def docker(*args: str, check: bool = True) -> str:
    r = subprocess.run(["docker", *args], capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(r.stderr[-800:])
    return r.stdout.strip()


def wait(*command: str) -> None:
    for _ in range(120):
        if subprocess.run(["docker", "exec", *command], capture_output=True).returncode == 0:
            return
        time.sleep(0.5)
    raise TimeoutError(" ".join(command))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rates", default="25,50,100,200")
    parser.add_argument("--step", type=int, default=15, help="seconds at each rate")
    parser.add_argument("--image", default="lexa/backend:measure")
    args = parser.parse_args()
    env = [x for kv in (
        f"POSTGRES_HOST={PG}", "POSTGRES_PORT=5432", "POSTGRES_USER=postgres", "POSTGRES_PASSWORD=measure", "POSTGRES_DB=postgres",
        f"REDIS_HOST={REDIS}", "REDIS_PORT=6379", "REDIS_PASSWORD=measure", "KAFKA_ENABLED=false", "OTEL_ENABLED=false",
        "GEMINI_API_KEY=unused", "ENVIRONMENT=production", f"LEXA_SECRET_API_KEY={KEY}", "PYTHONPATH=/app",
    ) for x in ("-e", kv)]
    docker("network", "create", NET)
    try:
        docker("run", "-d", "--name", PG, "--network", NET, "--memory", "512m", "-e", "POSTGRES_PASSWORD=measure", "postgres:15-alpine")
        docker("run", "-d", "--name", REDIS, "--network", NET, "redis:7-alpine", "redis-server", "--requirepass", "measure")
        wait(PG, "psql", "-h", "127.0.0.1", "-U", "postgres", "-c", "select 1")
        docker("run", "-d", "--name", API, "--network", NET, "--cpus", "2", "--memory", "512m", *env, args.image)
        wait(API, "curl", "-sf", "http://127.0.0.1:8000/healthz")
        docker("cp", str(HERE / "seed_load.sql"), f"{PG}:/tmp/seed.sql")
        docs = docker("exec", PG, "psql", "-U", "postgres", "-qtA", "-v", "ON_ERROR_STOP=1", "-f", "/tmp/seed.sql")
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "docs.json").write_text(docs.splitlines()[-1], encoding="utf-8")
            out = docker("run", "--rm", "--network", NET, "-v", f"{HERE.as_posix()}:/measure:ro", "-v", f"{Path(tmp).as_posix()}:/data:ro",
                         "-e", f"RATES={args.rates}", "-e", f"STEP_S={args.step}", "-e", f"API=http://{API}:8000", "-e", f"API_KEY={KEY}",
                         "grafana/k6", "run", "--quiet", "/measure/load.js")
        steps = json.loads(out[out.index("["):])
    finally:
        docker("rm", "-f", "-v", API, REDIS, PG, check=False)
        docker("network", "rm", NET, check=False)
    for s in steps:
        print(s)
    save("load", {
        "what": "Half document lists, half finished readings. One API container on 2 CPUs and 512 MB, 10,000 documents. On a laptop, not the server.",
        "seconds_per_step": args.step, "steps": steps,
    })


if __name__ == "__main__":
    main()
