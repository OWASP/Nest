FROM localstack/localstack:2026.11.2@sha256:6d30142d1c8ed9af2dd91f37f6fff21fda8bbd53919483026bb955c084509d20

# The upstream image does not include curl. The compose health check calls it.
RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends curl=8.14.1-2+deb13u7 && \
    rm -rf /var/lib/apt/lists/*
