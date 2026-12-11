terraform {
  required_version = ">= 1.6.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# Dedicated least-privilege runtime service account
resource "google_service_account" "agent_sa" {
  account_id   = "travel-concierge-agent"
  display_name = "Travel & Expense Concierge ADK Agent"
}

# Secret Manager secret for API key (value populated out-of-band, never in IaC)
resource "google_secret_manager_secret" "gemini_api_key" {
  secret_id = "gemini-api-key"

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "agent_secret_access" {
  secret_id = google_secret_manager_secret.gemini_api_key.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.agent_sa.email}"
}

# Least-privilege IAM roles for Vertex AI, Cloud Trace, Cloud Logging and DLP
locals {
  agent_roles = [
    "roles/aiplatform.user",
    "roles/cloudtrace.agent",
    "roles/logging.logWriter",
    "roles/dlp.user",
    "roles/cloudsql.client",
  ]
}

resource "google_project_iam_member" "agent_iam" {
  for_each = toset(local.agent_roles)
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.agent_sa.email}"
}

# Cloud Storage bucket for agent eval artifacts and staging
resource "google_storage_bucket" "agent_artifacts" {
  name                        = "${var.project_id}-travel-concierge-artifacts"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = true
}

# Cloud Run service hosting the ADK API server with Cloud Trace and Secret Manager
resource "google_cloud_run_v2_service" "travel_concierge" {
  name     = var.service_name
  location = var.region

  template {
    service_account = google_service_account.agent_sa.email

    containers {
      image = var.container_image

      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "GCP_LOCATION"
        value = var.region
      }
      env {
        name  = "GOOGLE_GENAI_USE_VERTEXAI"
        value = "TRUE"
      }
      env {
        name  = "ENABLE_CLOUD_TRACE"
        value = "true"
      }
      env {
        name  = "ENABLE_CLOUD_DLP"
        value = "true"
      }
      env {
        name = "GOOGLE_API_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.gemini_api_key.secret_id
            version = "latest"
          }
        }
      }
    }
  }
}
