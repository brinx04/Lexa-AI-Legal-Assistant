"""The real Celery app, queue and leases. Only the model calls are replaced by a wait."""
import time

from app.models.analysis import AnalysisRun
from app.workers import tasks
from celery_app import celery_instance as app  # noqa: F401


def analyse(db, doc, segments, lease):
    print(f"reading {doc.id}", flush=True)  # tells recovery.py which worker to kill
    run = AnalysisRun(document_id=doc.id, status="RUNNING", pipeline_version="measure", prompt_version="measure")
    db.add(run)
    db.commit()
    time.sleep(40)  # longer than any kill delay in recovery.py
    lease.check(db)
    run.status, run.metrics = "COMPLETED", {}
    db.commit()
    return run


tasks.analyse = analyse
tasks._index = lambda *a: None
