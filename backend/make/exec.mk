.PHONY: exec-backend-command exec-backend-command-e2e exec-backend-command-e2e-it \
	exec-backend-command-fuzz exec-backend-command-fuzz-it exec-backend-command-it exec-db-command \
	exec-db-command-e2e exec-db-command-e2e-it exec-db-command-fuzz exec-db-command-fuzz-it \
	exec-db-command-it exec-db-command-staging exec-db-command-staging-it exec-nestbot-command \
	exec-nestbot-command-it backend-exec-command \
	backend-exec-command-e2e backend-exec-command-e2e-it backend-exec-command-fuzz \
	backend-exec-command-fuzz-it backend-exec-command-it backend-exec-db-command \
	backend-exec-db-command-e2e backend-exec-db-command-e2e-it backend-exec-db-command-fuzz \
	backend-exec-db-command-fuzz-it backend-exec-db-command-it backend-exec-db-command-staging \
	backend-exec-db-command-staging-it backend-exec-db-shell backend-exec-nestbot-command \
	backend-exec-nestbot-command-it backend-exec-shell

exec-backend-command: ## Run a command in the backend container
	@$(MAKE) backend-exec-command

exec-backend-command-e2e: ## Run a command in the end-to-end backend container
	@$(MAKE) backend-exec-command-e2e

exec-backend-command-e2e-it: ## Run an interactive command in the end-to-end backend container
	@$(MAKE) backend-exec-command-e2e-it

exec-backend-command-fuzz: ## Run a command in the fuzz backend container
	@$(MAKE) backend-exec-command-fuzz

exec-backend-command-fuzz-it: ## Run an interactive command in the fuzz backend container
	@$(MAKE) backend-exec-command-fuzz-it

exec-backend-command-it: ## Run an interactive command in the backend container
	@$(MAKE) backend-exec-command-it

exec-db-command: ## Run a command in the database container
	@$(MAKE) backend-exec-db-command

exec-db-command-e2e: ## Run a command in the end-to-end database container
	@$(MAKE) backend-exec-db-command-e2e

exec-db-command-e2e-it: ## Run an interactive command in the end-to-end database container
	@$(MAKE) backend-exec-db-command-e2e-it

exec-db-command-fuzz: ## Run a command in the fuzz database container
	@$(MAKE) backend-exec-db-command-fuzz

exec-db-command-fuzz-it: ## Run an interactive command in the fuzz database container
	@$(MAKE) backend-exec-db-command-fuzz-it

exec-db-command-it: ## Run an interactive command in the database container
	@$(MAKE) backend-exec-db-command-it

exec-db-command-staging: ## Run a command in the staging database container
	@$(MAKE) backend-exec-db-command-staging

exec-db-command-staging-it: ## Run an interactive command in the staging database container
	@$(MAKE) backend-exec-db-command-staging-it

exec-nestbot-command: ## Run a command in the NestBot container
	@$(MAKE) backend-exec-nestbot-command

exec-nestbot-command-it: ## Run an interactive command in the NestBot container
	@$(MAKE) backend-exec-nestbot-command-it

# Implementation targets.

backend-exec-command:
ifeq ($(EXEC_MODE),direct)
	@$(CMD)
else
	@docker exec -i nest-backend $(CMD)
endif

backend-exec-command-e2e:
	@docker exec -i e2e-nest-backend $(CMD)

backend-exec-command-e2e-it:
	@docker exec -it e2e-nest-backend $(CMD)

backend-exec-command-fuzz:
	@docker exec -i fuzz-nest-backend $(CMD)

backend-exec-command-fuzz-it:
	@docker exec -it fuzz-nest-backend $(CMD)

backend-exec-command-it:
ifeq ($(EXEC_MODE),direct)
	@$(CMD)
else
	@docker exec -i$(shell [ -t 0 ] && printf t) nest-backend $(CMD)
endif

backend-exec-db-command:
	@docker exec -i nest-db $(CMD)

backend-exec-db-command-e2e:
	@docker exec -i e2e-nest-db $(CMD)

backend-exec-db-command-e2e-it:
	@docker exec -it e2e-nest-db $(CMD)

backend-exec-db-command-fuzz:
	@docker exec -i fuzz-nest-db $(CMD)

backend-exec-db-command-fuzz-it:
	@docker exec -it fuzz-nest-db $(CMD)

backend-exec-db-command-it:
	@docker exec -it nest-db $(CMD)

backend-exec-db-command-staging:
	@docker exec -i staging-nest-db $(CMD)

backend-exec-db-command-staging-it:
	@docker exec -it staging-nest-db $(CMD)

backend-exec-db-shell:
	@CMD="/bin/sh" $(MAKE) backend-exec-db-command-it

backend-exec-shell:
	@CMD="/bin/sh" $(MAKE) backend-exec-command-it

backend-exec-nestbot-command:
ifeq ($(EXEC_MODE),direct)
	@cd backend && poetry run -- $(CMD)
else
	@docker exec -i nest-nestbot $(CMD)
endif

backend-exec-nestbot-command-it:
ifeq ($(EXEC_MODE),direct)
	@cd backend && poetry run -- $(CMD)
else
	@docker exec -i$(shell [ -t 0 ] && printf t) nest-nestbot $(CMD)
endif
