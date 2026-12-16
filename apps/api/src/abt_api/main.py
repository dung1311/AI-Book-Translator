"""Web application factory and server entry point."""

import argparse
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from starlette.responses import Response
from starlette.types import Scope
from temporalio.client import Client, WorkflowFailureError

from abt_api.container import Services
from abt_api.jobs import JobService
from abt_api.metrics import register_library_metrics
from abt_api.routers import activity, alerts, books, health, notes, review, system
from abt_api.routers import settings as settings_routes
from abt_library.errors import (
    AppConfigError,
    AppError,
    ConflictError,
    InvalidRequestError,
    NotFoundError,
)
from abt_library.infrastructure import Infrastructure, connect
from abt_library.services.documents import BookStore
from abt_library.services.export import ExportService
from abt_library.services.glossary import GlossaryService
from abt_library.services.notes import NotesStore
from abt_library.services.profiles import ProfileStore
from abt_library.services.proposals import ProposalStore
from abt_library.services.review import ReviewService
from abt_library.services.uploads import UploadService
from abt_library.settings import AppSettings, load_app_settings
from abt_library.system_metrics import register_redis_metrics
from abt_library.telemetry import connect_temporal, setup_telemetry
from abt_rendering.errors import RenderError
from abt_rendering.settings import load_render_settings
from abt_translation.errors import ProviderError, TranslationError

_SERVICE_NAME = "api"
_UNTRACED_URLS = "api/health,api/notifications,api/events,assets/.*"
_WORKFLOW_FAILURE_STATUS = 502
_STATUS_BY_ERROR: list[tuple[type[Exception], int]] = [
    (NotFoundError, 404),
    (ConflictError, 409),
    (InvalidRequestError, 400),
    (ProviderError, 502),
    (TranslationError, 500),
    (RenderError, 500),
    (AppError, 500),
]


def build_services(settings: AppSettings, infra: Infrastructure, client: Client) -> Services:
    """Create the services of the application.

    Args:
        settings: Application settings.
        infra: Backing service clients.
        client: Connected Temporal client.

    Returns:
        Services of the application.

    Raises:
        RenderConfigError: If ``render.yaml`` is invalid.
    """
    books_store = BookStore(infra, settings.jobs.source_cache_size)
    profiles = ProfileStore(infra.sessions, settings)
    render_settings = load_render_settings(None)
    return Services(
        settings=settings,
        infra=infra,
        books=books_store,
        profiles=profiles,
        uploads=UploadService(infra, settings),
        exporter=ExportService(render_settings, settings.render),
        review=ReviewService(infra.sessions, books_store, render_settings),
        glossary=GlossaryService(infra.sessions),
        notes=NotesStore(infra.sessions),
        proposals=ProposalStore(infra.sessions, books_store),
        jobs=JobService(client, infra.sessions, books_store, profiles, settings),
    )


def create_app(settings: AppSettings, serve_web: bool) -> FastAPI:
    """Create the web application.

    Args:
        settings: Application settings.
        serve_web: Whether the built web UI is served at ``/``.

    Returns:
        FastAPI application that connects to the backing services on startup.

    Raises:
        AppConfigError: If ``serve_web`` is set and the web UI has not been built.
    """
    if serve_web and not (settings.web_dist / "index.html").exists():
        raise AppConfigError(
            f"Web UI not built: {settings.web_dist / 'index.html'} is missing. "
            "Run `pnpm build` in apps/web."
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        infra = connect(settings)
        client = await connect_temporal(settings)
        app.state.services = build_services(settings, infra, client)
        app.state.services.profiles.apply_startup_runtime()
        register_library_metrics(infra.sessions)
        register_redis_metrics(infra.redis)
        try:
            yield
        finally:
            infra.close()

    app = FastAPI(title="AI Book Translator", lifespan=lifespan)

    async def handle(_request: Request, exc: Exception) -> JSONResponse:
        status = next(code for kind, code in _STATUS_BY_ERROR if isinstance(exc, kind))
        return JSONResponse(status_code=status, content={"detail": str(exc)})

    for kind, _code in _STATUS_BY_ERROR:
        app.add_exception_handler(kind, handle)

    async def handle_workflow(_request: Request, exc: Exception) -> JSONResponse:
        current: BaseException | None = exc
        message = str(exc)
        while current is not None:
            if str(current):
                message = str(current)
            current = current.__cause__
        return JSONResponse(status_code=_WORKFLOW_FAILURE_STATUS, content={"detail": message})

    app.add_exception_handler(WorkflowFailureError, handle_workflow)
    app.include_router(health.router)
    app.include_router(books.router)
    app.include_router(review.router)
    app.include_router(notes.router)
    app.include_router(activity.router)
    app.include_router(alerts.router)
    app.include_router(settings_routes.router)
    app.include_router(system.router)
    if serve_web:
        app.mount("/", WebFiles(directory=settings.web_dist, html=True), name="web")
    return app


class WebFiles(StaticFiles):
    """Static web build that makes browsers revalidate HTML pages on every load."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Return the static file response, marking HTML as ``no-cache``.

        Args:
            path: Requested path inside the build directory.
            scope: ASGI request scope.

        Returns:
            The file response.
        """
        response = await super().get_response(path, scope)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["cache-control"] = "no-cache"
        return response


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(prog="abt-app", description="Run the web application.")
    parser.add_argument("--config", type=Path, default=None, help="Application settings YAML.")
    parser.add_argument(
        "--no-web", action="store_true", help="Serve only the API, without the built web UI."
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the web server.

    Args:
        argv: Arguments without the program name, or ``None`` for ``sys.argv``.

    Returns:
        Process exit code.
    """
    args = _build_parser().parse_args(argv)
    try:
        settings = load_app_settings(args.config)
        app = create_app(settings, serve_web=not args.no_web)
    except (AppConfigError, TranslationError, RenderError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    telemetry = setup_telemetry(settings.telemetry, _SERVICE_NAME)
    if telemetry is not None:
        FastAPIInstrumentor.instrument_app(
            app, tracer_provider=telemetry.tracer_provider, excluded_urls=_UNTRACED_URLS
        )
    try:
        uvicorn.run(app, host=settings.server.host, port=settings.server.port, log_config=None)
    finally:
        if telemetry is not None:
            telemetry.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
