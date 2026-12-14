# The OpenCode free-models sidecar: a pinned, official `opencode serve` and
# nothing else. It is the client the free-tier models require (Zen serves them
# only to OpenCode), so this image deliberately contains the real thing rather
# than a reimplementation of its requests. See llm/opencode_free.py.
#
# Version and checksum are pinned together: the tarball is the v2.5.1 linux-x64
# release asset from anomalyco/opencode, verified against the release's own
# SHA256SUMS. Bump both lines together, then re-run the Phase-0 spike shapes
# (docs/OPENCODE_FREE_PROVIDER_PLAN.md) before shipping.

FROM debian:bookworm-slim AS fetch
ARG OPENCODE_VERSION=2.5.1
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL -o /tmp/opencode-linux-x64.tar.gz \
        "https://github.com/anomalyco/opencode/releases/download/v${OPENCODE_VERSION}/opencode-linux-x64.tar.gz" \
    && curl -fsSL -o /tmp/SHA256SUMS \
        "https://github.com/anomalyco/opencode/releases/download/v${OPENCODE_VERSION}/SHA256SUMS" \
    && grep "opencode-linux-x64.tar.gz" /tmp/SHA256SUMS | (cd /tmp && sha256sum -c -) \
    && mkdir -p /out && tar -xzf /tmp/opencode-linux-x64.tar.gz -C /out

FROM debian:bookworm-slim
# libstdc++6 for the bun-compiled binary; ca-certificates for the inference
# endpoints; curl only for the healthcheck below.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=fetch /out/opencode /usr/local/bin/opencode
RUN opencode --version

# Sessions live in these volumes (compose): /data is HOME (config + session
# store), /workspace is the empty directory sessions are created in. The
# server runs as root inside its own container on an internal network; the
# backend's handler denies the agent every tool by ruleset, so the workspace
# is belt-and-braces, not the boundary.
ENV HOME=/data
RUN mkdir -p /data /workspace

EXPOSE 4096

# Basic auth is the server's own: OPENCODE_SERVER_PASSWORD from the env, user
# `opencode`. Unset, the server generates a password and prints it to its log
# — which the backend cannot know — so compose always sets it.
HEALTHCHECK --interval=15s --timeout=5s --retries=5 --start-period=20s \
    CMD curl -fsS -u "opencode:${OPENCODE_SERVER_PASSWORD:-}" \
        http://127.0.0.1:4096/api/info >/dev/null || exit 1

ENTRYPOINT ["opencode", "serve", "--hostname", "0.0.0.0", "--port", "4096"]
