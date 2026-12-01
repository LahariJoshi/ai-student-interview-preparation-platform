"""
Unit tests for coding sandbox configuration defaults and execution-engine policy rules.
Tests pure policy decisions without starting Docker containers or executing student code.
"""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.modules.coding.services.execution_policy import (
    SUPPORTED_EXECUTION_LANGUAGES,
    ExecutionPolicyError,
    get_docker_resource_profile,
    resolve_coding_execution_engine,
    validate_supported_language,
)


def make_settings(**overrides) -> Settings:
    """Create isolated Settings instances without reading workspace .env side effects."""
    return Settings(_env_file=None, **overrides)


def test_default_sandbox_configuration_is_fail_closed():
    """Verify safe defaults when environment variables are omitted."""
    cfg = make_settings()

    assert cfg.CODING_EXECUTION_ENGINE == "auto"
    assert cfg.ALLOW_HOST_CODE_EXECUTION_FALLBACK is False
    assert cfg.EXPOSE_HIDDEN_TEST_CASE_STATUS is False
    assert cfg.should_expose_hidden_test_status() is False

    assert cfg.DOCKER_PYTHON_IMAGE == "interviewready/sandbox-python:1.0.0"
    assert cfg.DOCKER_NODE_IMAGE == "interviewready/sandbox-node:1.0.0"
    assert cfg.DOCKER_JAVA_IMAGE == "interviewready/sandbox-java:1.0.0"
    assert cfg.DOCKER_CPP_IMAGE == "interviewready/sandbox-cpp:1.0.0"

    assert cfg.DOCKER_DEFAULT_MEMORY_MB == 128
    assert cfg.DOCKER_JAVA_MEMORY_MB == 256
    assert cfg.DOCKER_DEFAULT_PIDS_LIMIT == 32
    assert cfg.DOCKER_JAVA_PIDS_LIMIT == 128
    assert cfg.DOCKER_CPU_LIMIT == "0.5"
    assert cfg.CODING_MAX_OUTPUT_BYTES == 65536

    assert cfg.CODING_RATE_LIMIT_ENABLED is True
    assert cfg.CODING_RATE_LIMIT_WINDOW_SECONDS == 60
    assert cfg.CODING_SUBMISSION_RATE_LIMIT_MAX == 15
    assert cfg.CODING_RUN_RATE_LIMIT_MAX == 30


def test_invalid_execution_engine_setting_rejected():
    """Verify invalid CODING_EXECUTION_ENGINE raises validation error at startup."""
    with pytest.raises(ValidationError):
        make_settings(CODING_EXECUTION_ENGINE="kubernetes")


@pytest.mark.parametrize("env_name", ["production", "staging"])
def test_non_development_requires_docker_even_if_host_or_fallback_configured(env_name: str):
    """Production and staging must require Docker and ignore host/fallback overrides."""
    cfg_host = make_settings(
        ENVIRONMENT=env_name,
        CODING_EXECUTION_ENGINE="host",
        ALLOW_HOST_CODE_EXECUTION_FALLBACK=True,
        EXPOSE_HIDDEN_TEST_CASE_STATUS=True,
    )

    # Hidden test visibility is strictly forced False outside development
    assert cfg_host.should_expose_hidden_test_status() is False

    # When Docker is available -> always resolves to docker
    decision = resolve_coding_execution_engine("python", docker_available=True, app_settings=cfg_host)
    assert decision.engine == "docker"
    assert decision.fallback_used is False

    # When Docker is unavailable -> fails closed with 503 (never routes to host)
    with pytest.raises(ExecutionPolicyError) as exc_info:
        resolve_coding_execution_engine("python", docker_available=False, app_settings=cfg_host)
    assert exc_info.value.status_code == 503
    assert "mandatory" in exc_info.value.detail.lower()


def test_development_explicit_host_selection():
    """Development mode may explicitly select host execution."""
    cfg = make_settings(ENVIRONMENT="development", CODING_EXECUTION_ENGINE="host")

    decision = resolve_coding_execution_engine("javascript", docker_available=False, app_settings=cfg)
    assert decision.engine == "host"
    assert decision.fallback_used is False
    assert decision.language == "javascript"


