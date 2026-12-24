# backend/app/core/security.py
"""
Trust boundary
──────────────
The browser never talks to FastAPI directly. The Next.js server:
  1. verifies the NextAuth session,
  2. attaches X-API-Key (shared secret, server-side only), and
  3. attaches X-User-Email from the verified session.

FastAPI therefore trusts X-User-Email *only* on requests that also carry the
correct API key. Every document-scoped route depends on `current_user` and
filters by owner; a missing identity is a 401, never a "show everything"
fallback.
"""
import hashlib
import secrets
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security.api_key import APIKeyHeader
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db

API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)


async def verify_api_key(api_key: Optional[str] = Security(api_key_header)) -> str:
    # Constant-time comparison: no timing side channel on the shared secret.
    if not api_key or not secrets.compare_digest(api_key, settings.LEXA_SECRET_API_KEY):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized.")
    return api_key


def normalize_email(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    email = raw.strip().lower()
    if "@" not in email or len(email) > 320:
        return None
    return email


def owner_tag(email: str) -> str:
    """Stands in for the email in vectors and events, so neither stores the address.
    Someone who already knows an email can compute its tag: this is a pseudonym, not anonymity."""
    return hashlib.sha256(email.encode("utf-8")).hexdigest()[:32]


async def current_user(request: Request, _key: str = Depends(verify_api_key)) -> str:
    email = normalize_email(request.headers.get("x-user-email"))
    if not email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required.")
    return email


def get_owned_document(db: Session, doc_id: UUID, user: str):
    """Fetch a document only if `user` owns it. Not-owned and not-found are
    indistinguishable (404) so document IDs cannot be probed."""
    from app.models.document import Document

    doc = db.query(Document).filter(Document.id == doc_id, Document.user_email == user).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


__all__ = ["verify_api_key", "current_user", "get_owned_document", "get_db"]
