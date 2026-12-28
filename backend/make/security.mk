.PHONY: backend-dependency-vulnerability-audit backend-security-image-scan \
	nestbot-security-image-scan

backend-dependency-vulnerability-audit:
	@echo "Auditing backend Python dependencies..."
	@$(MAKE) code-checks CMD='cd backend && \
		req=$$(mktemp) && trap "rm -f \"$$req\"" EXIT && \
		poetry export -f requirements.txt --all-groups -o "$$req" && \
		pip-audit --disable-pip -r "$$req"'

backend-security-image-scan: backend-image-build-local
	@echo "Scanning image: $(BACKEND_IMAGE_NAME)..."
	image="$$(grep -E '^FROM aquasec/trivy:' docker/trivy/Dockerfile | sed 's/^FROM //; s/ AS .*//' | head -1)"
	args=(
		'--rm'
		'-v=$(CURDIR)/.trivyignore.yaml:/.trivyignore.yaml:ro'
		'-v=/var/run/docker.sock:/var/run/docker.sock'
		'-v=$(CURDIR)/.trivy.yaml:/.trivy.yaml:ro'
		'-v=$(CURDIR)/.trivy-cache:/root/.cache/trivy'
		"$$image"
		image
		'--config=/.trivy.yaml'
		'--image-config-scanners=misconfig,secret'
		$(BACKEND_IMAGE_NAME)
	)
	docker run "$${args[@]}"

# NestBot runs on a Debian base (CrewAI has no musl wheels). Debian leaves many low-impact
# CVEs without a fix, so this scan fails only on findings that have one.
nestbot-security-image-scan: nestbot-image-build-local
	@echo "Scanning image: $(NESTBOT_IMAGE_NAME)..."
	image="$$(grep -E '^FROM aquasec/trivy:' docker/trivy/Dockerfile | sed 's/^FROM //; s/ AS .*//' | head -1)"
	args=(
		'--rm'
		'-v=$(CURDIR)/.trivyignore.yaml:/.trivyignore.yaml:ro'
		'-v=/var/run/docker.sock:/var/run/docker.sock'
		'-v=$(CURDIR)/.trivy.yaml:/.trivy.yaml:ro'
		'-v=$(CURDIR)/.trivy-cache:/root/.cache/trivy'
		"$$image"
		image
		'--config=/.trivy.yaml'
		'--ignore-unfixed'
		'--image-config-scanners=misconfig,secret'
		$(NESTBOT_IMAGE_NAME)
	)
	docker run "$${args[@]}"
