"""Environment-based application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = Field(default="ResolveAI")
    app_version: str = Field(default="0.1.0")
    environment: str = Field(default="development")
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000, ge=1, le=65535)
    backend_cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    database_url: str = Field(default="sqlite:///./resolveai.db")

    # LLM Provider Configuration
    llm_provider: str = Field(default="gemini")
    gemini_api_key: str | None = Field(default=None)
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    llm_timeout_seconds: float = Field(default=30.0, ge=1.0, le=300.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    llm_retry_backoff_seconds: float = Field(default=1.0, ge=0.1, le=30.0)

    # Agent Orchestrator Bounds
    agent_max_iterations: int = Field(default=8, ge=1, le=20)
    agent_max_tool_calls: int = Field(default=12, ge=1, le=30)
    agent_engineering_max_iterations: int = Field(default=18, ge=4, le=30)
    agent_engineering_max_tool_calls: int = Field(default=26, ge=4, le=40)
    agent_product_max_iterations: int = Field(default=16, ge=4, le=30)
    agent_product_max_tool_calls: int = Field(default=24, ge=4, le=40)
    agent_max_duration_seconds: float = Field(default=90.0, ge=5.0, le=300.0)
    agent_max_tokens_per_run: int = Field(default=100000, ge=5000, le=500000)
    context_max_messages: int = Field(default=12, ge=4, le=100)
    context_max_chars: int = Field(default=16000, ge=2000, le=120000)

    # Development trusted identity (replaced by full auth/RBAC in Phase 4)
    dev_user_email: str = Field(default="pm-lead@resolveai.local")
    dev_user_name: str = Field(default="Product Lead (Dev)")
    dev_user_role: str = Field(default="product_manager")

    # Phase 4 Authentication, Session Security & Background Follow-up Worker
    auth_secret_key: str = Field(default="dev-only-resolveai-hmac-key-change-in-prod-32b")
    auth_token_expire_minutes: int = Field(default=480, ge=1, le=10080)
    demo_auth_enabled: bool = Field(default=True)
    demo_account_password: str = Field(default="ResolveAI!Demo2026")
    enable_background_followup_worker: bool = Field(default=True)
    followup_worker_interval_seconds: float = Field(default=60.0, ge=5.0, le=3600.0)

    # Phase 2 Engineering Sandbox & Isolation Settings
    sandbox_workspaces_dir: str = Field(default="./workspaces")
    sandbox_max_file_bytes: int = Field(default=65536, ge=1024, le=1048576)
    sandbox_max_patch_bytes: int = Field(default=32768, ge=512, le=524288)
    sandbox_max_changed_files: int = Field(default=3, ge=1, le=10)
    sandbox_test_timeout_seconds: float = Field(default=20.0, ge=3.0, le=120.0)
    sandbox_max_patch_attempts: int = Field(default=2, ge=1, le=5)
    sandbox_use_docker_if_available: bool = Field(default=True)
    sandbox_allow_host_subprocess_fallback: bool = Field(default=False)
    sandbox_docker_image: str = Field(default="resolveai-sandbox-runner:latest")
    sandbox_docker_host_workspaces_dir: str | None = Field(default=None)

    # Phase 2 GitHub Integration (never logged or exposed)
    github_token: str | None = Field(default=None)
    github_repo_owner: str | None = Field(default=None)
    github_repo_name: str | None = Field(default=None)
    github_base_branch: str = Field(default="main")
    github_allowed_branch_prefix: str = Field(default="resolveai/fix-")

    @field_validator("backend_cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        """Accept either a JSON array string, comma-separated string, or list."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                if not isinstance(parsed, list):
                    raise ValueError("BACKEND_CORS_ORIGINS JSON value must be a list")
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        raise ValueError("Invalid BACKEND_CORS_ORIGINS format")

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        """Normalize log level to uppercase."""
        return value.upper()


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
