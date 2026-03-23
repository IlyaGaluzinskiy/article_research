from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "arxiv_monitor"
    postgres_user: str = "arxiv"
    postgres_password: str = "changeme"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def sync_database_url(self) -> str:
        """Used by Alembic (sync driver)."""
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # S3 / MinIO
    s3_endpoint_url: str = "http://localhost:9000"
    s3_external_endpoint_url: str | None = None  # For presigned URLs used by sync client (e.g. localhost when backend runs in Docker)
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "arxiv-papers"
    s3_region: str = "us-east-1"
    s3_presigned_expiry: int = 3600  # seconds

    # Security
    secret_key: str = "change-this-in-production"
    sync_api_key: str = "sync-api-key-change-me"

    # CORS — stored as a plain string, parsed to list via property.
    # Accepts "*", a comma-separated list, or a JSON array string.
    backend_cors_origins: str = "*"

    @property
    def cors_origins(self) -> list[str]:
        raw = self.backend_cors_origins.strip()
        if raw.startswith("["):
            import json
            try:
                return json.loads(raw)
            except Exception:
                pass
        return [o.strip() for o in raw.split(",")]

    # Embedding model (sentence-transformers, local)
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_dim: int = 384

    # ARQ worker concurrency
    worker_concurrency: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()
