"""CrowdSafety FastAPI application entrypoint."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from . import db as db_mod
from .routes_alerts import router as alerts_router
from .routes_analytics import router as analytics_router
from .routes_auth import router as auth_router
from .routes_cameras import router as cameras_router
from .routes_incidents import router as incidents_router
from .routes_mobile import router as mobile_router
from .routes_responders import router as responders_router
from .routes_system import protected_router as system_router
from .routes_system import public_router
from .routes_ws import router as ws_router
from .routes_zones import router as zones_router
from .vision_bridge import ensure_demo_camera_running, stop_all_workers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [backend] %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure tables exist in local dev/test mode when Alembic hasn't been invoked separately.
    db_mod.Base.metadata.create_all(bind=db_mod.engine)
    if not os.getenv("PYTEST_CURRENT_TEST"):
        db = db_mod.SessionLocal()
        try:
            ensure_demo_camera_running(db)
        finally:
            db.close()
    yield
    stop_all_workers()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="CrowdSafety API",
        version="1.0.0",
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=r"^https://([a-z0-9-]+\.trycloudflare\.com|192\.168\.\d+\.\d+(:\d+)?|10\.\d+\.\d+\.\d+(:\d+)?|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+(:\d+)?)$",
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(public_router)
    app.include_router(auth_router)
    app.include_router(cameras_router)
    app.include_router(mobile_router)
    app.include_router(zones_router)
    app.include_router(alerts_router)
    app.include_router(analytics_router)
    app.include_router(incidents_router)
    app.include_router(responders_router)
    app.include_router(ws_router)
    app.include_router(system_router)
    return app


app = create_app()
