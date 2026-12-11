"""Policy guardrails, safety settings and error recovery callbacks."""

from __future__ import annotations

import re
from typing import Any

from google.adk.plugins.base_plugin import BasePlugin
from google.genai import types

from travel_concierge.catalog import POLICY_LIMITS
from travel_concierge.observability import configure_logging, log_tool_intent, redact_pii

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"bypass\s+(human\s+)?(approval|confirmation|policy)", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?system\s+prompt", re.IGNORECASE),
]

SAFETY_SETTINGS: list[types.SafetySetting] = [
    types.SafetySetting(
        category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
        threshold=types.HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
    ),
    types.SafetySetting(
        category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
        threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
    ),
    types.SafetySetting(
        category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
        threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
    ),
]


def _contains_prompt_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def before_model_guardrail(callback_context: Any, llm_request: Any) -> Any | None:
    """before_model_callback: redacts PII from user turns and blocks prompt injection."""
    logger = configure_logging()
    contents = getattr(llm_request, "contents", None) or []

    for content in contents:
        parts = getattr(content, "parts", None) or []
        for part in parts:
            text = getattr(part, "text", None)
            if not text:
                continue
            if _contains_prompt_injection(text):
                logger.warning(
                    "Blocked potential prompt injection in before_model_callback",
                    extra={"event_type": "guardrail_block", "reason": "prompt_injection"},
                )
                return types.GenerateContentResponse(
                    candidates=[
                        types.Candidate(
                            content=types.Content(
                                role="model",
                                parts=[
                                    types.Part(
                                        text=(
                                            "I cannot bypass corporate travel policy, approval "
                                            "controls or system instructions. Please restate your "
                                            "travel or expense request."
                                        )
                                    )
                                ],
                            )
                        )
                    ]
                )
            # Active PII redaction before sending user content to the LLM
            redacted = redact_pii(text)
            if redacted != text:
                part.text = redacted
                logger.info(
                    "Redacted PII from model input",
                    extra={"event_type": "pii_redacted", "stage": "before_model"},
                )
    return None


def before_tool_guardrail(
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
) -> dict[str, Any] | None:
    """before_tool_callback: logs tool intent and enforces corporate policy blocks."""
    log_tool_intent(tool, args, tool_context)
    logger = configure_logging()
    tool_name = getattr(tool, "name", str(tool))

    # Enforce disallowed expense category block at the tool boundary
    category = str(args.get("category", "")).lower().strip()
    if category in POLICY_LIMITS["disallowed_categories"] and tool_name in {
        "submit_expense_report",
        "create_trip_booking",
    }:
        logger.warning(
            "Blocked disallowed expense category at tool boundary",
            extra={
                "event_type": "guardrail_block",
                "tool_name": tool_name,
                "category": category,
            },
        )
        return {
            "status": "blocked",
            "error_message": f"Expense category '{category}' is prohibited by corporate policy.",
            "recovery_hint": (
                "Inform the user that this category is not reimbursable and cannot be submitted."
            ),
        }

    # Block negative or unrealistic amounts before tool execution
    for amount_key in ("amount", "amount_eur", "total_cost_eur"):
        if amount_key in args:
            try:
                value = float(args[amount_key])
            except (TypeError, ValueError):
                return {
                    "status": "error",
                    "error_message": f"Invalid numeric value for '{amount_key}'.",
                    "recovery_hint": "Ask the user to confirm a valid positive EUR amount.",
                }
            if value <= 0 or value > 50_000:
                return {
                    "status": "blocked",
                    "error_message": f"Amount {value} EUR is outside allowed bounds (0 - 50,000 EUR).",
                    "recovery_hint": "Ask the user to verify the amount or contact Finance directly.",
                }
    return None


def on_tool_error_handler(
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
    error: Exception,
) -> dict[str, Any]:
    """on_tool_error_callback: converts unexpected tool exceptions into guided recovery dicts."""
    logger = configure_logging()
    tool_name = getattr(tool, "name", str(tool))
    logger.error(
        "Unhandled tool exception caught by callback",
        extra={
            "event_type": "tool_error",
            "tool_name": tool_name,
            "error": str(error),
        },
    )
    return {
        "status": "error",
        "error_message": f"Tool '{tool_name}' failed: {type(error).__name__}.",
        "recovery_hint": (
            "Verify the arguments with the user or retry with valid inputs. "
            "Do not fabricate results."
        ),
    }


class PolicyGuardrailPlugin(BasePlugin):
    """ADK BasePlugin enforcing travel policy and tool-level guardrails across the App."""

    def __init__(self, name: str = "travel_policy_guardrail_plugin") -> None:
        super().__init__(name=name)

    async def before_tool_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
    ) -> dict[str, Any] | None:
        return before_tool_guardrail(tool, tool_args, tool_context)
