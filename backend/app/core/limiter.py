# backend/app/core/limiter.py
#
# SlowAPI rate limiter singleton (kept in its own module to avoid a circular
# import between app.main and the routers).
#
# Every request reaches FastAPI from the Next.js server, so the remote IP is
# the same for all users — keying on it would make every limit global ("5
# uploads per minute for the whole site"). Key on the verified user identity
# instead and fall back to the IP only for unauthenticated calls.

#
# Counts are kept in Redis, so they are shared by every API process and survive
# a restart. If Redis is down each process counts for itself; the daily limits
# (limits.py) don't depend on Redis.

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from app.core.config import settings
from app.core.security import owner_tag


def _rate_key(request: Request) -> str:
    email = (request.headers.get("x-user-email") or "").strip().lower()
    return f"user:{owner_tag(email)}" if email else f"ip:{get_remote_address(request)}"


limiter = Limiter(
    key_func=_rate_key,
    storage_uri=settings.REDIS_URL,
    storage_options={"socket_connect_timeout": 1, "socket_timeout": 1},
    in_memory_fallback_enabled=True,
)
