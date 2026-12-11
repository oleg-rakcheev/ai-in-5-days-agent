.PHONY: install lint test eval run-web deploy-cloud-run deploy-agent-engine

install:
	pip install -e ".[dev]"

lint:
	ruff check travel_concierge tests evals

test:
	pytest -v

eval:
	adk eval travel_concierge evals/travel_concierge.evalset.json --config_file_path=evals/test_config.json

run-web:
	adk web --trace_to_cloud .

deploy-cloud-run:
	adk deploy cloud_run \
		--project=$${GCP_PROJECT_ID} \
		--region=$${GCP_LOCATION:-us-central1} \
		--service_name=travel-expense-concierge \
		--trace_to_cloud \
		travel_concierge

deploy-agent-engine:
	adk deploy agent_engine \
		--project=$${GCP_PROJECT_ID} \
		--region=$${GCP_LOCATION:-us-central1} \
		--staging_bucket=gs://$${GCP_PROJECT_ID}-travel-concierge-artifacts \
		--trace_to_cloud \
		travel_concierge