def test_development_explicit_docker_fails_closed_when_unavailable():
    """Development with CODING_EXECUTION_ENGINE='docker' must fail closed if Docker is down."""
    cfg = make_settings(
        ENVIRONMENT="development",
        CODING_EXECUTION_ENGINE="docker",
        ALLOW_HOST_CODE_EXECUTION_FALLBACK=True,  # Even with fallback=True, explicit docker fails closed
    )

    decision = resolve_coding_execution_engine("typescript", docker_available=True, app_settings=cfg)
    assert decision.engine == "docker"
    assert decision.fallback_used is False

    with pytest.raises(ExecutionPolicyError) as exc_info:
        resolve_coding_execution_engine("typescript", docker_available=False, app_settings=cfg)
    assert exc_info.value.status_code == 503


def test_development_auto_mode_fallback_requires_explicit_opt_in():
    """Development auto mode uses Docker when available and falls back to host ONLY if opted in."""
    cfg_no_fallback = make_settings(
        ENVIRONMENT="development",
        CODING_EXECUTION_ENGINE="auto",
        ALLOW_HOST_CODE_EXECUTION_FALLBACK=False,
    )
    cfg_with_fallback = make_settings(
        ENVIRONMENT="development",
        CODING_EXECUTION_ENGINE="auto",
        ALLOW_HOST_CODE_EXECUTION_FALLBACK=True,
    )

    # Docker available -> uses Docker
    assert resolve_coding_execution_engine("java", docker_available=True, app_settings=cfg_no_fallback).engine == "docker"

    # Docker unavailable & fallback=False -> fails closed (503)
    with pytest.raises(ExecutionPolicyError) as exc_info:
        resolve_coding_execution_engine("java", docker_available=False, app_settings=cfg_no_fallback)
    assert exc_info.value.status_code == 503

    # Docker unavailable & fallback=True -> explicit host fallback
    fallback_decision = resolve_coding_execution_engine("java", docker_available=False, app_settings=cfg_with_fallback)
    assert fallback_decision.engine == "host"
    assert fallback_decision.fallback_used is True


@pytest.mark.parametrize("bad_lang", ["rust", "RUST", "ruby", "go", ""])
@pytest.mark.parametrize("env_name", ["development", "production"])
def test_unsupported_languages_never_routed_to_any_engine(bad_lang: str, env_name: str):
    """Unsupported languages (including Rust) must fail with HTTP 400 prior to engine routing."""
    cfg = make_settings(
        ENVIRONMENT=env_name,
        CODING_EXECUTION_ENGINE="host" if env_name == "development" else "docker",
        ALLOW_HOST_CODE_EXECUTION_FALLBACK=True,
    )

    for docker_state in (True, False):
        with pytest.raises(ExecutionPolicyError) as exc_info:
            resolve_coding_execution_engine(bad_lang, docker_available=docker_state, app_settings=cfg)
        assert exc_info.value.status_code == 400
        assert "not" in exc_info.value.detail.lower()


def test_supported_languages_and_resource_profiles():
    """Verify supported languages map to pinned Docker images and language-appropriate limits."""
    assert SUPPORTED_EXECUTION_LANGUAGES == {"python", "javascript", "typescript", "java", "cpp"}
    assert validate_supported_language("c++") == "cpp"

    cfg = make_settings()
    py_prof = get_docker_resource_profile("python", cfg)
    js_prof = get_docker_resource_profile("javascript", cfg)
    ts_prof = get_docker_resource_profile("typescript", cfg)
    java_prof = get_docker_resource_profile("java", cfg)
    cpp_prof = get_docker_resource_profile("cpp", cfg)

    assert py_prof["image"] == cfg.DOCKER_PYTHON_IMAGE
    assert js_prof["image"] == cfg.DOCKER_NODE_IMAGE
    assert ts_prof["image"] == cfg.DOCKER_NODE_IMAGE
    assert cpp_prof["image"] == cfg.DOCKER_CPP_IMAGE
    assert java_prof["image"] == cfg.DOCKER_JAVA_IMAGE

    assert java_prof["memory_mb"] == 256
    assert java_prof["pids_limit"] == 128
    assert py_prof["memory_mb"] == 128
    assert py_prof["pids_limit"] == 32


