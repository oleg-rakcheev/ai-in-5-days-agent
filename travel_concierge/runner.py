"""Production runner and Vertex AI Agent Engine entrypoint with persistent sessions & tracing."""

from __future__ import annotations

from typing import Any

from google.adk.runners import Runner

from travel_concierge.agent import app, root_agent
from travel_concierge.config import get_settings
from travel_concierge.memory import create_memory_service, create_session_service
from travel_concierge.observability import configure_logging, configure_tracing


def create_runner() -> Runner:
    """Builds an ADK Runner wired with persistent sessions, memory service and app plugins."""
    settings = get_settings()
    configure_logging(settings)
    configure_tracing(settings)

    session_service = create_session_service(settings)
    memory_service = create_memory_service(settings)

    return Runner(
        app=app,
        session_service=session_service,
        memory_service=memory_service,
    )


def create_agent_engine_app() -> Any:
    """Builds a Vertex AI Agent Engine AdkApp with managed sessions and Cloud Trace enabled."""
    from vertexai.preview.reasoning_engines import AdkApp

    return AdkApp(
        agent=root_agent,
        enable_tracing=True,
    )
