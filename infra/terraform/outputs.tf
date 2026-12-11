output "cloud_run_url" {
  description = "Deployed Cloud Run service URL."
  value       = google_cloud_run_v2_service.travel_concierge.uri
}

output "service_account_email" {
  description = "Least-privilege runtime service account."
  value       = google_service_account.agent_sa.email
}
