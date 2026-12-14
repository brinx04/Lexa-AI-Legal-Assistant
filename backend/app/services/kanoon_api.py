# backend/app/services/kanoon_api.py
"""
Indian Kanoon search — optional "related reading".

Important: a keyword search for "<finding title> contract law india" returns
judgments that *mention* similar words; it does not establish that a judgment
is applicable, current, or even on point. Results are therefore surfaced as
unverified related reading, never as a citation supporting a finding. Proper
legal grounding needs a curated, versioned corpus of authoritative sources
(India Code, official notifications, verified judgments) — see docs/ROADMAP.md.
"""
import json
import logging
import urllib.parse
import urllib.request

from app.core.config import settings

logger = logging.getLogger(__name__)

KANOON_BASE_URL = "https://api.indiankanoon.org"


def kanoon_enabled() -> bool:
    token = settings.KANOON_API_TOKEN.strip()
    return bool(token) and token != "your_test_token_here"


def search_indian_case_law(query: str, max_results: int = 1) -> list:
    if not kanoon_enabled():
        return []
    try:
        url = f"{KANOON_BASE_URL}/search/?formInput={urllib.parse.quote(query)}&pagenum=0"
        # Indian Kanoon's API expects POST for search.
        req = urllib.request.Request(
            url,
            method="POST",
            headers={"Authorization": f"Token {settings.KANOON_API_TOKEN.strip()}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=8) as response:
            data = json.loads(response.read().decode())
        return [
            {
                "title": _strip_tags(doc.get("title", "Untitled judgment")),
                "url": f"https://indiankanoon.org/doc/{doc.get('tid')}/",
            }
            for doc in (data.get("docs") or [])[:max_results]
            if doc.get("tid")
        ]
    except Exception as exc:
        logger.warning("Indian Kanoon search failed: %s", exc)
        return []


def _strip_tags(s: str) -> str:
    import re

    return re.sub(r"<[^>]+>", "", s or "").strip()
