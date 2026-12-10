"""Library, upload and job control endpoints."""

import asyncio
import json
import shutil
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select

from abt_api.container import Services, services
from abt_api.errors import ConflictError, InvalidRequestError, NotFoundError
from abt_api.jobs import ACTIVE_STATUSES, JobStatus, Task, TaskKind
from abt_api.schemas import (
    BookCreate,
    BookOut,
    BookUpdate,
    LanguageOut,
    ModelChoice,
    OptionsOut,
    UploadOut,
)
from abt_api.services.documents import now
from abt_contracts.ir.translation import Genre
from abt_storage.models import Book

router = APIRouter(prefix="/api")

ServicesDep = Annotated[Services, Depends(services)]

_OUTPUT_FILES = {"book.pdf", "book.html", "review.html"}
_PDF_MEDIA = "application/pdf"
_KEEPALIVE_S = 15.0
_RESUMABLE = frozenset({JobStatus.PAUSED, JobStatus.CANCELLED, JobStatus.FAILED, JobStatus.DONE})


def _list_books(app: Services) -> list[BookOut]:
    """Return all books, newest first."""
    with app.sessions() as session:
        books = session.scalars(select(Book).order_by(Book.created_at.desc())).all()
    stamp = now()
    return [app.book_out(book, stamp) for book in books]


@router.get("/options")
def options(app: ServicesDep) -> OptionsOut:
    """Return the choices of the Add book dialog."""
    state = app.profiles.load()
    models = [
        ModelChoice(
            profile="local",
            label=app.profiles.label("local"),
            model=app.profiles.endpoint("local").model,
        )
    ]
    if state.cloud.base_url and state.cloud.model:
        models.append(ModelChoice(profile="cloud", label="Cloud API", model=state.cloud.model))
    languages = app.settings.languages
    return OptionsOut(
        languages=[LanguageOut(name=o.name, label=o.label) for o in languages.options],
        default_language=languages.default,
        models=models,
        default_profile=state.default_profile,
    )


@router.post("/uploads")
def upload(app: ServicesDep, file: Annotated[UploadFile, File()]) -> UploadOut:
    """Store an uploaded PDF and return its facts."""
    info = app.uploads.store(file.file, file.filename or "book.pdf")
    return UploadOut(**info.__dict__)


@router.get("/books")
def list_books(app: ServicesDep) -> list[BookOut]:
    """Return all books, newest first."""
    return _list_books(app)


@router.post("/books")
def create_book(app: ServicesDep, request: BookCreate) -> BookOut:
    """Create a book from an upload and queue its translation."""
    names = {option.name for option in app.settings.languages.options}
    if request.source_lang not in names:
        raise InvalidRequestError(f"Unknown source language {request.source_lang}")
    if not request.model.strip():
        raise InvalidRequestError("Choose a model in Settings first")
    info = app.uploads.info(request.upload_id)
    book_id = uuid.uuid4().hex
    files = app.layout.book(book_id)
    app.uploads.adopt(request.upload_id, files.source_pdf, files.thumbnail)
    stamp = now()
    book = Book(
        id=book_id,
        title=request.title.strip() or Path(info.file_name).stem,
        author=request.author.strip(),
        file_name=info.file_name,
        size_bytes=info.size_bytes,
        page_count=info.page_count,
        has_text_layer=info.has_text_layer,
        genre=Genre(request.genre).value,
        source_lang=request.source_lang,
        profile=request.profile,
        model=request.model.strip(),
        status=JobStatus.QUEUED,
        step=None,
        progress_done=0,
        progress_total=0,
        step_started_at=None,
        message="",
        translated_count=0,
        failed_count=0,
        review_count=0,
        created_at=stamp,
        updated_at=stamp,
    )
    with app.sessions.begin() as session:
        session.add(book)
    app.runner.submit(Task(book_id, TaskKind.PIPELINE))
    return app.book_out(app.book(book_id), now())


@router.get("/books/{book_id}")
def get_book(app: ServicesDep, book_id: str) -> BookOut:
    """Return one book."""
    return app.book_out(app.book(book_id), now())


