# backend/app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from app.core.config import settings
from app.core.db import engine
from app.core.limiter import limiter
from app.core.limits import router as limits_router
from app.core.telemetry import setup_api_tracing
import app.models  # noqa: F401 — register all tables

from app.api.chat import router as chat_router
from app.api.compare import router as compare_router
from app.api.documents import insights as insights_router
from app.api.documents import router as document_router

# Schema is managed by Alembic (`alembic upgrade head`, run by the container
# entrypoint) — no more create_all() at import time, which could never add
# columns to an existing table.

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Lexa — reads any material for the rights, obligations and risks it expresses or implies.",
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["content-type", "x-api-key", "x-user-email"],
)

try:
    from prometheus_fastapi_instrumentator import Instrumentator

    Instrumentator(should_group_status_codes=False, excluded_handlers=["/metrics", "/healthz", "/readyz"]).instrument(
        app
    ).expose(app, endpoint="/metrics", include_in_schema=False)
except ImportError:
    pass

setup_api_tracing(app)

app.include_router(document_router)
app.include_router(insights_router)
app.include_router(chat_router)
app.include_router(compare_router)
app.include_router(limits_router)


@app.get("/healthz", include_in_schema=False)
async def liveness_probe():
    """Liveness — the process is up. No dependencies checked."""
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
def readiness_probe():
    """Readiness — can we serve requests? Checks the database."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception:
        from fastapi.responses import JSONResponse

        return JSONResponse({"status": "database unavailable"}, status_code=503)
