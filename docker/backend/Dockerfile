ARG OWASP_GID=1000
ARG OWASP_UID=1000

# Shared builder setup for Production/Staging (builder-backend) and video (builder-video) images.
FROM python:3.13.18-alpine3.23@sha256:bf88c40985006a79ca25458159a4da1dffc457f9ae234e948b2d6df56ca5ebd2 AS builder-base

ARG OWASP_GID
ARG OWASP_UID

ENV APK_CACHE_DIR="/home/owasp/.cache/apk" \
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

COPY --chmod=444 --chown=root:root requirements/build.txt /tmp/
RUN --mount=type=cache,target=${PIP_CACHE_DIR} \
    python -m pip install --only-binary :all: --require-hashes --requirement /tmp/build.txt

WORKDIR /home/owasp

USER owasp

COPY --chmod=444 --chown=root:root poetry.lock poetry.toml pyproject.toml ./

# Production/Staging backend image (Poetry main dependency group only).
FROM builder-base AS builder-backend

ARG OWASP_GID
ARG OWASP_UID

RUN --mount=type=cache,target=${POETRY_CACHE_DIR},uid=${OWASP_UID},gid=${OWASP_GID} \
    poetry install --no-root --verbose --only main

# Less likely to cause cache invalidation items go first.
COPY entrypoint.sh makefile manage.py ./
COPY make make
COPY scripts scripts
COPY templates templates
COPY static static
COPY src src

# Required to run make targets.
RUN ln -s . backend

RUN find /home/owasp/.venv -depth -type d -name __pycache__ -exec rm -rf {} + && \
    find /home/owasp/.venv -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete && \
    (find /home/owasp/.venv -depth -type d -name tests -exec rm -rf {} + 2>/dev/null || true) && \
    rm -rf /home/owasp/.venv/lib/python*/site-packages/pip \
           /home/owasp/.venv/lib/python*/site-packages/pip-*.dist-info \
           /home/owasp/.venv/bin/pip*

# Runtime for Production/Staging backend.
FROM python:3.13.18-alpine3.23@sha256:bf88c40985006a79ca25458159a4da1dffc457f9ae234e948b2d6df56ca5ebd2 AS backend

ARG OWASP_GID
ARG OWASP_UID

# Package floors clear Alpine 3.23 fixes for CVE-2026-140044 and the OpenSSL 3.5.10 advisories.
RUN apk --no-cache update && \
    apk --no-cache upgrade && \
    apk --no-cache add \
        "busybox>=1.37.0-r31" \
        "busybox-binsh>=1.37.0-r31" \
        "ssl_client>=1.37.0-r31" \
        "libcrypto3>=3.5.10-r0" \
        "libssl3>=3.5.10-r0" \
        "make>=4.4.1-r3" \
        "postgresql16-client>=16.16-r0" && \
    rm -rf /usr/local/lib/python*/site-packages/pip \
           /usr/local/lib/python*/site-packages/pip-*.dist-info \
           /usr/local/bin/pip* \
           /var/cache/apk/* /var/tmp/* /tmp/* && \
    addgroup -S -g ${OWASP_GID} owasp && \
    adduser -S -h /home/owasp -u ${OWASP_UID} -G owasp owasp

ENV FORCE_COLOR=1 \
    PATH="/home/owasp/.venv/bin:$PATH" \
    PYTHONPATH="/home/owasp/src" \
    PYTHONUNBUFFERED=1

WORKDIR /home/owasp

COPY --from=builder-backend --chmod=555 --chown=root:root /home/owasp /home/owasp
RUN rm -rf /home/owasp/.cache && \
    rm -rf /home/owasp/.local && \
    rm -rf /var/cache/apk/* /var/tmp/* /tmp/* && \
    chmod +x /home/owasp/entrypoint.sh

USER owasp

# Fixture verification is a developer/CI tool and is kept out of the runtime image.
FROM ghcr.io/sigstore/cosign/cosign:v3.1.4@sha256:0f06154836d2de34f887a5c273506d52ca43edaa1d9e53e6510fa78a48f69c2d AS cosign

FROM backend AS fixture-tools
COPY --from=cosign --chmod=555 /ko-app/cosign /usr/local/bin/cosign

# Optional video image for community snapshot video generation.
FROM builder-base AS builder-video

ARG OWASP_GID
ARG OWASP_UID

RUN --mount=type=cache,target=${POETRY_CACHE_DIR},uid=${OWASP_UID},gid=${OWASP_GID} \
    poetry install --no-root --verbose --only main --only video

COPY entrypoint.sh manage.py makefile ./
COPY make make
COPY scripts scripts
COPY src src
COPY templates templates
COPY static static

# Required to run make targets.
RUN ln -s . backend

RUN find /home/owasp/.venv -depth -type d -name __pycache__ -exec rm -rf {} + && \
    find /home/owasp/.venv -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete && \
    (find /home/owasp/.venv -depth -type d -name tests -exec rm -rf {} + 2>/dev/null || true) && \
    rm -rf /home/owasp/.venv/lib/python*/site-packages/pip \
           /home/owasp/.venv/lib/python*/site-packages/pip-*.dist-info \
           /home/owasp/.venv/bin/pip*

# Runtime for video generation: ffmpeg for encoding and WeasyPrint libs for slide rendering.
FROM python:3.13.18-alpine3.23@sha256:bf88c40985006a79ca25458159a4da1dffc457f9ae234e948b2d6df56ca5ebd2 AS video

ARG OWASP_GID
ARG OWASP_UID

# Package floors clear Alpine 3.23 fixes for CVE-2026-140044 and the OpenSSL 3.5.10 advisories.
RUN apk --no-cache update && \
    apk --no-cache upgrade && \
    apk --no-cache add \
        "busybox>=1.37.0-r31" \
        "busybox-binsh>=1.37.0-r31" \
        "ssl_client>=1.37.0-r31" \
        "ffmpeg>=8.0.1-r1" \
        "libcrypto3>=3.5.10-r0" \
        "libssl3>=3.5.10-r0" \
        "make>=4.4.1-r3" \
        "postgresql16-client>=16.16-r0" \
        # WeasyPrint dependencies: https://doc.courtbouillon.org/weasyprint/stable/first_steps.html
        "fontconfig>=2.17.1-r0" \
        "glib>=2.86.5-r0" \
        "harfbuzz>=12.2.0-r0" \
        "harfbuzz-subset>=12.2.0-r0" \
        "pango>=1.56.4-r0" \
        "ttf-freefont>=20120503-r4" && \
    rm -rf /usr/local/lib/python*/site-packages/pip \
           /usr/local/lib/python*/site-packages/pip-*.dist-info \
           /usr/local/bin/pip* \
           /var/cache/apk/* /var/tmp/* /tmp/* && \
    addgroup -S -g ${OWASP_GID} owasp && \
    adduser -S -h /home/owasp -u ${OWASP_UID} -G owasp owasp

ENV FORCE_COLOR=1 \
    PATH="/home/owasp/.venv/bin:$PATH" \
    PYTHONPATH="/home/owasp/src" \
    PYTHONUNBUFFERED=1

WORKDIR /home/owasp

COPY --from=builder-video --chmod=555 --chown=root:root /home/owasp /home/owasp
RUN rm -rf /home/owasp/.cache && \
    rm -rf /home/owasp/.local && \
    rm -rf /var/cache/apk/* /var/tmp/* /tmp/* && \
    chmod +x /home/owasp/entrypoint.sh

USER owasp
