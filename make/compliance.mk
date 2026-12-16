##@ Compliance

.PHONY: compliance-check compliance-dependency-license-check

compliance-check: ## Run compliance checks
	@$(MAKE) compliance-dependency-license-check

# The license check covers runtime dependencies only: the backend main and video groups and the
# frontend production dependencies, as shipped in the production images. Trivy reads licenses from
# installed package metadata, not from lock files, so only these two directories are mounted and
# they should hold production-only installs (see CONTRIBUTING.md).
compliance-dependency-license-check: ## Check runtime dependency licenses with Trivy
	@echo "Running Trivy license check..."
	for directory in backend/.venv frontend/node_modules; do
		if [ ! -d "$$directory" ]; then
			echo "Error: $$directory is missing, install the runtime dependencies first." >&2
			exit 1
		fi
	done
	args=(
		$(TRIVY_DOCKER_ARGS)
		'-v=$(CURDIR)/backend/.venv:/src/backend/.venv:ro'
		'-v=$(CURDIR)/frontend/node_modules:/src/frontend/node_modules:ro'
		"$(TRIVY_IMAGE)"
		rootfs
		'--config=/.trivy.yaml'
		'--scanners=license'
		'--table-mode=detailed'
		/src
	)
	docker run "$${args[@]}"
