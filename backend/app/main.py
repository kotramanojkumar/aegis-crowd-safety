"""AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System — FastAPI entrypoint."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from . import db as db_mod
from .observability import CorrelationAndMetricsMiddleware
from .security_hardening import SecurityHeadersAndLimitMiddleware
from .routes_ai import router as ai_router
from .routes_alerts import router as alerts_router
from .routes_analytics import router as analytics_router
from .routes_auth import router as auth_router
from .routes_cameras import router as cameras_router
from .routes_groups import router as groups_router
from .routes_incidents import router as incidents_router
from .routes_mobile import router as mobile_router
from .routes_orgs_venues import router as orgs_venues_router
from .routes_playbooks import router as playbooks_router
from .routes_responder_pwa import router as pwa_router
from .routes_responders import router as responders_router
from .routes_system import protected_router as system_router
from .routes_system import public_router
from .routes_ws import router as ws_router
from .routes_zones import router as zones_router
from .vision_bridge import ensure_demo_camera_running, start_snapshot_collector, stop_all_workers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [backend] %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure tables exist in local dev/test mode when Alembic hasn't been invoked separately.
    if not os.getenv("CS_SKIP_CREATE_ALL"):
        db_mod.Base.metadata.create_all(bind=db_mod.engine)
        db_mod.ensure_sqlite_columns(db_mod.engine)
    from .playbook_templates import ensure_default_playbooks
    from .rbac import ensure_default_rbac

    with db_mod.SessionLocal() as _seed_db:
        ensure_default_playbooks(_seed_db)
        ensure_default_rbac(_seed_db)
    if not os.getenv("PYTEST_CURRENT_TEST"):
        db = db_mod.SessionLocal()
        try:
            ensure_demo_camera_running(db)
        finally:
            db.close()
        start_snapshot_collector(interval_sec=30.0)
    yield
    stop_all_workers()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System",
        description="AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System",
        version="1.0.0",
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(SecurityHeadersAndLimitMiddleware)
    app.add_middleware(CorrelationAndMetricsMiddleware)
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
    app.include_router(groups_router)
    app.include_router(mobile_router)
    app.include_router(zones_router)
    app.include_router(alerts_router)
    app.include_router(ai_router)
    app.include_router(analytics_router)
    app.include_router(incidents_router)
    app.include_router(orgs_venues_router)
    app.include_router(playbooks_router)
    app.include_router(pwa_router)
    app.include_router(responders_router)
    app.include_router(ws_router)
    app.include_router(system_router)

    dist_dir = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    index_file = dist_dir / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith(("api/", "ws/", "docs", "openapi.json", "redoc")):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (dist_dir / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(dist_dir.resolve())):
            return FileResponse(candidate)
        if index_file.is_file():
            return FileResponse(index_file)
        return {"service": "AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System API", "docs": "/docs"}

    return app


app = create_app()
