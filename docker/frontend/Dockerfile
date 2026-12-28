FROM node:26.15.1-alpine3.24@sha256:dd6f241b9c59c6b93629e3b597f4581a834bce342b9834a68cd6cb264abe113f AS base

# Install the pnpm version pinned in package.json (Node 26 images no longer bundle corepack).
# pnpm's own install.js links its native binary; --ignore-scripts skips it, so it is run explicitly.
RUN --mount=type=bind,source=package.json,target=/tmp/package.json \
    npm install -g --ignore-scripts \
    "pnpm@$(node -p "require('/tmp/package.json').packageManager.split('@')[1].split('+')[0]")" && \
    node "$(npm root -g)/pnpm/install.js"

# Install dependencies and build the project.
FROM base AS builder
# Check https://github.com/nodejs/docker-node/tree/b4117f9333da4138b03a546ec926ef50a31506c3#nodealpine
# to understand why libc6-compat might be needed.
ENV APK_CACHE_DIR="/app/.cache/apk" \
    APK_SYMLINK_DIR="/etc/apk/cache" \
    FORCE_COLOR=1 \
    NPM_CONFIG_CACHE="/app/.npm" \
    PNPM_CONFIG_FETCH_RETRIES=5 \
    PNPM_CONFIG_FETCH_TIMEOUT=30000 \
    PNPM_HOME="/pnpm"

ARG ENV_FILE=.env
ARG NEXT_PUBLIC_E2E_BACKEND_BASE_URL

ENV PATH="$PNPM_HOME:$PATH" \
    NEXT_PUBLIC_E2E_BACKEND_BASE_URL=${NEXT_PUBLIC_E2E_BACKEND_BASE_URL}

RUN mkdir -p ${APK_CACHE_DIR} && \
    ln -fns ${APK_CACHE_DIR} ${APK_SYMLINK_DIR}

RUN --mount=type=cache,target=${APK_CACHE_DIR} \
    apk --no-cache update && \
    apk --no-cache add "libc6-compat>=1.1.0-r4"

WORKDIR /app

COPY --chmod=444 package.json pnpm-lock.yaml pnpm-workspace.yaml ./

RUN --mount=type=cache,id=pnpm,target=/pnpm/store \
    pnpm install --frozen-lockfile

COPY --chmod=444 next.config.ts postcss.config.js tailwind.config.mjs tsconfig.json ./
COPY --chmod=444 ${ENV_FILE} ./.env
COPY --chmod=555 public public
COPY --chmod=555 src src

ARG FORCE_STANDALONE
ENV FORCE_STANDALONE=$FORCE_STANDALONE

# Next.js collects completely anonymous telemetry data about general usage.
# Learn more here: https://nextjs.org/telemetry
ENV NEXT_TELEMETRY_DISABLED=1
RUN --mount=type=secret,id=RELEASE_VERSION \
    --mount=type=secret,id=SENTRY_AUTH_TOKEN \
    NEXT_SENTRY_AUTH_TOKEN="$(cat /run/secrets/SENTRY_AUTH_TOKEN 2>/dev/null || true)" && \
    export NEXT_SENTRY_AUTH_TOKEN && \
    RELEASE_VERSION="$(cat /run/secrets/RELEASE_VERSION 2>/dev/null || true)" && \
    export RELEASE_VERSION && \
    pnpm run build

# Production image: Alpine OS + Node binary only (no npm/pnpm).
FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf AS runner

ENV NEXT_TELEMETRY_DISABLED=1
ENV NODE_ENV=production

# libstdc++ and libatomic (amd64 only) are required by the Node binary (ldd);
# busybox wget/shell cover ECS health checks.
# Package floors clear Alpine 3.24 fixes for CVE-2026-140044 and the OpenSSL 3.5.9 advisories.
RUN apk --no-cache upgrade && \
    apk --no-cache add \
        "busybox-binsh>=1.37.0-r35" \
        "busybox>=1.37.0-r35" \
        "libatomic>=15.2.0-r5" \
        "libcrypto3>=3.5.9-r2" \
        "libssl3>=3.5.9-r2" \
        "libstdc++>=15.2.0-r5" \
        "ssl_client>=1.37.0-r35" && \
    addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 -G nodejs nextjs && \
    rm -rf /var/cache/apk/* /var/tmp/* /tmp/*

COPY --from=base --chmod=555 /usr/local/bin/node /usr/local/bin/node

WORKDIR /app

# Copying files with root as owner, so that executing user cannot change the container.
COPY --from=builder --chown=root:root --chmod=555 /app/public public

# Automatically leverage output traces to reduce image size
# https://nextjs.org/docs/pages/api-reference/config/next-config-js/output
COPY --from=builder --chown=root:root --chmod=555  /app/.next/standalone .

# Create cache directory and assign ownership to nextjs user with write permission, so that cache can be stored.
RUN mkdir -p /app/.next/cache && chown -R nextjs:nodejs /app/.next/cache && chmod -R 755 /app/.next/cache && rm .env
COPY --from=builder --chown=root:root --chmod=555 /app/.next/static .next/static

USER nextjs

EXPOSE 3000

ENV HOSTNAME="0.0.0.0"
ENV PORT=3000

# server.js is created by next build from the standalone output
# https://nextjs.org/docs/pages/api-reference/config/next-config-js/output
CMD ["node", "server.js"]
