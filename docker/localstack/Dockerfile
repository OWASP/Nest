FROM localstack/localstack:2026.10.7@sha256:96102ee38f6b84792711c86f5244f8f438277ff090cf7eb75deba82513f94aa8

# The upstream image does not include curl. The compose health check calls it.
RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends curl=8.14.1-2+deb13u7 && \
    rm -rf /var/lib/apt/lists/*
