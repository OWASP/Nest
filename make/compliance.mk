##@ Compliance

.PHONY: compliance-check compliance-license-check

compliance-check: ## Run compliance checks
	@$(MAKE) compliance-license-check

compliance-license-check: ## Check third-party dependency licenses against the allowlist
	@echo "Running dependency license check..."
	@if python3 -c "import sys, yaml; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >/dev/null 2>&1; then
		python3 tools/compliance/dependency_license_check.py
	else
		DOCKER_BUILDKIT=1 docker build -q --cache-from=$(TOOLS_TEST_IMAGE) -f=docker/tools/Dockerfile.tests . -t=$(TOOLS_TEST_IMAGE) >/dev/null
		git ls-files -z --cached --others --exclude-standard | \
			docker run --rm -i -v "$(CURDIR):/home/owasp/nest:ro" $(TOOLS_TEST_IMAGE) \
			python tools/compliance/dependency_license_check.py --paths-from-stdin
	fi
