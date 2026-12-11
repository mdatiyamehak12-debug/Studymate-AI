"""Main ASGI application for StudyMate AI."""

from __future__ import annotations

from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from backend.database import init_db
from backend.routes.auth_routes import auth_routes
from backend.routes.library_routes import library_routes
from backend.routes.media_revision_routes import media_revision_routes
from backend.routes.practice_routes import practice_routes
from backend.routes.social_research_routes import social_research_routes
from backend.routes.studio_routes import studio_routes
from backend.routes.tutor_routes import tutor_routes

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
STATIC_DIR = FRONTEND_DIR / "static"
if not STATIC_DIR.exists():
    STATIC_DIR.mkdir(parents=True, exist_ok=True)


async def health_check(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "app": "StudyMate AI"})


async def serve_spa(_request: Request) -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "index.html"))


def create_app() -> Starlette:
    init_db()
    routes = [
        Route("/api/health", health_check, methods=["GET"]),
        *auth_routes,
        *library_routes,
        *studio_routes,
        *tutor_routes,
        *practice_routes,
        *media_revision_routes,
        *social_research_routes,
        Mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static"),
        Route("/", serve_spa, methods=["GET"]),
        Route("/{path:path}", serve_spa, methods=["GET"]),
    ]
    return Starlette(debug=False, routes=routes)


app = create_app()

