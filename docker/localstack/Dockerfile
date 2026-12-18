FROM localstack/localstack:2026.11.0@sha256:4442ad61e208b475a95b70d5fdd0f15e2dda83c3fc33d60f85521702180b11f6

# The upstream image does not include curl. The compose health check calls it.
RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends curl=8.14.1-2+deb13u7 && \
    rm -rf /var/lib/apt/lists/*
