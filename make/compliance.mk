##@ Compliance

.PHONY: compliance-check compliance-license-check

compliance-check: ## Run compliance checks
	@$(MAKE) compliance-license-check

compliance-license-check: ## Check repository and dependency licenses with Trivy
	@echo "Running Trivy license check..."
	image="$$(grep -E '^FROM aquasec/trivy:' docker/trivy/Dockerfile | sed 's/^FROM //')"
	args=(
		'--rm'
		'-v=$(CURDIR):/src'
		'-v=$(CURDIR)/.trivyignore.yaml:/.trivyignore.yaml:ro'
		'-v=$(CURDIR)/.trivy.yaml:/.trivy.yaml:ro'
		'-v=$(CURDIR)/.trivy-cache:/root/.cache/trivy'
		"$$image"
		fs
		'--config=/.trivy.yaml'
		'--scanners=license'
		'--license-full'
		/src
	)
	docker run "$${args[@]}"
