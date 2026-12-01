# Hardened OpenJDK 17 LTS coding sandbox image (Java compiler + runtime)
# Base image pinned by immutable OCI manifest digest (linux/amd64 digest: sha256:9d8e2d4ff09a8b2beaa423b51814a3779469a5322208bfe6b6c4e86414576153)
FROM eclipse-temurin:17.0.14_7-jdk-alpine@sha256:b16e661d76d3af0d226d0585063dbcafe7fb8a4ef31cfcaaec71d39c41269420

LABEL org.opencontainers.image.title="InterviewReady Java Sandbox" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.description="Non-root minimal OpenJDK 17 compilation and execution sandbox"

ENV HOME=/tmp

RUN addgroup -g 10001 -S sandbox \
    && adduser -u 10001 -S -G sandbox -H -h /tmp -s /sbin/nologin sandbox \
    && mkdir -p /workspace \
    && chown 10001:10001 /workspace \
    && chmod 0555 /workspace

USER 10001:10001
WORKDIR /workspace

CMD ["java", "-version"]
