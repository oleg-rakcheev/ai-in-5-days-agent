variable "project_id" {
  description = "Google Cloud project ID (e.g. your Argolis sandbox project)."
  type        = string
}

variable "region" {
  description = "Google Cloud region for deployment."
  type        = string
  default     = "us-central1"
}

variable "service_name" {
  description = "Cloud Run service name."
  type        = string
  default     = "travel-expense-concierge"
}

variable "container_image" {
  description = "Container image URI built from the root Dockerfile."
  type        = string
}
