"""
How long until a document is picked up again after its worker is killed?

    docker build -t lexa/backend:measure backend
    python backend/scripts/measure/recovery.py            # 10 runs, about 5 minutes

Each run has its own Postgres database, its own Redis and two workers. One worker takes
the document and is killed with SIGKILL after a random 1 to 25 seconds. The clock runs from
the kill until the other worker has claimed the document, and again until it is finished.
Model calls are replaced by a 40 s wait, so "finished" says nothing about real reading time.
Uses only containers named lexa-measure-*, and removes them.
"""
import argparse
import random
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import save, summary

HERE = Path(__file__).resolve().parent
NET = PG = "lexa-measure-pg"


def docker(*args: str, check: bool = True) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check).stdout.strip()


def logs(container: str) -> str:
    r = subprocess.run(["docker", "logs", container], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout + r.stderr


def sql(db: str, query: str) -> str:
    return docker("exec", PG, "psql", "-U", "postgres", "-d", db, "-tAc", query)


def until(condition, seconds: float) -> float:
    started = time.monotonic()
    while time.monotonic() - started < seconds:
        if condition():
            return time.monotonic()
        time.sleep(0.25)
    raise TimeoutError(f"nothing happened in {seconds} s")


def one_run(n: int, image: str, delay: float) -> dict:
    name, redis = f"run{n}", f"lexa-measure-redis{n}"
    workers = [f"lexa-measure-w{n}{x}" for x in "ab"]
    env = [x for kv in (
        f"POSTGRES_HOST={PG}", "POSTGRES_PORT=5432", "POSTGRES_USER=postgres", "POSTGRES_PASSWORD=measure", f"POSTGRES_DB={name}",
        f"REDIS_HOST={redis}", "REDIS_PORT=6379", "REDIS_PASSWORD=measure", "KAFKA_ENABLED=false", "OTEL_ENABLED=false",
        "GEMINI_API_KEY=unused", "PYTHONPATH=/measure:/app",
    ) for x in ("-e", kv)]
    run = ["--network", NET, "-v", f"{HERE.as_posix()}:/measure:ro", *env]
    docker("run", "-d", "--rm", "--name", redis, "--network", NET, "redis:7-alpine", "redis-server", "--requirepass", "measure")
    sql("postgres", f"CREATE DATABASE {name}")
    docker("run", "--rm", *run, image, "alembic", "upgrade", "head")
    try:
        for w in workers:
            docker("run", "-d", "--name", w, *run, image, "celery", "-A", "slow_app:app", "worker", "--loglevel=info", "--concurrency=1")
        until(lambda: all("ready." in logs(w) for w in workers), 60)
        doc = docker("run", "--rm", *run, image, "python", "/measure/seed_job.py").splitlines()[-1]
        state = lambda: sql(name, f"SELECT status, attempts FROM documents WHERE id = '{doc}'")  # noqa: E731
        until(lambda: state() == "PROCESSING|1", 60)
        until(lambda: any(f"reading {doc}" in logs(w) for w in workers), 20)
        holder = next(w for w in workers if f"reading {doc}" in logs(w))
        time.sleep(delay)
        docker("kill", "--signal", "KILL", holder)
        killed = time.monotonic()
        claimed = until(lambda: state() == "PROCESSING|2", 240)
        done = until(lambda: state() == "COMPLETED|2", 120)
        result = {"killed_after_s": round(delay, 1), "claimed_again_s": round(claimed - killed, 1), "finished_s": round(done - killed, 1)}
        print(n, result, flush=True)
        return result
    finally:
        docker("rm", "-f", *workers, redis, check=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--at-once", type=int, default=5)
    parser.add_argument("--image", default="lexa/backend:measure")
    args = parser.parse_args()

    docker("network", "create", NET)
    try:
        docker("run", "-d", "--rm", "--name", PG, "--network", NET, "-e", "POSTGRES_PASSWORD=measure", "postgres:15-alpine")
        until(lambda: subprocess.run(["docker", "exec", PG, "psql", "-h", "127.0.0.1", "-U", "postgres", "-c", "select 1"], capture_output=True).returncode == 0, 60)
        delays = [random.uniform(1, 25) for _ in range(args.runs)]
        with ThreadPoolExecutor(args.at_once) as pool:
            runs = list(pool.map(lambda n: one_run(n, args.image, delays[n]), range(args.runs)))
    finally:
        docker("rm", "-f", PG, check=False)
        docker("network", "rm", NET, check=False)
    save("recovery", {
        "what": "Seconds from killing a worker (SIGKILL) until another worker has claimed its document. Model calls replaced by a 40 s wait.",
        "claimed_again_s": summary([r["claimed_again_s"] for r in runs]), "runs_at_once": args.at_once, "every_run": runs,
    })


if __name__ == "__main__":
    main()
