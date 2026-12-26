"""
Pure execution-engine and resource-policy selection for the Coding Assessment module.

This module intentionally contains ONLY policy and configuration resolution logic
with zero subprocess or container execution side effects.
"""

from dataclasses import dataclass
from typing import Dict, Any, Literal, Optional

from app.core.config import Settings, settings as default_settings

SUPPORTED_EXECUTION_LANGUAGES = frozenset({
    "python",
    "javascript",
    "typescript",
    "java",
    "cpp",
})

UNSUPPORTED_LANGUAGES = frozenset({
    "rust",
})

VALID_EXECUTION_ENGINES = frozenset({"auto", "docker", "host"})

EngineType = Literal["docker", "host"]


class ExecutionPolicyError(Exception):
    """Raised when coding execution cannot proceed under active security/environment policy."""

    def __init__(self, detail: str, status_code: int = 503):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


@dataclass(frozen=True)
class ExecutionPolicyDecision:
    """Resolved execution target and audit metadata for a coding submission or sample run."""

    engine: EngineType
    language: str
    fallback_used: bool
    reason: str


def normalize_execution_language(language: str) -> str:
    """Normalize incoming language identifier to canonical lowercase form."""
    clean = (language or "").strip().lower()
    if clean == "c++":
        return "cpp"
    return clean


def validate_supported_language(language: str) -> str:
    """
    Validate that the requested language is actively supported for execution.

    Unsupported languages (such as Rust) are explicitly rejected with HTTP 400
    before reaching either execution engine.
    """
    lang = normalize_execution_language(language)
    supported_list = ", ".join(sorted(SUPPORTED_EXECUTION_LANGUAGES))

    if lang in UNSUPPORTED_LANGUAGES:
        raise ExecutionPolicyError(
            detail=(
                f"Language '{lang}' is not currently supported for execution. "
                f"Supported languages: {supported_list}."
            ),
            status_code=400,
        )

    if lang not in SUPPORTED_EXECUTION_LANGUAGES:
        raise ExecutionPolicyError(
            detail=(
                f"Language '{language}' is not supported. "
                f"Supported languages: {supported_list}."
            ),
            status_code=400,
        )

    return lang


def resolve_coding_execution_engine(
    language: str,
    docker_available: bool,
    app_settings: Optional[Settings] = None,
) -> ExecutionPolicyDecision:
    """
    Determine the permitted execution engine strictly from environment and policy configuration.

    Policy rules:
    1. Unsupported languages are rejected immediately (never routed to Docker or Host).
    2. Non-development environments (staging, production, etc.) strictly require Docker
       and fail closed with HTTP 503 if Docker is unavailable, regardless of engine/fallback flags.
    3. Development with CODING_EXECUTION_ENGINE='docker' fails closed (HTTP 503) if Docker is down.
    4. Development with CODING_EXECUTION_ENGINE='host' explicitly selects host execution.
    5. Development with CODING_EXECUTION_ENGINE='auto' prefers Docker and falls back to host
       ONLY when ALLOW_HOST_CODE_EXECUTION_FALLBACK=True; otherwise fails closed (HTTP 503).
    """
    cfg = app_settings or default_settings

    # Rule 1: Language check precedes engine selection so unsupported languages never run anywhere.
    lang = validate_supported_language(language)

    configured_engine = (cfg.CODING_EXECUTION_ENGINE or "auto").strip().lower()
    if configured_engine not in VALID_EXECUTION_ENGINES:
        raise ExecutionPolicyError(
            detail=f"Invalid execution engine configuration '{cfg.CODING_EXECUTION_ENGINE}'.",
            status_code=500,
        )

    # Rule 2: Staging / Production strictly require Docker isolation.
    if not cfg.is_development():
        if not docker_available:
            raise ExecutionPolicyError(
                detail=(
                    "Coding execution sandbox is currently unavailable. "
                    "Docker container isolation is mandatory in this environment."
                ),
                status_code=503,
            )
        return ExecutionPolicyDecision(
            engine="docker",
            language=lang,
            fallback_used=False,
            reason=f"Non-development environment ('{cfg.ENVIRONMENT}') enforces Docker isolation.",
        )

    # Rules 3-5: Controlled local development policy.
    if configured_engine == "docker":
        if not docker_available:
            raise ExecutionPolicyError(
                detail=(
                    "CODING_EXECUTION_ENGINE is set to 'docker', "
                    "but the Docker daemon or required sandbox image is unavailable."
                ),
                status_code=503,
            )
        return ExecutionPolicyDecision(
            engine="docker",
            language=lang,
            fallback_used=False,
            reason="Docker execution explicitly configured in development.",
        )

    if configured_engine == "host":
        return ExecutionPolicyDecision(
            engine="host",
            language=lang,
            fallback_used=False,
            reason="Host subprocess execution explicitly configured in local development.",
        )

    # Development auto mode
    if docker_available:
        return ExecutionPolicyDecision(
            engine="docker",
            language=lang,
            fallback_used=False,
            reason="Docker available in development auto mode.",
        )

    if cfg.ALLOW_HOST_CODE_EXECUTION_FALLBACK:
        return ExecutionPolicyDecision(
            engine="host",
            language=lang,
            fallback_used=True,
            reason="Docker unavailable in development auto mode; explicit host fallback enabled.",
        )

    raise ExecutionPolicyError(
        detail=(
            "Docker sandbox is unavailable and ALLOW_HOST_CODE_EXECUTION_FALLBACK is disabled. "
            "Start Docker Desktop or enable explicit development fallback in .env."
        ),
        status_code=503,
    )


def get_docker_resource_profile(
    language: str,
    app_settings: Optional[Settings] = None,
) -> Dict[str, Any]:
    """
    Resolve version-pinned Docker image and container resource caps for a supported language.
    """
    cfg = app_settings or default_settings
    lang = validate_supported_language(language)

    image_map = {
        "python": cfg.DOCKER_PYTHON_IMAGE,
        "javascript": cfg.DOCKER_NODE_IMAGE,
        "typescript": cfg.DOCKER_NODE_IMAGE,
        "java": cfg.DOCKER_JAVA_IMAGE,
        "cpp": cfg.DOCKER_CPP_IMAGE,
    }

    is_java = lang == "java"
    return {
        "language": lang,
        "image": image_map[lang],
        "memory_mb": cfg.DOCKER_JAVA_MEMORY_MB if is_java else cfg.DOCKER_DEFAULT_MEMORY_MB,
        "pids_limit": cfg.DOCKER_JAVA_PIDS_LIMIT if is_java else cfg.DOCKER_DEFAULT_PIDS_LIMIT,
        "cpu_limit": cfg.DOCKER_CPU_LIMIT,
        "max_output_bytes": cfg.CODING_MAX_OUTPUT_BYTES,
        "boot_overhead_sec": cfg.DOCKER_CONTAINER_BOOT_OVERHEAD_SEC,
    }
