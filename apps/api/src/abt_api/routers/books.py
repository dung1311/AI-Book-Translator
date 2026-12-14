"""Library, upload and job control endpoints."""

import json
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated, Any, cast

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, File, Header, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select

from abt_api.container import Services, services
from abt_api.jobs import ACTIVE_STATUSES
from abt_api.schemas import (
    BookCreate,
    BookOut,
    BookUpdate,
    LanguageOut,
    ModelChoice,
    OptionsOut,
    UploadOut,
)
from abt_contracts.events import API_ORIGIN, DocumentUploaded, make_event
from abt_contracts.ir.translation import Genre
from abt_library import keys
from abt_library.errors import ConflictError, InvalidRequestError, NotFoundError
from abt_library.services.documents import now
from abt_orchestration import JobStatus
from abt_storage.models import Book
from abt_storage.outbox import add_events

router = APIRouter(prefix="/api")
ServicesDep = Annotated[Services, Depends(services)]

_OUTPUT_FILES = {"book.pdf", "book.html", "review.html"}
_PDF_MEDIA = "application/pdf"
_PNG_MEDIA = "image/png"
_RESUMABLE = frozenset({JobStatus.PAUSED, JobStatus.CANCELLED, JobStatus.FAILED, JobStatus.DONE})


def _list_books(app: Services) -> list[BookOut]:
    """Return all books, newest first."""
    with app.infra.sessions() as session:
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
    return UploadOut.model_validate(info, from_attributes=True)


@router.get("/books")
def list_books(app: ServicesDep) -> list[BookOut]:
    """Return all books, newest first."""
    return _list_books(app)


@router.post("/books")
async def create_book(app: ServicesDep, request: BookCreate) -> BookOut:
    """Create a book from an upload and start its translation."""
    names = {option.name for option in app.settings.languages.options}
    if request.source_lang not in names:
        raise InvalidRequestError(f"Unknown source language {request.source_lang}")
    if not request.model.strip():
        raise InvalidRequestError("Choose a model in Settings first")
    info = await run_in_threadpool(app.uploads.info, request.upload_id)
    book_id = uuid.uuid4().hex
    await run_in_threadpool(app.uploads.adopt, request.upload_id, book_id)
    stamp = now()
    book = Book(
        id=book_id,
        title=request.title.strip() or Path(info.file_name).stem,
        author=request.author.strip(),
        file_name=info.file_name,
        size_bytes=info.size_bytes,
        source_sha256=info.sha256,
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
        source_ir_key=None,
        extractor_version=None,
        render_ir_key=None,
        render_id=None,
        workflow_id=None,
        web_research=request.web_research,
        review_glossary=request.review_glossary,
        prepared_at=None,
        created_at=stamp,
        updated_at=stamp,
    )
    uploaded = DocumentUploaded(
        title=book.title,
        author=book.author,
        file_name=book.file_name,
        page_count=book.page_count,
        genre=book.genre,
        source_lang=book.source_lang,
    )
    with app.infra.sessions.begin() as session:
        session.add(book)
        add_events(session, [make_event(uploaded, book_id, API_ORIGIN)])
    await app.jobs.start_book(book)
    return app.book_out(app.book(book_id), now())


@router.get("/books/{book_id}")
def get_book(app: ServicesDep, book_id: str) -> BookOut:
    """Return one book."""
    return app.book_out(app.book(book_id), now())


@router.patch("/books/{book_id}")
async def change_model(app: ServicesDep, book_id: str, request: BookUpdate) -> BookOut:
    """Change the model of a book; batches of a running job not yet started use it."""
    if not request.model.strip():
        raise InvalidRequestError("Model must not be empty")
    app.book(book_id)
    app.books.update(book_id, profile=request.profile, model=request.model.strip())
    await app.jobs.set_profile(app.book(book_id))
    return app.book_out(app.book(book_id), now())


@router.delete("/books/{book_id}", status_code=204)
async def delete_book(app: ServicesDep, book_id: str) -> None:
    """Stop the job of a book and delete the book with its files."""
    book = app.book(book_id)
    await app.jobs.terminate(book)
    with app.infra.sessions.begin() as session:
        row = session.get(Book, book_id)
        if row is not None:
            session.delete(row)
    await run_in_threadpool(app.infra.store.delete_prefix, keys.book_prefix(book_id))
    app.infra.events.publish(book_id)


