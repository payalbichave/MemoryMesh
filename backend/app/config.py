import hashlib
import hmac
import logging
import os
import secrets
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "development-only-change-this-secret-before-deploying"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "MemoryMesh"
    environment: str = "development"
    database_url: str = "sqlite:///./memorymesh.db"
    jwt_secret: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 1440
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str | None = None
    demo_login_enabled: bool = True
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    max_upload_bytes: int = 10 * 1024 * 1024
    rate_limit_per_minute: int = 60
    ocr_enabled: bool = True
    tesseract_cmd: str = "tesseract"
    ocr_language: str = "eng"
    ocr_dpi: int = 180
    ocr_timeout_seconds: int = 15
    max_ocr_pages: int = 20
    ocr_max_pixels: int = 16000000
    seed_demo: bool = False
    # Use X-Forwarded-For for rate limiting. Only enable behind a trusted proxy (on by default on Vercel).
    trust_proxy_headers: bool = bool(os.environ.get("VERCEL"))

    @model_validator(mode="after")
    def hosted_defaults(self):
        """On Vercel, run in production mode and never fall back to the public development secret."""
        on_vercel = bool(os.environ.get("VERCEL"))
        if on_vercel and "ENVIRONMENT" not in os.environ:
            self.environment = "production"
        if self.jwt_secret == DEV_JWT_SECRET and self.environment.lower() == "production":
            db_url = self.resolved_database_url
            if not db_url.startswith("sqlite"):
                # Stable across instances and private to the server: derived from the database credentials.
                self.jwt_secret = hmac.new(db_url.encode(), b"memorymesh-jwt-v1", hashlib.sha256).hexdigest()
            elif on_vercel:
                # No shared secret available; sign-ins last until this instance restarts.
                self.jwt_secret = secrets.token_urlsafe(48)
                logging.getLogger("memorymesh").warning("JWT_SECRET is not set and no database secret is available; using a per-instance secret")
        return self

    @property
    def resolved_database_url(self) -> str:
        """Accepts the plain postgres:// URLs that hosted providers (Neon, Vercel Postgres, Supabase) hand out,
        and keeps SQLite writable on read-only serverless file systems."""
        url = (os.environ.get("POSTGRES_URL") if self.database_url == "sqlite:///./memorymesh.db" and os.environ.get("POSTGRES_URL") else self.database_url).strip()
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        if url.startswith("sqlite:///./") and os.environ.get("VERCEL"):
            url = "sqlite:////tmp/" + url[len("sqlite:///./"):]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

    @property
    def google_oauth_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def resolved_google_redirect_uri(self) -> str:
        if self.google_redirect_uri:
            return self.google_redirect_uri.strip()
        return f"{self.backend_url.rstrip('/')}/api/auth/google/callback"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
