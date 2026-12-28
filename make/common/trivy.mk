# Shared parts of the Trivy docker run commands. Use them inside a bash array, for example:
#   args=($(TRIVY_DOCKER_ARGS) '-v=$(CURDIR):/src' "$(TRIVY_IMAGE)" fs /src)
TRIVY_IMAGE = $$(grep -E '^FROM aquasec/trivy:' docker/trivy/Dockerfile | sed 's/^FROM //')

TRIVY_DOCKER_ARGS = \
	'--rm' \
	'-v=$(CURDIR)/.trivyignore.yaml:/.trivyignore.yaml:ro' \
	'-v=$(CURDIR)/.trivy.yaml:/.trivy.yaml:ro' \
	'-v=$(CURDIR)/.trivy-cache:/root/.cache/trivy'