@router.post("/books/{book_id}/pause")
async def pause(app: ServicesDep, book_id: str) -> BookOut:
    """Pause the job of a book."""
    book = app.book(book_id)
    if book.status not in ACTIVE_STATUSES:
        raise ConflictError("The job is not running")
    await app.jobs.pause(book)
    return app.book_out(app.book(book_id), now())


@router.post("/books/{book_id}/cancel")
async def cancel(app: ServicesDep, book_id: str) -> BookOut:
    """Cancel the job of a book."""
    book = app.book(book_id)
    if book.status not in ACTIVE_STATUSES:
        raise ConflictError("The job is not running")
    await app.jobs.cancel(book)
    return app.book_out(app.book(book_id), now())


@router.post("/books/{book_id}/resume")
async def resume(app: ServicesDep, book_id: str) -> BookOut:
    """Resume a paused job, or run the pipeline of a stopped or finished book again."""
    book = app.book(book_id)
    if book.status not in _RESUMABLE:
        raise ConflictError("The job is already queued or running")
    await app.jobs.resume(book)
    return app.book_out(app.book(book_id), now())


@router.post("/books/{book_id}/extract-again")
async def extract_again(app: ServicesDep, book_id: str) -> BookOut:
    """Extract a stopped or finished book again and run its pipeline; edits are kept."""
    await app.jobs.extract_again(app.book(book_id))
    return app.book_out(app.book(book_id), now())


def _object_file(
    app: Services, key: str, media_type: str, filename: str | None = None
) -> FileResponse:
    """Return a response serving the local copy of an immutable object."""
    return FileResponse(app.infra.objects.path(key), media_type=media_type, filename=filename)


@router.get("/books/{book_id}/source.pdf")
async def source_pdf(app: ServicesDep, book_id: str) -> FileResponse:
    """Return the uploaded PDF of a book."""
    app.book(book_id)
    return await run_in_threadpool(_object_file, app, keys.source_pdf(book_id), _PDF_MEDIA)


@router.get("/books/{book_id}/thumbnail.png")
async def thumbnail(app: ServicesDep, book_id: str) -> FileResponse:
    """Return the cover thumbnail of a book."""
    app.book(book_id)
    return await run_in_threadpool(_object_file, app, keys.thumbnail(book_id), _PNG_MEDIA)


@router.get("/books/{book_id}/output/{name}")
async def output_file(
    app: ServicesDep, book_id: str, name: str, download: bool = False
) -> FileResponse:
    """Return an output file of the current render of a book."""
    book = app.book(book_id)
    if name not in _OUTPUT_FILES or book.render_id is None:
        raise NotFoundError(f"{name} not found")
    key = keys.render_output(book_id, book.render_id, name)
    filename = f"{book.title} (tiếng Việt){Path(name).suffix}" if download else None
    media = _PDF_MEDIA if name.endswith(".pdf") else "text/html"
    return await run_in_threadpool(_object_file, app, key, media, filename)


@router.get("/events")
async def events(
    app: ServicesDep,
    request: Request,
    last_event_id: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Stream the library as server-sent events after every change notification.

    The first event is the current library. Later events follow the entries of the
    Redis library stream; a reconnecting client resumes after ``Last-Event-ID``.
    """
    settings = app.settings.events
    client = aioredis.Redis.from_url(
        app.settings.infrastructure.redis_url,
        decode_responses=True,
        socket_timeout=settings.read_timeout_s,
    )

    async def snapshot(entry_id: str) -> str:
        books = await run_in_threadpool(_list_books, app)
        payload = json.dumps([book.model_dump(mode="json") for book in books])
        return f"id: {entry_id}\nevent: books\ndata: {payload}\n\n"

    async def stream() -> AsyncIterator[str]:
        try:
            newest = cast("list[Any]", await client.xrevrange(settings.stream, count=1))
            cursor: str = last_event_id or (str(newest[0][0]) if newest else "0-0")
            yield await snapshot(cursor)
            while not await request.is_disconnected():
                reply = cast(
                    "list[Any] | None",
                    await client.xread({settings.stream: cursor}, block=settings.block_ms),
                )
                entries = [entry for _name, items in reply or [] for entry in items]
                if not entries:
                    yield ": keepalive\n\n"
                    continue
                cursor = str(entries[-1][0])
                yield await snapshot(cursor)
        finally:
            await client.aclose()

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )
