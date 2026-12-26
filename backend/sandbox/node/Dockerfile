# Hardened Node.js 22 LTS coding sandbox image (JavaScript & TypeScript)
# Base image pinned by immutable OCI manifest digest (linux/amd64 digest: sha256:01393fe5a51489b63da0ab51aa8e0a7ff9990132917cf20cfc3d46f5e36c0e48)
FROM node:22.14.0-alpine@sha256:9bef0ef1e268f60627da9ba7d7605e8831d5b56ad07487d24d1aa386336d1944

LABEL org.opencontainers.image.title="InterviewReady Node.js Sandbox" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.description="Non-root minimal Node.js (JS/TS) execution sandbox"

ENV HOME=/tmp \
    NODE_ENV=production

# Remove package managers (npm/npx/corepack/yarn) to reduce attack surface while preserving node runtime
RUN rm -rf /usr/local/lib/node_modules/npm \
           /usr/local/bin/npm \
           /usr/local/bin/npx \
           /usr/local/bin/corepack \
           /opt/yarn* \
           /usr/local/bin/yarn \
           /usr/local/bin/yarnpkg \
    && addgroup -g 10001 -S sandbox \
    && adduser -u 10001 -S -G sandbox -H -h /tmp -s /sbin/nologin sandbox \
    && mkdir -p /workspace \
    && chown 10001:10001 /workspace \
    && chmod 0555 /workspace

USER 10001:10001
WORKDIR /workspace

CMD ["node", "--version"]
