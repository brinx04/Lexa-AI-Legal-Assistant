# backend/app/agents/nodes/common.py
from typing import Any, Callable

from langchain_core.runnables import RunnableConfig

from app.services.llm import Usage


def ctx(config: RunnableConfig | None) -> tuple[Usage | None, Callable[[str], None]]:
    conf: dict[str, Any] = (config or {}).get("configurable", {}) or {}
    on_stage = conf.get("on_stage") or (lambda _stage: None)
    return conf.get("usage"), on_stage
