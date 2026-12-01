# Hardened Python 3.12 coding sandbox image
# Base image pinned by immutable OCI manifest digest (linux/amd64 digest: sha256:32432ed74044491491c7bd9e11f78d25f7053218ca39af3d5bb038280610086b)
FROM python:3.12.9-slim-bookworm@sha256:48a11b7ba705fd53bf15248d1f94d36c39549903c5d59edcfa2f3f84126e7b44

LABEL org.opencontainers.image.title="InterviewReady Python Sandbox" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.description="Non-root minimal Python execution sandbox"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

RUN groupadd --gid 10001 sandbox \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /tmp --shell /usr/sbin/nologin sandbox \
    && mkdir -p /workspace \
    && chown 10001:10001 /workspace \
    && chmod 0555 /workspace

USER 10001:10001
WORKDIR /workspace

CMD ["python3", "--version"]
