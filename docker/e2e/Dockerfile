FROM mcr.microsoft.com/playwright:v1.66.1-jammy@sha256:5998689d6e9096a1dcf8340e960a35fe4369b933bc0746d0e1ec83348e084673

ENV FORCE_COLOR=1 \
    NPM_CONFIG_CACHE="/app/.npm" \
    PNPM_HOME="/pnpm"

ENV NODE_PATH=/app/e2e/node_modules \
    PATH="$PNPM_HOME:$PATH" \
    PNPM_CONFIG_FETCH_RETRIES=5 \
    PNPM_CONFIG_FETCH_TIMEOUT=30000

WORKDIR /app/e2e

# Install the pnpm version pinned in package.json (Playwright 1.65+ ships Node 26, which no longer bundles corepack).
# pnpm's own install.js links its native binary; --ignore-scripts skips it, so it is run explicitly.
RUN --mount=type=bind,source=e2e/package.json,target=/tmp/package.json \
    npm install -g --ignore-scripts \
    "pnpm@$(node -p "require('/tmp/package.json').packageManager.split('@')[1].split('+')[0]")" && \
    node "$(npm root -g)/pnpm/install.js"

COPY e2e/package.json e2e/pnpm-lock.yaml e2e/pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm,target=/pnpm/store \
    pnpm install --frozen-lockfile

COPY e2e/ ./
COPY frontend/__tests__/mockData /app/frontend/__tests__/mockData
COPY frontend/src/utils /app/frontend/src/utils

EXPOSE 3800
