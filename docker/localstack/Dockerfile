FROM localstack/localstack:2026.11.2@sha256:6d30142d1c8ed9af2dd91f37f6fff21fda8bbd53919483026bb955c084509d20

# LocalStack installs these dependencies at runtime.
# Install them now to speed up deployment.
RUN . /opt/code/localstack/.venv/bin/activate && \
    python -m localstack.cli.lpm install redis && \
    python -m localstack.cli.lpm install postgres --version 16 && \
    # Clear the LPM download cache to prevent large dangling volumes.
    # Every container created from this image copies the cache into a fresh anonymous volume.
    rm -rf /var/lib/localstack/cache && \
    chown -R localstack:localstack /usr/lib/localstack && \
    chmod -R 755 /usr/lib/localstack
