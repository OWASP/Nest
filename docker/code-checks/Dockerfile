# Keep ghcr.io/opentofu/opentofu digest in sync with docker/infrastructure/Dockerfile.tests.
FROM ghcr.io/opentofu/opentofu:1.13.13-minimal@sha256:2cacb6e552b6f985af5bd6f8b47f7ac23c4454c04c1d738f87f2477b7d9ee7dd AS opentofu
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM ghcr.io/terraform-linters/tflint:v0.66.0@sha256:65b9944a9274c4989492c1d79998c2801664bf8a55fddb4bd3a9e6d73a006ddc AS tflint
FROM node:26.15.1-alpine3.24@sha256:dd6f241b9c59c6b93629e3b597f4581a834bce342b9834a68cd6cb264abe113f AS node

# Install the pnpm version pinned in package.json (Node 26 images no longer bundle corepack).
# pnpm's own install.js links its native binary; --ignore-scripts skips it, so it is run explicitly.
RUN --mount=type=bind,source=package.json,target=/tmp/package.json \
    npm install -g --ignore-scripts \
    "pnpm@$(node -p "require('/tmp/package.json').packageManager.split('@')[1].split('+')[0]")" && \
    node "$(npm root -g)/pnpm/install.js"

FROM node AS node-deps

ENV PNPM_HOME="/pnpm" \
    PATH="/pnpm:$PATH" \
    PNPM_CONFIG_FETCH_RETRIES=5 \
    PNPM_CONFIG_FETCH_TIMEOUT=30000

WORKDIR /opt/code-checks
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm-code-checks-root,target=/pnpm/store \
    pnpm install --frozen-lockfile --ignore-scripts

WORKDIR /opt/code-checks/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm-code-checks-frontend,target=/pnpm/store \
    pnpm install --frozen-lockfile --ignore-scripts

WORKDIR /opt/code-checks/cspell
COPY cspell/package.json cspell/pnpm-lock.yaml cspell/pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm-code-checks-cspell,target=/pnpm/store \
    pnpm install --frozen-lockfile --ignore-scripts

WORKDIR /opt/code-checks/e2e
COPY e2e/package.json e2e/pnpm-lock.yaml e2e/pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm-code-checks-e2e,target=/pnpm/store \
    pnpm install --frozen-lockfile --ignore-scripts

FROM node AS code-checks

ENV FORCE_COLOR=1 \
    PATH="/opt/dependency-audit/bin:/opt/pre-commit/bin:/nest/node_modules/.bin:/nest/cspell/node_modules/.bin:/usr/local/bin:$PATH" \
    PIP_CACHE_DIR="/tmp/pip-cache" \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PNPM_HOME="/pnpm" \
    POETRY_CACHE_DIR="/tmp/poetry-cache" \
    PRE_COMMIT_HOME="/tmp/pre-commit" \
    PYTHONUNBUFFERED=1 \
    TF_PLUGIN_CACHE_DIR="/tmp/terraform-plugin-cache" \
    TFLINT_PLUGIN_DIR="/tmp/tflint/plugins" \
    UV_PYTHON_INSTALL_DIR="/usr/local"

RUN apk --no-cache upgrade && \
    apk --no-cache add \
        bash \
        docker-cli \
        git \
        libffi \
        libgcc \
        libstdc++ \
        sqlite-libs && \
    mkdir -p \
        "${PIP_CACHE_DIR}" \
        "${POETRY_CACHE_DIR}" \
        "${PRE_COMMIT_HOME}" \
        "${TF_PLUGIN_CACHE_DIR}" \
        "${TFLINT_PLUGIN_DIR}" \
        /nest/frontend \
        /nest/cspell \
        /nest/e2e

COPY --from=uv /uv /usr/local/bin/uv
RUN --mount=type=cache,target=/root/.cache/uv \
    uv python install 3.13 && \
    uv venv /opt/dependency-audit --python 3.13 --seed && \
    uv venv /opt/pre-commit --python 3.13

COPY --from=node-deps /opt/code-checks/node_modules /nest/node_modules
COPY --from=node-deps /opt/code-checks/frontend/node_modules /nest/frontend/node_modules
COPY --from=node-deps /opt/code-checks/cspell/node_modules /nest/cspell/node_modules
COPY --from=node-deps /opt/code-checks/e2e/node_modules /nest/e2e/node_modules
COPY --from=opentofu --chmod=555 /usr/local/bin/tofu /usr/local/bin/tofu
COPY --from=tflint --chmod=555 /usr/local/bin/tflint /usr/local/bin/tflint

COPY --chmod=444 backend/requirements/build.txt /tmp/build.txt
COPY --chmod=444 tools/requirements/pre-commit.txt /tmp/pre-commit.txt
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=cache,target=/root/.cache/pip \
    uv pip install --python /opt/pre-commit --require-hashes --requirement /tmp/pre-commit.txt && \
    /opt/dependency-audit/bin/pip install --only-binary :all: --require-hashes --requirement /tmp/build.txt && \
    rm -f /tmp/pre-commit.txt /tmp/build.txt /usr/local/bin/uv

COPY --chmod=555 docker/code-checks/entrypoint.sh /entrypoint.sh

WORKDIR /nest

# Reason: This is a dev-tool linter, not a production service. Root access is required for IO operations.
# nosemgrep: dockerfile.security.missing-user-entrypoint.missing-user-entrypoint
ENTRYPOINT ["/entrypoint.sh"]
