"""Multi-agent ADK orchestration for the Travel & Expense Concierge."""

from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.apps.app import App, EventsCompactionConfig
from google.adk.plugins.logging_plugin import LoggingPlugin
from google.adk.tools import FunctionTool
from google.genai import types

from travel_concierge.config import get_settings
from travel_concierge.guardrails import (
    SAFETY_SETTINGS,
    PolicyGuardrailPlugin,
    before_model_guardrail,
    before_tool_guardrail,
    on_tool_error_handler,
)
from travel_concierge.memory import schedule_async_memory_consolidation
from travel_concierge.observability import (
    configure_logging,
    configure_tracing,
    log_tool_outcome,
)
from travel_concierge.prompts import (
    BOOKING_AND_EXPENSE_AGENT_INSTRUCTION,
    COORDINATOR_INSTRUCTION,
    GLOBAL_INSTRUCTION,
    RESEARCH_AGENT_INSTRUCTION,
)
from travel_concierge.tools import (
    booking_requires_confirmation,
    convert_currency,
    create_trip_booking,
    expense_requires_confirmation,
    search_mock_flights,
    search_mock_hotels,
    submit_expense_report,
    validate_expense_policy,
    get_destination_weather,
)

settings = get_settings()
configure_logging(settings)
configure_tracing(settings)

_GENERATE_CONTENT_CONFIG = types.GenerateContentConfig(
    temperature=0.2,
    safety_settings=SAFETY_SETTINGS,
)

# High-stakes tools wrapped with code-enforced Human-in-the-Loop confirmation predicates
create_trip_booking_tool = FunctionTool(
    func=create_trip_booking,
    require_confirmation=booking_requires_confirmation,
)

submit_expense_report_tool = FunctionTool(
    func=submit_expense_report,
    require_confirmation=expense_requires_confirmation,
)

# Sub-agent 1: Fast model (Flash) for public API lookups and catalog extraction
travel_research_agent = LlmAgent(
    name="travel_research_agent",
    model=settings.fast_model,
    description=(
        "Researches destination weather, converts currencies and searches synthetic "
        "flights and hotels."
    ),
    instruction=RESEARCH_AGENT_INSTRUCTION,
    generate_content_config=_GENERATE_CONTENT_CONFIG,
    tools=[
        get_destination_weather,
        convert_currency,
        search_mock_flights,
        search_mock_hotels,
    ],
    before_model_callback=before_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=log_tool_outcome,
    on_tool_error_callback=on_tool_error_handler,
)

# Sub-agent 2: Reasoning model (Pro) for policy evaluation, bookings and expenses
booking_and_expense_agent = LlmAgent(
    name="booking_and_expense_agent",
    model=settings.reasoning_model,
    description=(
        "Validates corporate travel policy compliance, creates trip bookings and "
        "submits expense reports with human-in-the-loop approval gates."
    ),
    instruction=BOOKING_AND_EXPENSE_AGENT_INSTRUCTION,
    generate_content_config=_GENERATE_CONTENT_CONFIG,
    tools=[
        validate_expense_policy,
        create_trip_booking_tool,
        submit_expense_report_tool,
    ],
    before_model_callback=before_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=log_tool_outcome,
    on_tool_error_callback=on_tool_error_handler,
)

# Root coordinator: Fast model (Flash) routing across specialized sub-agents
root_agent = LlmAgent(
    name="travel_expense_coordinator",
    model=settings.fast_model,
    description=(
        "Coordinates travel research, policy compliance, bookings and expense "
        "submissions across specialized sub-agents."
    ),
    global_instruction=GLOBAL_INSTRUCTION,
    instruction=COORDINATOR_INSTRUCTION,
    generate_content_config=_GENERATE_CONTENT_CONFIG,
    sub_agents=[travel_research_agent, booking_and_expense_agent],
    before_model_callback=before_model_guardrail,
    before_tool_callback=before_tool_guardrail,
    after_tool_callback=log_tool_outcome,
    after_agent_callback=schedule_async_memory_consolidation,
    on_tool_error_callback=on_tool_error_handler,
)

# ADK App with history compaction and registered plugins
app = App(
    name=settings.app_name,
    root_agent=root_agent,
    events_compaction_config=EventsCompactionConfig(
        compaction_interval=5,
        overlap_size=2,
    ),
    plugins=[
        PolicyGuardrailPlugin(),
        LoggingPlugin(),
    ],
)