def test_hidden_test_exposure_policy_helper():
    """Verify hidden test status is exposed ONLY in development when explicitly opted in."""
    assert make_settings(ENVIRONMENT="development", EXPOSE_HIDDEN_TEST_CASE_STATUS=False).should_expose_hidden_test_status() is False
    assert make_settings(ENVIRONMENT="development", EXPOSE_HIDDEN_TEST_CASE_STATUS=True).should_expose_hidden_test_status() is True
    assert make_settings(ENVIRONMENT="staging", EXPOSE_HIDDEN_TEST_CASE_STATUS=True).should_expose_hidden_test_status() is False
    assert make_settings(ENVIRONMENT="production", EXPOSE_HIDDEN_TEST_CASE_STATUS=True).should_expose_hidden_test_status() is False


def test_development_explicit_host_mode_even_with_docker_available():
    """Development with CODING_EXECUTION_ENGINE='host' must select host even when Docker is running."""
    cfg = make_settings(ENVIRONMENT="development", CODING_EXECUTION_ENGINE="host")

    decision = resolve_coding_execution_engine("python", docker_available=True, app_settings=cfg)
    assert decision.engine == "host"
    assert decision.fallback_used is False
    assert decision.language == "python"


@pytest.mark.parametrize("lang_input", ["c++", "C++", " cpp "])
def test_cpp_normalization_and_end_to_end_engine_resolution(lang_input: str):
    """Verify c++ / cpp variants normalize cleanly and resolve identically across engines."""
    cfg_docker = make_settings(ENVIRONMENT="production", CODING_EXECUTION_ENGINE="docker")
    cfg_host = make_settings(ENVIRONMENT="development", CODING_EXECUTION_ENGINE="host")

    docker_decision = resolve_coding_execution_engine(lang_input, docker_available=True, app_settings=cfg_docker)
    assert docker_decision.engine == "docker"
    assert docker_decision.language == "cpp"
    assert docker_decision.fallback_used is False

    host_decision = resolve_coding_execution_engine(lang_input, docker_available=False, app_settings=cfg_host)
    assert host_decision.engine == "host"
    assert host_decision.language == "cpp"
    assert host_decision.fallback_used is False


@pytest.mark.parametrize("field_name,invalid_val", [
    ("DOCKER_DEFAULT_MEMORY_MB", 31),
    ("DOCKER_DEFAULT_MEMORY_MB", 2049),
    ("DOCKER_JAVA_MEMORY_MB", 63),
    ("DOCKER_JAVA_MEMORY_MB", 4097),
    ("DOCKER_DEFAULT_PIDS_LIMIT", 7),
    ("DOCKER_DEFAULT_PIDS_LIMIT", 513),
    ("DOCKER_JAVA_PIDS_LIMIT", 15),
    ("DOCKER_JAVA_PIDS_LIMIT", 1025),
    ("CODING_MAX_OUTPUT_BYTES", 1023),
    ("CODING_MAX_OUTPUT_BYTES", 1048577),
    ("CODING_SUBMISSION_RATE_LIMIT_MAX", 0),
    ("CODING_SUBMISSION_RATE_LIMIT_MAX", 1001),
])
def test_numeric_resource_and_rate_limit_bounds_rejected(field_name: str, invalid_val: int):
    """Reject out-of-bounds memory, PID, output-byte, and rate-limit configurations."""
    with pytest.raises(ValidationError):
        make_settings(**{field_name: invalid_val})


