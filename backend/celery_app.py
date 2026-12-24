# backend/celery_app.py
from celery import Celery
from app.core.config import settings

# Initialize Celery using the Redis URL from our configuration
celery_instance = Celery(
    "lexa_workers",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL
)

# FIXED: Call autodiscover_tasks directly on the instance, not on .conf
celery_instance.autodiscover_tasks(["app.workers"])

# General Celery optimizations
celery_instance.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    # The database, not the queue, remembers unfinished work: a lease on each
    # document and a recovery sweep (app/workers/jobs.py). Late acks would add a
    # second, slower mechanism that redelivers after an hour.
    task_acks_late=False,
    worker_prefetch_multiplier=1,
    task_ignore_result=True,          # nobody reads results; don't keep them in Redis
    # A document that hangs is stopped politely, then killed. Neither works on
    # Windows with --pool=solo, which is for development only.
    task_soft_time_limit=15 * 60,
    task_time_limit=16 * 60,
)


# ──────────────────────────────────────────────────────────────────────────────
# OBSERVABILITY — attach OpenTelemetry inside each worker process.
# worker_process_init fires after forking, which is required because the
# span exporter's background thread cannot be inherited across a fork.
# ──────────────────────────────────────────────────────────────────────────────
from celery.signals import worker_process_init, worker_ready


@worker_process_init.connect(weak=False)
def _init_worker_process(**_kwargs):
    from app.core.db import engine
    from app.core.telemetry import setup_worker_tracing

    # A forked process must not reuse its parent's database connections.
    engine.dispose(close=False)
    setup_worker_tracing()


@worker_ready.connect(weak=False)
def _start_recovery(**_kwargs):
    from app.workers.jobs import start_sweeping

    start_sweeping()
