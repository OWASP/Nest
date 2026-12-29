.PHONY: infrastructure-backend-index-data infrastructure-backend-load-data \
	infrastructure-backend-migrate infrastructure-check-auth-token infrastructure-down \
	infrastructure-refresh infrastructure-sync-env infrastructure-up

DOCKER_GID := $(shell stat -c '%g' /var/run/docker.sock 2>/dev/null || stat -f '%g' /var/run/docker.sock 2>/dev/null)
export DOCKER_GID

INFRASTRUCTURE_COMPOSE = docker compose \
	--project-name nest-infrastructure \
	-f docker-compose/infrastructure/compose.yaml

infrastructure-check-auth-token:
	@if [ -z "$${LOCALSTACK_AUTH_TOKEN:-}" ]; then \
		if [ -t 2 ]; then \
			printf '\033[1;31mError:\033[0m LOCALSTACK_AUTH_TOKEN is not set.\n' >&2; \
		else \
			echo "Error: LOCALSTACK_AUTH_TOKEN is not set." >&2; \
		fi; \
		exit 1; \
	fi

infrastructure-backend-index-data: infrastructure-check-auth-token ## Run the backend index-data ECS task on LocalStack
	@$(MAKE) infrastructure-image-build || exit $$?; \
	$(INFRASTRUCTURE_COMPOSE) run --rm runner python -m scripts.run_ecs_task index-data

infrastructure-backend-load-data: infrastructure-check-auth-token ## Run the backend load-data ECS task on LocalStack
	@$(MAKE) infrastructure-image-build || exit $$?; \
	$(INFRASTRUCTURE_COMPOSE) run --rm runner python -m scripts.run_ecs_task load-data

infrastructure-backend-migrate: infrastructure-check-auth-token ## Run the backend migrate ECS task on LocalStack
	@$(MAKE) infrastructure-image-build || exit $$?; \
	$(INFRASTRUCTURE_COMPOSE) run --rm runner python -m scripts.run_ecs_task migrate

infrastructure-down: ## Stop LocalStack and remove its containers
	@$(INFRASTRUCTURE_COMPOSE) down --remove-orphans

infrastructure-refresh: infrastructure-check-auth-token ## Refresh an existing deployment on LocalStack
	@$(MAKE) infrastructure-image-build || exit $$?; \
	$(INFRASTRUCTURE_COMPOSE) up --build --wait localstack || exit $$?; \
	$(INFRASTRUCTURE_COMPOSE) run --rm runner python -m scripts.run_deploy --refresh

infrastructure-sync-env: infrastructure-check-auth-token ## Sync backend and frontend .env values into LocalStack SSM parameters and Secrets Manager
	@$(MAKE) infrastructure-image-build || exit $$?; \
	$(INFRASTRUCTURE_COMPOSE) up --build --wait localstack || exit $$?; \
	$(INFRASTRUCTURE_COMPOSE) run --rm runner python -m scripts.run_sync_env $(SYNC_ENV_ARGS)

infrastructure-up: infrastructure-check-auth-token fetch-nest-dump ## Start LocalStack and deploy infrastructure
	@$(MAKE) infrastructure-image-build || exit $$?; \
	$(INFRASTRUCTURE_COMPOSE) up --build --wait localstack || exit $$?; \
	$(INFRASTRUCTURE_COMPOSE) run --rm runner python -m scripts.run_deploy
