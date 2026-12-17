"""Application configuration using Pydantic Settings with runtime override support."""

from pathlib import Path
from typing import List, Literal, Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "Incedo Enterprise GenAI Knowledge Assistant"
    APP_ENV: str = "development"
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    # Security & Auth
    AUTH_ENABLED: bool = True
    JWT_SECRET: str = "incedo-enterprise-genai-jwt-secret-key-2026-production-grade-256bit"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "incedo-admin-2026"
    ANALYST_USERNAME: str = "analyst"
    ANALYST_PASSWORD: str = "incedo-analyst-2026"
    VIEWER_USERNAME: str = "viewer"
    VIEWER_PASSWORD: str = "incedo-viewer-2026"

    # LLM Provider
    LLM_PROVIDER: Literal["groq", "openai", "fallback"] = "groq"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Embedding Provider
    EMBEDDING_PROVIDER: Literal["sentence_transformers", "openai", "local_tfidf"] = "sentence_transformers"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"

    # RAG & Chunking Defaults
    DEFAULT_CHUNK_SIZE: int = Field(default=600, ge=100, le=4000)
    DEFAULT_CHUNK_OVERLAP: int = Field(default=120, ge=0, le=1000)
    DEFAULT_TOP_K: int = Field(default=3, ge=1, le=25)
    DEFAULT_TEMPERATURE: float = Field(default=0.1, ge=0.0, le=1.0)
    DEFAULT_MAX_CONTEXT_TOKENS: int = Field(default=4000, ge=500, le=16000)
    ENABLE_HYBRID_SEARCH: bool = True
    ENABLE_RERANKING: bool = True

    # File Upload Limits
    MAX_FILE_SIZE_MB: int = 25

    # Optional LangSmith
    LANGCHAIN_TRACING_V2: bool = False
    LANGCHAIN_API_KEY: str = ""
    LANGCHAIN_PROJECT: str = "incedo-genai-assistant"

    # Storage paths
    DATA_DIR: Path = ROOT_DIR / "data"
    UPLOADS_DIR: Path = ROOT_DIR / "data" / "uploads"
    PROCESSED_DIR: Path = ROOT_DIR / "data" / "processed"
    CHROMA_DIR: Path = ROOT_DIR / "data" / "chroma_db"
    EVALUATION_DIR: Path = ROOT_DIR / "data" / "evaluation"
    SAMPLE_DOCS_DIR: Path = ROOT_DIR / "data" / "sample_docs"
    MONITORING_DB_PATH: Path = ROOT_DIR / "data" / "monitoring.db"

    def ensure_directories(self) -> None:
        for path in [
            self.DATA_DIR,
            self.UPLOADS_DIR,
            self.PROCESSED_DIR,
            self.CHROMA_DIR,
            self.EVALUATION_DIR,
        ]:
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
