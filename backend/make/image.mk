.PHONY: backend-image-build backend-image-sbom backend-image-build-local \
	nestbot-image-build nestbot-image-build-local

BACKEND_IMAGE_NAME ?= nest-backend-local
NESTBOT_IMAGE_NAME ?= nest-nestbot-local
SBOM_VERSION := $(if $(RELEASE_VERSION),$(RELEASE_VERSION),local)
BACKEND_SBOM_OUTPUT ?= backend-sbom-$(SBOM_VERSION).cdx.json

backend-image-build:
	@args=(
		'--no-cache'
		'--target=backend'
		'-f=docker/backend/Dockerfile'
		'-t=nest-backend-local'
		backend
	)
	DOCKER_BUILDKIT=1 docker build "$${args[@]}"

# Keep $(MAKE) out of the SBOM recipe so `make -n` does not run docker under .ONESHELL.
backend-image-build-local:
	@if [ "$(BACKEND_IMAGE_NAME)" = "nest-backend-local" ]; then
		$(MAKE) backend-image-build
	fi

nestbot-image-build:
	@args=(
		'--no-cache'
		'-f=docker/backend/Dockerfile.nestbot'
		'-t=nest-nestbot-local'
		backend
	)
	DOCKER_BUILDKIT=1 docker build "$${args[@]}"

# Build the image only when the default local name is being scanned.
nestbot-image-build-local:
	@if [ "$(NESTBOT_IMAGE_NAME)" = "nest-nestbot-local" ]; then
		$(MAKE) nestbot-image-build
	fi

backend-image-sbom: backend-image-build-local
	@echo "Generating SBOM for image: $(BACKEND_IMAGE_NAME)..."
	image="$$(grep -E '^FROM aquasec/trivy:' docker/trivy/Dockerfile | sed 's/^FROM //')"
	args=(
		'--rm'
		'-v=/var/run/docker.sock:/var/run/docker.sock'
		'-v=$(CURDIR)/.trivy-cache:/root/.cache/trivy'
		'-v=$(CURDIR):/work'
		"$$image"
		image
		'--format=cyclonedx'
		'--output=/work/$(BACKEND_SBOM_OUTPUT)'
		$(BACKEND_IMAGE_NAME)
	)
	docker run "$${args[@]}"
