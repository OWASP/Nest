ARG OWASP_GID=1000
ARG OWASP_UID=1000

# Keep ghcr.io/opentofu/opentofu digest in sync with docker/code-checks/Dockerfile.
FROM ghcr.io/opentofu/opentofu:1.13.13-minimal@sha256:2cacb6e552b6f985af5bd6f8b47f7ac23c4454c04c1d738f87f2477b7d9ee7dd AS opentofu
FROM python:3.13.18-alpine3.24@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e AS builder

ARG OWASP_GID
ARG OWASP_UID

ENV APK_CACHE_DIR="/home/owasp/.cache/apk-infrastructure" \
    APK_SYMLINK_DIR="/etc/apk/cache" \
    OWASP_GID=${OWASP_GID} \
    OWASP_UID=${OWASP_UID} \
    PIP_CACHE_DIR="/home/owasp/.cache/pip" \
    POETRY_CACHE_DIR="/home/owasp/.cache/pypoetry" \
    PYTHONUNBUFFERED=1

RUN mkdir -p ${APK_CACHE_DIR} ${POETRY_CACHE_DIR} && \
    ln -fns ${APK_CACHE_DIR} ${APK_SYMLINK_DIR}

RUN --mount=type=cache,target=${APK_CACHE_DIR} \
    apk --no-cache update && \
    apk --no-cache upgrade && \
    addgroup -S -g ${OWASP_GID} owasp && \
    adduser -S -h /home/owasp -u ${OWASP_UID} -G owasp owasp && \
    chown -R owasp:owasp /home/owasp

COPY --chmod=444 --chown=root:root backend/requirements/build.txt /tmp/
RUN --mount=type=cache,target=${PIP_CACHE_DIR} \
    python -m pip install --only-binary :all: --require-hashes --requirement /tmp/build.txt

RUN mkdir -p /home/owasp/infrastructure && \
    chown -R owasp:owasp /home/owasp/infrastructure
WORKDIR /home/owasp/infrastructure
USER owasp

COPY --chmod=444 --chown=owasp:owasp infrastructure/poetry.lock infrastructure/poetry.toml infrastructure/pyproject.toml ./
RUN --mount=type=cache,target=${POETRY_CACHE_DIR},uid=${OWASP_UID},gid=${OWASP_GID} \
    poetry install --no-root --verbose --with test

FROM python:3.13.18-alpine3.24@sha256:9ef1a599f863231c3d91e941389bfdc4a2d6070557243d54df1a4e57015b960e

ARG OWASP_GID
ARG OWASP_UID

RUN apk --no-cache add docker-cli docker-cli-buildx && \
    addgroup -S -g ${OWASP_GID} owasp && \
    adduser -S -h /home/owasp -u ${OWASP_UID} -G owasp owasp && \
    mkdir -p \
      /home/owasp/.cache/pycache \
      /home/owasp/.terraform.d/plugin-cache \
      /home/owasp/infrastructure/bootstrap \
      /home/owasp/infrastructure/live \
      /home/owasp/infrastructure/modules \
      /home/owasp/infrastructure/scripts \
      /home/owasp/infrastructure/state \
      /home/owasp/infrastructure/tests && \
    chown -R owasp:owasp /home/owasp

ENV FORCE_COLOR=1 \
    PATH="/home/owasp/infrastructure/.venv/bin:/usr/local/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPYCACHEPREFIX=/home/owasp/.cache/pycache \
    PYTHONUNBUFFERED=1 \
    TF_PLUGIN_CACHE_DIR="/home/owasp/.terraform.d/plugin-cache"

WORKDIR /home/owasp
USER owasp

COPY --from=opentofu --chmod=555 --chown=root:root /usr/local/bin/tofu /usr/local/bin/tofu
COPY --from=builder --chown=owasp:owasp /home/owasp /home/owasp

# Infrastructure sources are copied (not mounted) so OpenTofu can write .terraform/
# and LocalStack override files inside the container without polluting the host.
# A read-only mount would fail those writes and a read-write mount would leak them
# to the host. Copying keeps writes scoped to the container lifetime.
COPY --chown=owasp:owasp infrastructure/bootstrap /home/owasp/infrastructure/bootstrap
COPY --chown=owasp:owasp infrastructure/live      /home/owasp/infrastructure/live
COPY --chown=owasp:owasp infrastructure/modules   /home/owasp/infrastructure/modules
COPY --chown=owasp:owasp infrastructure/scripts   /home/owasp/infrastructure/scripts
COPY --chown=owasp:owasp infrastructure/state     /home/owasp/infrastructure/state
COPY --chown=owasp:owasp infrastructure/tests     /home/owasp/infrastructure/tests

WORKDIR /home/owasp/infrastructure
