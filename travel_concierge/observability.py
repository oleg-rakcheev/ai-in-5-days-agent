"""Observability: structured JSON logging, PII redaction, Cloud Trace and Intent/Outcome capture."""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from contextlib import contextmanager
from typing import Any, Iterator

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

from travel_concierge.config import Settings, get_settings

# Regex patterns for local/fallback PII redaction
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_PASSPORT_RE = re.compile(r"\b(?:PASSPORT|PASS|ID)[-\s:#]*[A-Z0-9]{6,12}\b", re.IGNORECASE)
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

_TRACING_INITIALIZED = False


def redact_pii(text: str, use_cloud_dlp: bool | None = None) -> str:
    """Scrubs PII from text before logging, model prompts or persistent memory writes.

    Uses Google Cloud DLP (`deidentify_content`) when enabled and configured,
    and always applies deterministic regex redaction as a safety net.
    """
    if not text:
        return text

    settings = get_settings()
    dlp_enabled = settings.enable_cloud_dlp if use_cloud_dlp is None else use_cloud_dlp
    cleaned = text

    if dlp_enabled and settings.gcp_project_id:
        try:  # pragma: no cover - requires live GCP DLP API
            from google.cloud import dlp_v2

            dlp_client = dlp_v2.DlpServiceClient()
            parent = f"projects/{settings.gcp_project_id}"
            inspect_config = {
                "info_types": [
                    {"name": "EMAIL_ADDRESS"},
                    {"name": "PHONE_NUMBER"},
                    {"name": "CREDIT_CARD_NUMBER"},
                    {"name": "PASSPORT"},
                    {"name": "US_SOCIAL_SECURITY_NUMBER"},
                ]
            }
            deidentify_config = {
                "info_type_transformations": {
                    "transformations": [
                        {
                            "primitive_transformation": {
                                "replace_with_info_type_config": {}
                            }
                        }
                    ]
                }
            }
            response = dlp_client.deidentify_content(
                request={
                    "parent": parent,
                    "inspect_config": inspect_config,
                    "deidentify_config": deidentify_config,
                    "item": {"value": cleaned},
                }
            )
            cleaned = response.item.value
        except Exception:
            pass

    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = _SSN_RE.sub("[REDACTED_SSN]", cleaned)
    cleaned = _PASSPORT_RE.sub("[REDACTED_ID]", cleaned)
    cleaned = _CARD_RE.sub("[REDACTED_CARD]", cleaned)
    cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    return cleaned


def redact_structure(data: Any) -> Any:
    """Recursively redacts PII from dicts, lists and strings."""
    if isinstance(data, str):
        return redact_pii(data)
    if isinstance(data, dict):
        return {k: redact_structure(v) for k, v in data.items()}
    if isinstance(data, list):
        return [redact_structure(item) for item in data]
    return data


