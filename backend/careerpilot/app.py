"""Application factory."""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from careerpilot.api import dashboard, health, jobs, profile, settings, sources
from careerpilot.config import Config
from careerpilot.db import make_engine, migrate
from careerpilot.discovery.service import DiscoveryService
from careerpilot.errors import install_error_handlers
from careerpilot.matching.service import MatchingService
from careerpilot.security import LocalOnlyMiddleware, content_security_policy

API = "/api/v1"
NONCE_TAG = '<meta name="csp-nonce" content="{}" />'
NOT_BUILT = "<h1>CareerPilot</h1><p>The interface has not been built. Run setup.cmd first.</p>"


def create_app(config: Config) -> FastAPI:
    engine = make_engine(config.db_path)
    migrate(engine, config)
    matching = MatchingService(engine)
    discovery = DiscoveryService(engine, on_jobs_changed=matching.request)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        matching.start()
        if config.discovery:
            discovery.start()
        yield
        discovery.stop()
        matching.stop()
        engine.dispose()

    app = FastAPI(
        title="CareerPilot AI",
        version=version("careerpilot"),
        lifespan=lifespan,
        openapi_url=f"{API}/openapi.json",
        docs_url=None,  # The bundled docs pages load scripts from a CDN.
        redoc_url=None,
    )
    app.state.engine = engine
    app.state.discovery = discovery
    app.state.matching = matching
    app.add_middleware(LocalOnlyMiddleware, config=config)
    install_error_handlers(app)
    app.include_router(health.router, prefix=API)
    app.include_router(settings.router, prefix=API)
    app.include_router(dashboard.router, prefix=API)
    app.include_router(profile.router, prefix=API)
    app.include_router(jobs.router, prefix=API)
    app.include_router(sources.router, prefix=API)
    _serve_interface(app, config)
    return app


def _serve_interface(app: FastAPI, config: Config) -> None:
    index = config.static_dir / "index.html"
    app.mount(
        "/assets", StaticFiles(directory=config.static_dir / "assets", check_dir=False), "assets"
    )

    @app.get("/{path:path}", include_in_schema=False)
    def interface(path: str) -> Response:
        """Serve the single-page app; it handles its own routes. Never maps path to a file."""
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "There is nothing at this address.")
        if not index.is_file():
            return HTMLResponse(NOT_BUILT, 503)
        # A new code per page load lets our own components add styles, and nothing else.
        nonce = secrets.token_urlsafe(16)
        html = index.read_text(encoding="utf-8")
        return HTMLResponse(
            html.replace(NONCE_TAG.format(""), NONCE_TAG.format(nonce)),
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": content_security_policy(nonce),
            },
        )
