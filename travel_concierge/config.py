"""Configuration and Secret Manager loader for Travel & Expense Concierge."""

from __future__ import annotations

import logging
import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and Secret Manager."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="travel_concierge")

    # Strategic model routing: Flash for routing/API lookups, Pro for planning/policy reasoning
    fast_model: str = Field(default="gemini-4-hydrogen", alias="FAST_MODEL")
    reasoning_model: str = Field(default="gemini-4-neon", alias="REASONING_MODEL")

    # Google Cloud project / deployment settings
    gcp_project_id: str | None = Field(default=None, alias="GCP_PROJECT_ID")
    gcp_location: str = Field(default="us-central1", alias="GCP_LOCATION")
    secret_manager_api_key_name: str = Field(
        default="gemini-api-key",
        alias="SECRET_MANAGER_API_KEY_NAME",
    )
    use_vertexai: bool = Field(default=False, alias="GOOGLE_GENAI_USE_VERTEXAI")

    # Persistent session & memory backend
    session_db_url: str = Field(
        default="sqlite:///./local_sessions.db",
        alias="SESSION_DB_URL",
    )
    agent_engine_id: str | None = Field(default=None, alias="AGENT_ENGINE_ID")

    # Observability & PII redaction
    enable_cloud_trace: bool = Field(default=False, alias="ENABLE_CLOUD_TRACE")
    enable_cloud_dlp: bool = Field(default=False, alias="ENABLE_CLOUD_DLP")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Human-in-the-Loop confirmation thresholds (EUR)
    booking_confirmation_threshold_eur: float = Field(
        default=500.0,
        alias="BOOKING_CONFIRMATION_THRESHOLD_EUR",
    )
    expense_confirmation_threshold_eur: float = Field(
        default=250.0,
        alias="EXPENSE_CONFIRMATION_THRESHOLD_EUR",
    )


def fetch_secret_from_gcp(project_id: str, secret_name: str, version: str = "latest") -> str | None:
    """Reads a secret payload from Google Cloud Secret Manager using ADC."""
    try:
        from google.cloud import secretmanager

        client = secretmanager.SecretManagerServiceClient()
        resource_name = f"projects/{project_id}/secrets/{secret_name}/versions/{version}"
        response = client.access_secret_version(request={"name": resource_name})
        return response.payload.data.decode("utf-8").strip()
    except Exception as exc:  # pragma: no cover - requires live GCP project
        logger.warning(
            "Secret Manager lookup skipped or failed",
            extra={"secret_name": secret_name, "error": str(exc)},
        )
        return None


def ensure_api_key_configured(settings: Settings) -> None:
    """Loads GOOGLE_API_KEY from Secret Manager if running without Vertex AI ADC."""
    if settings.use_vertexai or os.environ.get("GOOGLE_API_KEY"):
        return
    if settings.gcp_project_id:
        secret_value = fetch_secret_from_gcp(
            project_id=settings.gcp_project_id,
            secret_name=settings.secret_manager_api_key_name,
        )
        if secret_value:
            os.environ["GOOGLE_API_KEY"] = secret_value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Returns cached application settings."""
    settings = Settings()
    ensure_api_key_configured(settings)
    return settings
