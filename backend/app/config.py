"""Typed application configuration loaded from environment variables."""
from __future__ import annotations

import secrets
import socket
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


def detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    return ""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CS_", env_file=".env", extra="ignore")

    app_name: str = "AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System"
    environment: str = "development"
    database_url: str = f"sqlite:///{(Path(__file__).resolve().parents[2] / 'data' / 'crowdsafety.sqlite3').as_posix()}"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = secrets.token_urlsafe(32)
    jwt_algorithm: str = "HS256"
    access_token_ttl_sec: int = 900
    refresh_token_ttl_sec: int = 86400 * 7
    encryption_key: str = ""
    media_dir: str = str(Path(__file__).resolve().parents[2] / "data" / "media")
    cors_origins: str = "http://localhost:5173,https://localhost:5173,https://localhost"
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_sec: int = 60
    cookie_secure: bool = False
    auto_start_demo: bool = False
    inference_backend: str = "pytorch"
    demo_video_path: str = str((Path(__file__).resolve().parents[2] / "samples" / "demo.mp4").as_posix())
    public_base_url: str = ""

    @property
    def effective_public_base_url(self) -> str:
        if self.public_base_url.strip():
            return self.public_base_url.strip().rstrip("/")
        ip = detect_lan_ip()
        if ip:
            return f"https://{ip}:8000"
        return "https://localhost:8000"

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        pub = self.effective_public_base_url
        if pub and pub not in origins:
            origins.append(pub)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
