"""Web application factory and server entry point."""

import argparse
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from abt_api.container import Services
from abt_api.errors import (
    AppConfigError,
    AppError,
    ConflictError,
    InvalidRequestError,
    NotFoundError,
)
from abt_api.files import DataLayout
from abt_api.jobs import JobRunner
from abt_api.routers import books, review
from abt_api.routers import settings as settings_routes
from abt_api.services.documents import BookLocks
from abt_api.services.export import ExportService
from abt_api.services.glossary import GlossaryService
from abt_api.services.profiles import ProfileStore
from abt_api.services.review import ReviewService
from abt_api.services.translation import TranslatorFactory
from abt_api.services.uploads import UploadService
from abt_api.settings import AppSettings, load_app_settings
from abt_rendering.errors import RenderError
from abt_rendering.settings import load_render_settings
from abt_storage.db import make_engine, make_session_factory
from abt_translation.errors import ProviderError, TranslationError
from abt_translation.settings import load_translation_settings

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
_SQLITE_URL = "sqlite:///{path}"
_STATUS_BY_ERROR: list[tuple[type[Exception], int]] = [
    (NotFoundError, 404),
    (ConflictError, 409),
    (InvalidRequestError, 400),
    (ProviderError, 502),
    (TranslationError, 500),
    (RenderError, 500),
    (AppError, 500),
]


def build_services(settings: AppSettings) -> Services:
    """Create the services of the application.

    Args:
        settings: Application settings.

    Returns:
        Services with a job runner that is not started yet.

    Raises:
        TranslationConfigError: If ``translation.yaml`` is invalid.
        RenderConfigError: If ``render.yaml`` is invalid.
    """
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = make_engine(_SQLITE_URL.format(path=settings.data_dir / settings.database_file))
    sessions = make_session_factory(engine)
    layout = DataLayout(settings.data_dir)
    locks = BookLocks()
    profiles = ProfileStore(sessions, settings)
    translators = TranslatorFactory(sessions, layout, profiles, load_translation_settings(None))
    render_settings = load_render_settings(None)
    exporter = ExportService(render_settings, settings.render)
    runner = JobRunner(sessions, layout, settings, translators, exporter, locks)
    return Services(
        settings=settings,
        sessions=sessions,
        layout=layout,
        profiles=profiles,
        uploads=UploadService(layout, settings),
        translators=translators,
        exporter=exporter,
        review=ReviewService(sessions, layout, locks, translators, render_settings),
        glossary=GlossaryService(sessions),
        runner=runner,
    )


def create_app(settings: AppSettings, serve_web: bool) -> FastAPI:
    """Create the web application.

    Args:
        settings: Application settings.
        serve_web: Whether the built web UI is served at ``/``.

    Returns:
        FastAPI application whose job runner starts with the application.

    Raises:
        AppConfigError: If ``serve_web`` is set and the web UI has not been built.
    """
    app_services = build_services(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        app_services.runner.start()
        yield
        app_services.runner.close()

    app = FastAPI(title="AI Book Translator", lifespan=lifespan)
    app.state.services = app_services

    async def handle(_request: Request, exc: Exception) -> JSONResponse:
        status = next(code for kind, code in _STATUS_BY_ERROR if isinstance(exc, kind))
        return JSONResponse(status_code=status, content={"detail": str(exc)})

    for kind, _code in _STATUS_BY_ERROR:
        app.add_exception_handler(kind, handle)
    app.include_router(books.router)
    app.include_router(review.router)
    app.include_router(settings_routes.router)
    if serve_web:
        index = settings.web_dist / "index.html"
        if not index.exists():
            raise AppConfigError(
                f"Web UI not built: {index} is missing. Run `pnpm build` in apps/web."
            )
        app.mount("/", StaticFiles(directory=settings.web_dist, html=True), name="web")
    return app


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
    logging.basicConfig(level=logging.INFO, format=_LOG_FORMAT, stream=sys.stderr)
    try:
        settings = load_app_settings(args.config)
        app = create_app(settings, serve_web=not args.no_web)
    except (AppConfigError, TranslationError, RenderError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    uvicorn.run(app, host=settings.server.host, port=settings.server.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
