# backend/app/core/limiter.py
#
# SlowAPI rate limiter singleton (kept in its own module to avoid a circular
# import between app.main and the routers).
#
# Every request reaches FastAPI from the Next.js server, so the remote IP is
# the same for all users — keying on it would make every limit global ("5
# uploads per minute for the whole site"). Key on the verified user identity
# instead and fall back to the IP only for unauthenticated calls.

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request


def _rate_key(request: Request) -> str:
    email = (request.headers.get("x-user-email") or "").strip().lower()
    return f"user:{email}" if email else f"ip:{get_remote_address(request)}"


limiter = Limiter(key_func=_rate_key)
