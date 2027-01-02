FROM localstack/localstack:2026.11.3@sha256:e6b9e018ef4198d00bb9e49cdf53a9caa407fd9d0a584bb7bc54fb73a8d21698

# The upstream image does not include curl. The compose health check calls it.
RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends curl=8.14.1-2+deb13u7 && \
    rm -rf /var/lib/apt/lists/*
