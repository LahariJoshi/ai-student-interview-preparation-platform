import math
import re
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DOCKER_CPU_PATTERN = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_DOCKER_IMAGE_PATTERN = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::\d+)?/)?"
    r"[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*"
    r"(?::(?P<tag>[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}))?"
    r"(?:@sha256:(?P<digest>[a-f0-9]{64}))?$"
)


class Settings(BaseSettings):
    PROJECT_NAME: str = "AI-Powered Student Interview Preparation Platform"
    API_V1_STR: str = "/api/v1"

    # Environment: development, staging, production
    ENVIRONMENT: str = "development"

    # Database
    # Default to PostgreSQL connection string; fallback to local SQLite async if env not set
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: str = "5432"
    POSTGRES_DB: str = "interview_prep_db"
    DATABASE_URL: Optional[str] = None

    # Security & JWT
    SECRET_KEY: str = "SUPER_SECRET_KEY_FOR_JWT_DEV_MODE_CHANGE_IN_PROD_123456789"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day

    # Cookie Security Settings
    COOKIE_NAME: str = "access_token"
    COOKIE_SECURE: bool = False  # Set to True in production (HTTPS)
    COOKIE_SAMESITE: str = "lax"  # 'lax', 'strict', or 'none'
    COOKIE_DOMAIN: Optional[str] = None

    # CORS
    FRONTEND_URL: str = "http://localhost:3000"

    # Email / SMTP Settings for Password Recovery & Notifications
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: Optional[str] = None
    SMTP_FROM_NAME: str = "InterviewReady AI"
    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    RESET_TOKEN_EXPIRE_MINUTES: int = 15

    # Safe Development Password Recovery Key (Never active in production)
    DEV_RECOVERY_KEY: str = "InterviewReadyDev2026!"

    # File Storage Settings
    UPLOADS_DIR: str = "uploads/resumes"
    AVATARS_DIR: str = "uploads/avatars"

    # ATS Scoring Component Weights (Centralized & Configurable)
    ATS_WEIGHT_FORMAT: float = 0.25
    ATS_WEIGHT_KEYWORD: float = 0.35
    ATS_WEIGHT_SEMANTIC: float = 0.25
    ATS_WEIGHT_IMPACT: float = 0.15

    # Mock Interview Settings
    INTERVIEW_AUDIO_DIR: str = "uploads/interview_audio"
    MAX_AUDIO_SIZE_MB: int = 15
    OPENAI_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    LLM_PROVIDER: str = "auto"  # auto, ollama, offline

    # Local Open-Source LLM Settings (Ollama)
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen3:4b"
    OLLAMA_TIMEOUT_SECONDS: float = 120.0
    OLLAMA_GEN_TIMEOUT_SECONDS: float = 150.0
    OLLAMA_GEN_NUM_PREDICT: int = 1024
    OLLAMA_EVAL_NUM_PREDICT: int = 512
    OLLAMA_FOLLOWUP_NUM_PREDICT: int = Field(default=384, ge=128, le=2048)
    OLLAMA_TEMPERATURE: float = 0.2
    OLLAMA_NUM_CTX: int = 4096
    OLLAMA_NUM_THREAD: Optional[int] = Field(default=None, ge=1, le=32)
    OLLAMA_KEEP_ALIVE: str = "10m"
    OLLAMA_THINK: Optional[bool] = False

    # Resume & ATS Hybrid Ollama Settings
    RESUME_OLLAMA_MODEL: str = "gemma3:4b"
    RESUME_OLLAMA_CANDIDATE_MODELS: str = "gemma3:4b,qwen3:4b"
    RESUME_OLLAMA_MAX_CONCURRENT: int = Field(default=1, ge=1, le=16)
    RESUME_OLLAMA_QUEUE_WAIT_SECONDS: float = Field(default=20.0, ge=0.1, le=60.0)
    RESUME_OLLAMA_TIMEOUT_SECONDS: float = Field(default=55.0, ge=1.0, le=120.0)
    RESUME_OLLAMA_NUM_PREDICT: int = Field(default=160, ge=64, le=4096)
    RESUME_OLLAMA_NUM_CTX: int = Field(default=1536, ge=1024, le=16384)
    RESUME_OLLAMA_NUM_THREAD: Optional[int] = Field(default=None, ge=1, le=32)
    RESUME_OLLAMA_TEMPERATURE: float = Field(default=0.1, ge=0.0, le=1.0)
    RESUME_OLLAMA_MODELS_CACHE_TTL_SECONDS: float = Field(default=30.0, ge=0.0, le=300.0)
    RESUME_OLLAMA_WARMUP_ENABLED: bool = True

    # Coding Execution Sandbox & Security Policy Settings
    CODING_EXECUTION_ENGINE: str = "auto"  # "auto", "docker", "host" (dev only)
    ALLOW_HOST_CODE_EXECUTION_FALLBACK: bool = False  # Safe fail-closed default
    EXPOSE_HIDDEN_TEST_CASE_STATUS: bool = False  # Strictly False outside development

    # Version-Pinned Docker Sandbox Images
    DOCKER_PYTHON_IMAGE: str = "interviewready/sandbox-python:1.0.0"
    DOCKER_NODE_IMAGE: str = "interviewready/sandbox-node:1.0.0"
    DOCKER_JAVA_IMAGE: str = "interviewready/sandbox-java:1.0.0"
    DOCKER_CPP_IMAGE: str = "interviewready/sandbox-cpp:1.0.0"

    # Docker Container Resource & Output Limits
    DOCKER_CONTAINER_BOOT_OVERHEAD_SEC: float = Field(default=4.0, ge=0.5, le=30.0)
    DOCKER_CPU_LIMIT: str = "0.5"
    DOCKER_DEFAULT_MEMORY_MB: int = Field(default=128, ge=32, le=2048)
    DOCKER_JAVA_MEMORY_MB: int = Field(default=256, ge=64, le=4096)
    DOCKER_DEFAULT_PIDS_LIMIT: int = Field(default=32, ge=8, le=512)
    DOCKER_JAVA_PIDS_LIMIT: int = Field(default=128, ge=16, le=1024)
    CODING_MAX_OUTPUT_BYTES: int = Field(default=65536, ge=1024, le=1048576)

    # Coding Endpoint Rate Limits
    CODING_RATE_LIMIT_ENABLED: bool = True
    CODING_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)
    CODING_SUBMISSION_RATE_LIMIT_MAX: int = Field(default=15, ge=1, le=1000)
    CODING_RUN_RATE_LIMIT_MAX: int = Field(default=30, ge=1, le=1000)

    # Coding Execution Concurrency & Queue Limits
    CODING_MAX_CONCURRENT_EXECUTIONS: int = Field(default=4, ge=1, le=64)
    CODING_EXECUTION_WAIT_TIMEOUT_SECONDS: float = Field(default=30.0, ge=0.5, le=300.0)

    @field_validator("CODING_EXECUTION_ENGINE")
    @classmethod
    def validate_coding_execution_engine(cls, v: str) -> str:
        clean = (v or "").strip().lower()
        if clean not in ("auto", "docker", "host"):
            raise ValueError(
                f"Invalid CODING_EXECUTION_ENGINE '{v}'. Must be one of: auto, docker, host."
            )
        return clean

    @field_validator("DOCKER_CPU_LIMIT", mode="before")
    @classmethod
    def validate_docker_cpu_limit(cls, v: object) -> str:
        if v is None or isinstance(v, bool):
            raise ValueError("Invalid DOCKER_CPU_LIMIT. Must be a numeric value between 0.1 and 4.0.")
        clean = str(v).strip()
        if not clean or not _DOCKER_CPU_PATTERN.fullmatch(clean):
            raise ValueError(
                f"Invalid DOCKER_CPU_LIMIT '{v}'. Must be a finite numeric value between 0.1 and 4.0."
            )
        cpu_val = float(clean)
        if not math.isfinite(cpu_val) or cpu_val < 0.1 or cpu_val > 4.0:
            raise ValueError(
                f"DOCKER_CPU_LIMIT '{v}' is out of bounds. Permitted range is 0.1 to 4.0 inclusive."
            )
        return f"{cpu_val:g}" if "." not in clean else str(cpu_val)

    @field_validator(
        "DOCKER_PYTHON_IMAGE",
        "DOCKER_NODE_IMAGE",
        "DOCKER_JAVA_IMAGE",
        "DOCKER_CPP_IMAGE",
    )
    @classmethod
    def validate_docker_image_reference(cls, v: str) -> str:
        clean = (v or "").strip()
        if not clean or any(ch.isspace() for ch in clean):
            raise ValueError("Docker image reference cannot be empty or contain whitespace.")

        match = _DOCKER_IMAGE_PATTERN.fullmatch(clean)
        if not match:
            raise ValueError(
                f"Malformed Docker image reference '{v}'. Expected version-pinned format like 'namespace/image:1.0.0'."
            )

        tag = match.group("tag")
        digest = match.group("digest")
        if not tag and not digest:
            raise ValueError(
                f"Docker image reference '{v}' must specify an explicit version tag or @sha256 digest."
            )
        if tag and tag.lower() == "latest":
            raise ValueError(
                f"Docker image reference '{v}' cannot use unpinned ':latest' tag."
            )
        return clean

    model_config = SettingsConfigDict(
        env_file=(Path(__file__).resolve().parent.parent.parent / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def is_development(self) -> bool:
        """
        Check if backend is running in a local development/testing environment.
        """
        return self.ENVIRONMENT.lower() in ("development", "dev", "local", "test")

    def should_expose_hidden_test_status(self) -> bool:
        """
        Hidden test-case breakdown may only be exposed in development when explicitly opted in.
        Staging and production always withhold individual hidden test details from API responses.
        """
        return self.is_development() and bool(self.EXPOSE_HIDDEN_TEST_CASE_STATUS)

    def get_database_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{quote_plus(self.POSTGRES_PASSWORD)}@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"


settings = Settings()
