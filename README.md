# Travel & Expense Concierge Agent (ADK)

A public multi-agent Travel & Expense Concierge built with Google Agent Development Kit (ADK), free public APIs ([Open-Meteo](https://open-meteo.com/) and [Frankfurter FX](https://www.frankfurter.app/)) and 100% synthetic flight, hotel and corporate travel policy data.

> **Public Data Notice:** This repository contains zero proprietary or internal company data. All flights, hotels, bookings and policy rules are synthetic.

## Architecture

```text
User
 └── travel_expense_coordinator (gemini-4-hydrogen)
      ├── travel_research_agent (gemini-4-hydrogen)
      │    ├── get_destination_weather (Open-Meteo public API)
      │    ├── convert_currency (Frankfurter public FX API)
      │    ├── search_mock_flights (synthetic catalog)
      │    └── search_mock_hotels (synthetic catalog)
      └── booking_and_expense_agent (gemini-4-neon)
           ├── validate_expense_policy
           ├── create_trip_booking (HITL confirmation >= 500 EUR)
           └── submit_expense_report (HITL confirmation >= 250 EUR)
```

## AgentOps Capabilities
* **Tool & Interface Design:** Google-style docstrings, `verb_object` names, Pydantic schemas with `Literal`/`Enum` validation and guided error recovery dicts (`recovery_hint`) + `on_tool_error_callback`.
* **Context & Memory:** Dedicated constitutional prompts (`prompts.py`), history compaction (`EventsCompactionConfig`), persistent session storage (`DatabaseSessionService` / `VertexAiSessionService`) and async background memory consolidation (`asyncio.create_task`).
* **Orchestration & Safety:** Multi-agent coordinator pattern, strategic Flash vs. Pro model routing, `PolicyGuardrailPlugin` (`BasePlugin`) + `before_model_callback` / `before_tool_callback` blocking prompt injection and prohibited categories, Gemini `safety_settings` and code-enforced HITL `require_confirmation` predicates.
* **Observability:** Structured JSON logging, correlated `tool_intent` / `tool_outcome` callbacks, OpenTelemetry `CloudTraceSpanExporter` + `--trace_to_cloud` and active PII redaction (Cloud DLP + regex fallback).
* **Infrastructure & Evals:** ADK `*.evalset.json` + `test_config.json` thresholds, Terraform IaC (`infra/terraform/`), Secret Manager integration, `Dockerfile` and pinned GitHub Actions CI.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# Edit .env and add your GOOGLE_API_KEY (never commit .env)

# Run unit tests
make test

# Run ADK web UI with Cloud Trace flag
make run-web

# Run automated ADK evaluations
make eval
```

## Deploy to Google Cloud

```bash
export GCP_PROJECT_ID="your-gcp-project-id"
export GCP_LOCATION="us-central1"

# Cloud Run
make deploy-cloud-run

# Vertex AI Agent Engine
make deploy-agent-engine
```