class StructuredJsonFormatter(logging.Formatter):
    """Emits Cloud-Logging-compatible structured JSON log records with PII redaction."""

    _RESERVED = {
        "name",
        "msg",
        "args",
        "levelname",
        "levelno",
        "pathname",
        "filename",
        "module",
        "exc_info",
        "exc_text",
        "stack_info",
        "lineno",
        "funcName",
        "created",
        "msecs",
        "relativeCreated",
        "thread",
        "threadName",
        "processName",
        "process",
        "message",
        "asctime",
    }

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "severity": record.levelname,
            "logger": record.name,
            "message": redact_pii(record.getMessage()),
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
        }
        for key, value in record.__dict__.items():
            if key not in self._RESERVED and not key.startswith("_"):
                payload[key] = redact_structure(value)
        if record.exc_info:
            payload["exception"] = redact_pii(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(settings: Settings | None = None) -> logging.Logger:
    """Configures structured JSON logging (and Cloud Logging handler when on GCP)."""
    cfg = settings or get_settings()
    root_logger = logging.getLogger("travel_concierge")
    root_logger.setLevel(getattr(logging, cfg.log_level.upper(), logging.INFO))

    if not root_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(StructuredJsonFormatter())
        root_logger.addHandler(handler)
        root_logger.propagate = False

    if cfg.gcp_project_id and cfg.enable_cloud_trace:
        try:  # pragma: no cover - requires live GCP credentials
            import google.cloud.logging as gcp_logging

            gcp_client = gcp_logging.Client(project=cfg.gcp_project_id)
            gcp_client.setup_logging()
        except Exception as exc:
            root_logger.warning("Cloud Logging setup skipped", extra={"error": str(exc)})

    return root_logger


def configure_tracing(settings: Settings | None = None) -> trace.Tracer:
    """Configures OpenTelemetry tracing with CloudTraceSpanExporter when enabled."""
    global _TRACING_INITIALIZED
    cfg = settings or get_settings()

    if not _TRACING_INITIALIZED:
        provider = TracerProvider(
            resource=Resource.create({"service.name": cfg.app_name})
        )
        if cfg.enable_cloud_trace and cfg.gcp_project_id:
            try:  # pragma: no cover - requires live GCP credentials
                from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter

                exporter = CloudTraceSpanExporter(project_id=cfg.gcp_project_id)
                provider.add_span_processor(BatchSpanProcessor(exporter))
            except Exception as exc:
                logging.getLogger("travel_concierge").warning(
                    "CloudTraceSpanExporter unavailable; falling back to local spans",
                    extra={"error": str(exc)},
                )
        else:
            # Keep tracing active locally without flooding stdout unless debug is needed
            if cfg.log_level.upper() == "DEBUG":
                provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

        trace.set_tracer_provider(provider)
        _TRACING_INITIALIZED = True

    return trace.get_tracer("travel_concierge")


@contextmanager
def trace_external_call(span_name: str, attributes: dict[str, Any] | None = None) -> Iterator[Any]:
    """Context manager creating a custom OpenTelemetry span around external API calls."""
    tracer = configure_tracing()
    with tracer.start_as_current_span(span_name) as span:
        if attributes:
            for key, value in attributes.items():
                span.set_attribute(key, str(redact_structure(value)))
        yield span


# ---------------------------------------------------------------------------
# Intent vs. Outcome Tool Callbacks
# ---------------------------------------------------------------------------

_INFLIGHT_TOOLS: dict[str, dict[str, Any]] = {}


def _extract_context_ids(tool_context: Any) -> tuple[str, str]:
    session_id = "unknown"
    user_id = "unknown"
    if tool_context is not None:
        session = getattr(tool_context, "session", None)
        if session is not None:
            session_id = str(getattr(session, "id", "unknown"))
            user_id = str(getattr(session, "user_id", "unknown"))
        else:
            session_id = str(getattr(tool_context, "invocation_id", "unknown"))
    return session_id, user_id


def log_tool_intent(tool: Any, args: dict[str, Any], tool_context: Any) -> None:
    """before_tool_callback that logs planned tool intent with a correlation ID."""
    logger = configure_logging()
    tool_name = getattr(tool, "name", str(tool))
    session_id, user_id = _extract_context_ids(tool_context)
    correlation_id = str(uuid.uuid4())
    key = f"{session_id}:{tool_name}"

    _INFLIGHT_TOOLS[key] = {
        "correlation_id": correlation_id,
        "start_time": time.perf_counter(),
    }

    logger.info(
        "Tool intent recorded",
        extra={
            "event_type": "tool_intent",
            "correlation_id": correlation_id,
            "session_id": session_id,
            "user_id": user_id,
            "tool_name": tool_name,
            "tool_args": redact_structure(args),
        },
    )


def log_tool_outcome(
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
    tool_response: Any,
) -> None:
    """after_tool_callback that logs tool outcome and latency correlated to intent."""
    logger = configure_logging()
    tool_name = getattr(tool, "name", str(tool))
    session_id, user_id = _extract_context_ids(tool_context)
    key = f"{session_id}:{tool_name}"
    inflight = _INFLIGHT_TOOLS.pop(key, None)

    correlation_id = inflight["correlation_id"] if inflight else str(uuid.uuid4())
    latency_ms = (
        round((time.perf_counter() - inflight["start_time"]) * 1000, 2)
        if inflight
        else 0.0
    )
    status = (
        tool_response.get("status", "ok")
        if isinstance(tool_response, dict)
        else "ok"
    )

    logger.info(
        "Tool outcome recorded",
        extra={
            "event_type": "tool_outcome",
            "correlation_id": correlation_id,
            "session_id": session_id,
            "user_id": user_id,
            "tool_name": tool_name,
            "status": status,
            "latency_ms": latency_ms,
        },
    )