@router.patch("/books/{book_id}")
def change_model(app: ServicesDep, book_id: str, request: BookUpdate) -> BookOut:
    """Change the model of a book; a running or queued job restarts with it."""
    if not request.model.strip():
        raise InvalidRequestError("Model must not be empty")
    with app.sessions.begin() as session:
        book = session.get(Book, book_id)
        if book is None:
            raise NotFoundError(f"Book {book_id} not found")
        book.profile = request.profile
        book.model = request.model.strip()
        book.updated_at = now()
        active = book.status in ACTIVE_STATUSES
    if active:
        app.runner.restart(book_id)
    return app.book_out(app.book(book_id), now())


@router.delete("/books/{book_id}", status_code=204)
def delete_book(app: ServicesDep, book_id: str) -> None:
    """Stop the job of a book and delete the book with its files."""
    app.book(book_id)
    app.runner.remove(book_id)
    with app.sessions.begin() as session:
        book = session.get(Book, book_id)
        if book is not None:
            session.delete(book)
    shutil.rmtree(app.layout.book(book_id).root, ignore_errors=True)


@router.post("/books/{book_id}/pause")
def pause(app: ServicesDep, book_id: str) -> BookOut:
    """Pause the job of a book."""
    book = app.book(book_id)
    if book.status not in ACTIVE_STATUSES:
        raise ConflictError("The job is not running")
    app.runner.pause(book_id)
    return app.book_out(app.book(book_id), now())


@router.post("/books/{book_id}/cancel")
def cancel(app: ServicesDep, book_id: str) -> BookOut:
    """Cancel the job of a book."""
    book = app.book(book_id)
    if book.status not in ACTIVE_STATUSES:
        raise ConflictError("The job is not running")
    app.runner.cancel(book_id)
    return app.book_out(app.book(book_id), now())


@router.post("/books/{book_id}/resume")
def resume(app: ServicesDep, book_id: str) -> BookOut:
    """Queue the pipeline of a paused, cancelled, failed or finished book again."""
    book = app.book(book_id)
    if book.status not in _RESUMABLE or app.runner.is_busy(book_id):
        raise ConflictError("The job is already queued or running")
    app.runner.submit(Task(book_id, TaskKind.PIPELINE))
    return app.book_out(app.book(book_id), now())


@router.get("/books/{book_id}/source.pdf")
def source_pdf(app: ServicesDep, book_id: str) -> FileResponse:
    """Return the uploaded PDF of a book."""
    app.book(book_id)
    return FileResponse(app.layout.book(book_id).source_pdf, media_type=_PDF_MEDIA)


@router.get("/books/{book_id}/thumbnail.png")
def thumbnail(app: ServicesDep, book_id: str) -> FileResponse:
    """Return the cover thumbnail of a book."""
    app.book(book_id)
    return FileResponse(app.layout.book(book_id).thumbnail, media_type="image/png")


@router.get("/books/{book_id}/output/{name}")
def output_file(app: ServicesDep, book_id: str, name: str, download: bool = False) -> FileResponse:
    """Return a rendered output file of a book."""
    book = app.book(book_id)
    path = app.layout.book(book_id).export_dir / name
    if name not in _OUTPUT_FILES or not path.exists():
        raise NotFoundError(f"{name} not found")
    filename = f"{book.title} (tiếng Việt){path.suffix}" if download else None
    return FileResponse(path, filename=filename)


@router.get("/events")
async def events(app: ServicesDep, request: Request) -> StreamingResponse:
    """Stream the library as server-sent events whenever it changes."""

    async def stream() -> AsyncIterator[str]:
        last = ""
        idle = 0.0
        interval = app.settings.events.poll_interval_s
        while not await request.is_disconnected():
            books = await run_in_threadpool(_list_books, app)
            payload = json.dumps([book.model_dump(mode="json") for book in books])
            if payload != last:
                last = payload
                idle = 0.0
                yield f"event: books\ndata: {payload}\n\n"
            elif idle >= _KEEPALIVE_S:
                idle = 0.0
                yield ": keepalive\n\n"
            await asyncio.sleep(interval)
            idle += interval

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )
