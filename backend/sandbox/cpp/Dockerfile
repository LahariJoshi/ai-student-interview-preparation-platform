# Hardened GCC C++ coding sandbox image (Debian Bookworm + glibc + <bits/stdc++.h>)
# Base image pinned by immutable OCI manifest digest (linux/amd64 digest: sha256:311f7a192fd9a92b165a86b32fa3aae9005b11849bfb1db2d4fd784559ee464f)
FROM debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e

LABEL org.opencontainers.image.title="InterviewReady C++ Sandbox" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.description="Non-root GCC C++ compilation and execution sandbox"

ENV HOME=/tmp \
    TMPDIR=/tmp

# Pin exact g++ package version from Debian Bookworm repository for reproducibility
RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends "g++=4:12.2.0-3" \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/* \
    && groupadd --gid 10001 sandbox \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /tmp --shell /usr/sbin/nologin sandbox \
    && mkdir -p /workspace \
    && chown 10001:10001 /workspace \
    && chmod 0555 /workspace

USER 10001:10001
WORKDIR /workspace

CMD ["g++", "--version"]
