"""Phase 3 REST API routers for Aegis Crowd Safety."""

from backend.routes.analytics import router as analytics_router
from backend.routes.cameras import router as cameras_router
from backend.routes.incidents import router as incidents_router
from backend.routes.responders import router as responders_router
from backend.routes.zones import router as zones_router

__all__ = [
    "analytics_router",
    "cameras_router",
    "incidents_router",
    "responders_router",
    "zones_router",
]
