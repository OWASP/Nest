# Playwright version pin helpers.
# The browsers baked into the docker/e2e/Dockerfile image only work with the
# matching @playwright/test release in e2e/package.json (keep those in sync).

.PHONY: check-playwright-version

check-playwright-version: ## Verify @playwright/test matches the pinned Playwright image
	@image_version="$$(sed -nE 's|^FROM[[:space:]]+mcr\.microsoft\.com/playwright:v([0-9]+\.[0-9]+\.[0-9]+).*|\1|p' docker/e2e/Dockerfile | head -1)"
	if [ -z "$$image_version" ]; then
		echo "Error: could not parse mcr.microsoft.com/playwright tag from docker/e2e/Dockerfile" >&2
		exit 1
	fi
	package_version="$$(sed -nE 's|^[[:space:]]*"@playwright/test":[[:space:]]*"([^"]+)".*|\1|p' e2e/package.json | head -1)"
	if [ -z "$$package_version" ]; then
		echo "Error: could not parse @playwright/test version from e2e/package.json" >&2
		exit 1
	fi
	if [ "$$package_version" != "$$image_version" ]; then
		echo "Error: e2e/package.json has @playwright/test $$package_version but docker/e2e/Dockerfile pins Playwright image v$$image_version" >&2
		exit 1
	fi
	echo "Playwright image and @playwright/test both pinned to $$image_version"
