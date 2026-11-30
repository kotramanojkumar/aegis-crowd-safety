"""Environment-driven backend configuration for Aegis Crowd Safety."""

from __future__ import annotations

import os
from pydantic import BaseModel, Field, model_validator

DEV_ONLY_JWT_SECRET_FALLBACK = "dev-only-insecure-jwt-secret-do-not-use-in-prod"


class Settings(BaseModel):
    """Runtime settings loaded from environment variables."""

    environment: str = Field(default="development")
    database_url: str = Field(
        default="postgresql://aegis:aegis@localhost:5432/aegis"
    )
    valkey_url: str = Field(default="redis://localhost:6379/0")
    jwt_secret: str = Field(default=DEV_ONLY_JWT_SECRET_FALLBACK)
    jwt_algorithm: str = Field(default="HS256")
    jwt_expires_seconds: int = Field(default=3600, ge=60)
    gps_stale_threshold_seconds: int = Field(default=120, ge=1)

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
        return self

    @classmethod
    def from_env(cls) -> Settings:
        """Build Settings from environment variables with dev-only fallbacks."""
        return cls(
            environment=os.getenv("AEGIS_ENV", os.getenv("ENVIRONMENT", "development")),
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
        )


def get_settings() -> Settings:
    """Return current environment-driven settings."""
    return Settings.from_env()
