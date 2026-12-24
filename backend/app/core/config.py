from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import computed_field, model_validator

# Resolve the project root .env regardless of CWD
_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"  # backend/app/core/config.py -> project root

_UNSAFE_KEYS = {"", "default_unsafe_key", "generate-a-long-random-string"}
# `openssl rand -hex 32` gives 64 characters, the README's Node command 43.
_MIN_KEY_LENGTH = 32


class Settings(BaseSettings):
    PROJECT_NAME: str = "Lexa API"
    VERSION: str = "2.0.0"

    # "development" relaxes a few guard rails (e.g. allows a weak shared API key).
    # Anything else is treated as production.
    ENVIRONMENT: str = "development"

    POSTGRES_USER: str = "lexa_admin"
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str = "lexa_db"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5433

    REDIS_PASSWORD: str
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6380

    QDRANT_URL: str = "http://localhost:6335"
    # New collection: segment-level points with richer payload. The old
    # "legal_documents" collection (character chunks) is left untouched.
    QDRANT_COLLECTION: str = "lexa_segments_v1"

    GEMINI_API_KEY: str
    LEXA_SECRET_API_KEY: str = "default_unsafe_key"

    # Models are configuration, not code — swap without a deploy.
    LLM_MODEL_PRIMARY: str = "gemini-3.5-flash"
    LLM_MODEL_FALLBACK: str = "gemini-3.5-flash-lite"
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIM: int = 768

    KANOON_API_TOKEN: str = ""

    # ── Ingestion limits ────────────────────────────────────────────────
    MAX_UPLOAD_MB: int = 15
    MAX_TEXT_CHARS: int = 400_000   # ≈ 150 pages; beyond this we refuse rather than silently truncate
    URL_FETCH_MAX_BYTES: int = 3_000_000
    URL_FETCH_TIMEOUT_S: float = 10.0

    ALLOWED_ORIGINS: str = "http://localhost:3000"

    KAFKA_ENABLED: bool = True
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9094"
    KAFKA_EVENTS_TOPIC: str = "lexa.document.events"
    KAFKA_DLQ_TOPIC: str = "lexa.document.events.dlq"

    OTEL_ENABLED: bool = True
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://localhost:4318"

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() != "development"

    @model_validator(mode="after")
    def _refuse_unsafe_secrets(self):
        key = self.LEXA_SECRET_API_KEY
        if self.is_production and (key in _UNSAFE_KEYS or len(key) < _MIN_KEY_LENGTH):
            raise ValueError(
                f"LEXA_SECRET_API_KEY is a placeholder or shorter than {_MIN_KEY_LENGTH} characters. Generate one with "
                "`openssl rand -hex 32` before running outside development."
            )
        return self

    @computed_field
    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @computed_field
    @property
    def REDIS_URL(self) -> str:
        return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/0"

    model_config = {"case_sensitive": True, "env_file": str(_ENV_FILE), "extra": "ignore"}


settings = Settings()
