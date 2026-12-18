# Shared OpenTofu image pin helpers.
# Version/digest are pinned in docker/code-checks/Dockerfile and
# docker/infrastructure/Dockerfile.tests (keep those in sync).

.PHONY: check-opentofu-version

# Full image reference including digest, e.g. ghcr.io/opentofu/opentofu:1.13.11-minimal@sha256:...
OPENTOFU_IMAGE := $(shell sed -nE 's/^FROM[[:space:]]+(ghcr\.io\/opentofu\/opentofu:[^[:space:]]+).*/\1/p' docker/code-checks/Dockerfile | head -1)

check-opentofu-version: ## Verify required_version matches the pinned OpenTofu image
	@version="$$(printf '%s\n' '$(OPENTOFU_IMAGE)' | sed -nE 's|^ghcr\.io/opentofu/opentofu:([^@-]+).*|\1|p')"
	if [ -z "$$version" ]; then
		echo "Error: could not parse ghcr.io/opentofu/opentofu version from docker/code-checks/Dockerfile" >&2
		exit 1
	fi
	major_minor="$$(printf '%s\n' "$$version" | cut -d. -f1,2)"
	expected="~> $${major_minor}.0"
	echo "Pinned OpenTofu version: $$version (expect required_version = \"$$expected\")"
	status=0
	for file in $$(find infrastructure -name '*.tf' -print | sort); do
		actual="$$(sed -nE 's/^[[:space:]]*required_version[[:space:]]*=[[:space:]]*\"([^\"]+)\".*/\1/p' "$$file" | head -1)"
		if [ -z "$$actual" ]; then
			continue
		fi
		if [ "$$actual" != "$$expected" ]; then
			echo "Error: $$file has required_version = \"$$actual\" (expected \"$$expected\")" >&2
			status=1
		fi
	done
	if [ "$$status" -ne 0 ]; then
		exit "$$status"
	fi
	echo "All OpenTofu required_version constraints match $$expected"
