"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed runtime settings for backend, RAG, LLM, and agentic loop budgets."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "Autonomous AI Research Agent"
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = True
    log_level: str = "INFO"
    log_dir: Path = PROJECT_ROOT / "logs"

    # API & Security
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    jwt_secret_key: str = "dev-insecure-change-me-32-chars-minimum"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    rate_limit_per_minute: int = 60

    # LLM Provider
    llm_provider: Literal["ollama", "openai", "openrouter", "gemini_compat", "mock"] = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"
    llm_request_timeout: int = 120
    llm_temperature: float = 0.2

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # Database & Checkpointing
    database_url: str = f"sqlite+aiosqlite:///{(PROJECT_ROOT / 'data' / 'research_agent.db').as_posix()}"
    sync_database_url: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'research_agent.db').as_posix()}"
    checkpoint_db_path: Path = PROJECT_ROOT / "data" / "checkpoints.db"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # RAG & Storage
    qdrant_url: str = ""
    qdrant_path: Path = PROJECT_ROOT / "data" / "qdrant"
    qdrant_collection: str = "research_chunks"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str = "BAAI/bge-reranker-base"
    use_reranker: bool = True
    upload_dir: Path = PROJECT_ROOT / "data" / "uploads"
    max_upload_size_mb: int = 25

    # Agentic Loop Budgets & Safety
    max_iterations: int = Field(default=6, ge=1, le=25)
    max_tool_calls: int = Field(default=18, ge=1, le=100)
    max_retries_per_tool: int = Field(default=2, ge=0, le=5)
    tool_timeout_seconds: int = Field(default=25, ge=5, le=120)
    execution_deadline_seconds: int = Field(default=300, ge=30, le=3600)
    min_coverage_score: float = Field(default=75.0, ge=0.0, le=100.0)
    min_evidence_score: float = Field(default=70.0, ge=0.0, le=100.0)
    min_evidence_items: int = Field(default=3, ge=1, le=20)
    enable_hitl: bool = True

    # LangSmith
    langsmith_tracing: bool = False
    langsmith_api_key: str = ""
    langsmith_project: str = "autonomous-research-agent"

    @field_validator("log_dir", "checkpoint_db_path", "qdrant_path", "upload_dir", mode="before")
    @classmethod
    def _resolve_path(cls, value: str | Path) -> Path:
        p = Path(value)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def ensure_directories(self) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        (self.log_dir / "executions").mkdir(parents=True, exist_ok=True)
        self.checkpoint_db_path.parent.mkdir(parents=True, exist_ok=True)
        self.qdrant_path.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    # Prevent unrelated global OS DATABASE_URL (e.g. Prisma postgres://) from overriding local .env
    # unless running under pytest (APP_ENV=test) or explicitly configured in .env.
    env_file = PROJECT_ROOT / ".env"
    if settings.app_env != "test" and env_file.exists():
        file_vals = dotenv_values(env_file)
        if file_vals.get("DATABASE_URL"):
            settings.database_url = str(file_vals["DATABASE_URL"])
        if file_vals.get("SYNC_DATABASE_URL"):
            settings.sync_database_url = str(file_vals["SYNC_DATABASE_URL"])

    # Normalize relative SQLite paths to PROJECT_ROOT regardless of current working directory
    if settings.app_env != "test":
        for attr in ("database_url", "sync_database_url"):
            val = getattr(settings, attr)
            if ":///./" in val:
                prefix, rel = val.split(":///./", 1)
                abs_path = (PROJECT_ROOT / rel).resolve().as_posix()
                setattr(settings, attr, f"{prefix}:///{abs_path}")

    settings.ensure_directories()
    return settings
