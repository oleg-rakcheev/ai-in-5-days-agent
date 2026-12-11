"""Persistent session state factory and async memory consolidation."""

from __future__ import annotations

import asyncio
from typing import Any

from travel_concierge.config import Settings, get_settings
from travel_concierge.observability import configure_logging, redact_pii

_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()


def create_session_service(settings: Settings | None = None) -> Any:
    """Creates a persistent ADK session service (Vertex AI or DatabaseSessionService)."""
    cfg = settings or get_settings()
    logger = configure_logging(cfg)

    if cfg.agent_engine_id and cfg.gcp_project_id:
        from google.adk.sessions import VertexAiSessionService

        logger.info(
            "Using VertexAiSessionService",
            extra={"project": cfg.gcp_project_id, "location": cfg.gcp_location},
        )
        return VertexAiSessionService(
            project=cfg.gcp_project_id,
            location=cfg.gcp_location,
        )

    from google.adk.sessions import DatabaseSessionService

    logger.info(
        "Using DatabaseSessionService",
        extra={"db_backend": cfg.session_db_url.split("://", 1)[0]},
    )
    return DatabaseSessionService(db_url=cfg.session_db_url)


def create_memory_service(settings: Settings | None = None) -> Any:
    """Creates a persistent ADK memory service (VertexAiMemoryBankService or InMemory fallback)."""
    cfg = settings or get_settings()
    if cfg.agent_engine_id and cfg.gcp_project_id:
        from google.adk.memory import VertexAiMemoryBankService

        return VertexAiMemoryBankService(
            project=cfg.gcp_project_id,
            location=cfg.gcp_location,
            agent_engine_id=cfg.agent_engine_id,
        )

    from google.adk.memory import InMemoryMemoryService

    return InMemoryMemoryService()


async def _consolidate_session_memory(memory_service: Any, session: Any) -> None:
    """Runs off the request path to scrub PII and persist session facts to memory."""
    logger = configure_logging()
    try:
        # Scrub any PII from event text before memory ingestion
        for event in getattr(session, "events", []) or []:
            content = getattr(event, "content", None)
            for part in getattr(content, "parts", []) or []:
                text = getattr(part, "text", None)
                if text:
                    part.text = redact_pii(text)

        await memory_service.add_session_to_memory(session)
        logger.info(
            "Async memory consolidation completed",
            extra={
                "event_type": "memory_consolidated",
                "session_id": getattr(session, "id", "unknown"),
            },
        )
    except Exception as exc:
        logger.warning(
            "Async memory consolidation failed",
            extra={"event_type": "memory_error", "error": str(exc)},
        )


async def schedule_async_memory_consolidation(callback_context: Any) -> None:
    """after_agent_callback that schedules background memory consolidation via asyncio.create_task."""
    invocation_ctx = getattr(callback_context, "_invocation_context", None)
    memory_service = getattr(invocation_ctx, "memory_service", None)
    session = getattr(invocation_ctx, "session", None)

    if memory_service is None or session is None:
        return

    task = asyncio.create_task(_consolidate_session_memory(memory_service, session))
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
