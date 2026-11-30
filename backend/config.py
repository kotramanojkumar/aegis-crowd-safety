"""Environment-driven backend configuration for Aegis Crowd Safety."""

from __future__ import annotations

import os
from typing import Literal
from pydantic import BaseModel, Field, model_validator

DEV_ONLY_JWT_SECRET_FALLBACK = "dev-only-insecure-jwt-secret-do-not-use-in-prod"
DEFAULT_DEV_CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
)
DeploymentMode = Literal["local", "cloud", "hybrid"]


def _parse_csv_env(name: str, default: tuple[str, ...] = ()) -> tuple[str, ...]:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return tuple(item.strip().rstrip("/") for item in raw.split(",") if item.strip())


def _parse_bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    val = raw.strip().lower()
    if val in {"1", "true", "yes", "on"}:
        return True
    if val in {"0", "false", "no", "off"}:
        return False
    return default


class Settings(BaseModel):
    """Runtime settings loaded from environment variables."""

    environment: str = Field(default="development")
    deployment_mode: DeploymentMode = Field(default="local")
    edge_id: str = Field(default="edge-local-01")
    database_url: str = Field(
        default="postgresql://aegis:aegis@localhost:5432/aegis"
    )
    valkey_url: str = Field(default="redis://localhost:6379/0")
    jwt_secret: str = Field(default=DEV_ONLY_JWT_SECRET_FALLBACK)
    jwt_algorithm: str = Field(default="HS256")
    jwt_expires_seconds: int = Field(default=3600, ge=60)
    gps_stale_threshold_seconds: int = Field(default=120, ge=1)
    cors_origins: tuple[str, ...] = Field(default=DEFAULT_DEV_CORS_ORIGINS)
    trusted_proxies: tuple[str, ...] = Field(default=())
    allowed_pairing_hosts: tuple[str, ...] = Field(default=())
    enable_api_docs: bool = Field(default=True)

    @model_validator(mode="after")
    def _reject_dev_secret_in_production(self) -> Settings:
        dev_envs = {"development", "dev", "test", "testing"}
        if (
            self.environment.lower() not in dev_envs
            and self.jwt_secret == DEV_ONLY_JWT_SECRET_FALLBACK
        ):
            raise ValueError(
                "AEGIS_JWT_SECRET must be set to a strong secret outside development/test."
            )
        if self.environment.lower() == "production" and "*" in self.cors_origins:
            raise ValueError(
                "Wildcard '*' CORS origin is forbidden in production."
            )
        return self

    @classmethod
    def from_env(cls) -> Settings:
        """Build Settings from environment variables with dev-only fallbacks."""
        env = os.getenv("AEGIS_ENV", os.getenv("ENVIRONMENT", "development"))
        mode_raw = os.getenv("AEGIS_DEPLOYMENT_MODE", "local").strip().lower()
        if mode_raw not in {"local", "cloud", "hybrid"}:
            raise ValueError(
                f"Invalid AEGIS_DEPLOYMENT_MODE={mode_raw!r}; expected local, cloud, or hybrid."
            )
        is_prod = env.lower() == "production"
        default_cors = () if is_prod else DEFAULT_DEV_CORS_ORIGINS
        return cls(
            environment=env,
            deployment_mode=mode_raw,  # type: ignore[arg-type]
            edge_id=os.getenv("AEGIS_EDGE_ID", "edge-local-01"),
            database_url=os.getenv(
                "AEGIS_DATABASE_URL",
                os.getenv("DATABASE_URL", "postgresql://aegis:aegis@localhost:5432/aegis"),
            ),
            valkey_url=os.getenv(
                "AEGIS_VALKEY_URL",
                os.getenv("VALKEY_URL", "redis://localhost:6379/0"),
            ),
            jwt_secret=os.getenv(
                "AEGIS_JWT_SECRET",
                os.getenv("JWT_SECRET", DEV_ONLY_JWT_SECRET_FALLBACK),
            ),
            jwt_expires_seconds=int(
                os.getenv("AEGIS_JWT_EXPIRES_SECONDS", "3600")
            ),
            gps_stale_threshold_seconds=int(
                os.getenv("AEGIS_GPS_STALE_THRESHOLD_SECONDS", "120")
            ),
            cors_origins=_parse_csv_env("AEGIS_CORS_ORIGINS", default_cors),
            trusted_proxies=_parse_csv_env("AEGIS_TRUSTED_PROXIES", ()),
            allowed_pairing_hosts=_parse_csv_env("AEGIS_ALLOWED_PAIRING_HOSTS", ()),
            enable_api_docs=_parse_bool_env("AEGIS_ENABLE_API_DOCS", not is_prod),
        )


def get_settings() -> Settings:
    """Return current environment-driven settings."""
    return Settings.from_env()