def test_numeric_resource_and_rate_limit_valid_boundaries():
    """Accept exact lower and upper boundary values for resource and rate-limit settings."""
    cfg_min = make_settings(
        DOCKER_DEFAULT_MEMORY_MB=32,
        DOCKER_JAVA_MEMORY_MB=64,
        DOCKER_DEFAULT_PIDS_LIMIT=8,
        DOCKER_JAVA_PIDS_LIMIT=16,
        CODING_MAX_OUTPUT_BYTES=1024,
        CODING_SUBMISSION_RATE_LIMIT_MAX=1,
    )
    assert cfg_min.DOCKER_DEFAULT_MEMORY_MB == 32
    assert cfg_min.DOCKER_JAVA_MEMORY_MB == 64
    assert cfg_min.DOCKER_JAVA_PIDS_LIMIT == 16
    assert cfg_min.CODING_MAX_OUTPUT_BYTES == 1024
    assert cfg_min.CODING_SUBMISSION_RATE_LIMIT_MAX == 1

    cfg_max = make_settings(
        DOCKER_DEFAULT_MEMORY_MB=2048,
        DOCKER_JAVA_MEMORY_MB=4096,
        DOCKER_DEFAULT_PIDS_LIMIT=512,
        DOCKER_JAVA_PIDS_LIMIT=1024,
        CODING_MAX_OUTPUT_BYTES=1048576,
        CODING_SUBMISSION_RATE_LIMIT_MAX=1000,
    )
    assert cfg_max.DOCKER_DEFAULT_MEMORY_MB == 2048
    assert cfg_max.DOCKER_JAVA_MEMORY_MB == 4096
    assert cfg_max.DOCKER_JAVA_PIDS_LIMIT == 1024
    assert cfg_max.CODING_MAX_OUTPUT_BYTES == 1048576
    assert cfg_max.CODING_SUBMISSION_RATE_LIMIT_MAX == 1000


@pytest.mark.parametrize("bad_cpu", [
    "0",
    "0.0",
    "-0.5",
    "-1",
    "0.09",
    "4.01",
    "8",
    "",
    "   ",
    "abc",
    "nan",
    "inf",
    "-inf",
    "0.5; echo pwn",
    True,
])
def test_invalid_docker_cpu_limits_rejected(bad_cpu):
    """Reject zero, negative, excessive, empty, boolean, and non-numeric CPU limits."""
    with pytest.raises(ValidationError):
        make_settings(DOCKER_CPU_LIMIT=bad_cpu)


@pytest.mark.parametrize("valid_cpu,expected", [
    ("0.1", "0.1"),
    ("0.5", "0.5"),
    (" 1.5 ", "1.5"),
    ("2", "2"),
    ("4.0", "4.0"),
])
def test_valid_docker_cpu_limits_accepted(valid_cpu: str, expected: str):
    """Accept valid CPU limits from 0.1 to 4.0 inclusive."""
    cfg = make_settings(DOCKER_CPU_LIMIT=valid_cpu)
    assert cfg.DOCKER_CPU_LIMIT == expected


@pytest.mark.parametrize("image_field", [
    "DOCKER_PYTHON_IMAGE",
    "DOCKER_NODE_IMAGE",
    "DOCKER_JAVA_IMAGE",
    "DOCKER_CPP_IMAGE",
])
@pytest.mark.parametrize("bad_image", [
    "",
    "   ",
    "interviewready/sandbox-python",
    "interviewready/sandbox-python:latest",
    "interviewready/sandbox-python:LATEST",
    "bad image:1.0.0",
    "InvalidUpper/sandbox:1.0.0",
    "repo:1.0.0;rm",
    ":1.0.0",
])
def test_invalid_docker_image_references_rejected(image_field: str, bad_image: str):
    """Reject empty, whitespace, untagged, malformed, and :latest Docker image references."""
    with pytest.raises(ValidationError):
        make_settings(**{image_field: bad_image})


@pytest.mark.parametrize("valid_image", [
    "interviewready/sandbox-python:1.0.0",
    "localhost:5000/interviewready/sandbox-node:1.0.0",
    "ghcr.io/org/sandbox-java:17.0.14",
])
def test_valid_docker_image_references_accepted(valid_image: str):
    """Accept clean, version-pinned Docker image references."""
    cfg = make_settings(DOCKER_PYTHON_IMAGE=valid_image)
    assert cfg.DOCKER_PYTHON_IMAGE == valid_image
