"""Translation notes endpoints: summary, style guide, glossary and forms of address."""

from typing import Annotated

from fastapi import APIRouter, Depends

from abt_api.container import Services, services
from abt_api.routers.review import glossary_out
from abt_api.schemas import (
    AddressIn,
    AddressOut,
    BookOut,
    CharacterOut,
    NotesIn,
    NotesOut,
    SourceOut,
)
from abt_library.services.documents import now
from abt_storage.models import AddressTerm

router = APIRouter(prefix="/api/books/{book_id}")
ServicesDep = Annotated[Services, Depends(services)]


def _address_out(row: AddressTerm) -> AddressOut:
    """Convert a form of address into its API model."""
    return AddressOut(
        id=row.id,
        speaker=row.speaker,
        listener=row.listener,
        self_term=row.self_term,
        other_term=row.other_term,
        from_chapter=row.from_chapter,
        origin=row.origin,
    )


@router.get("/notes")
def notes(app: ServicesDep, book_id: str) -> NotesOut:
    """Return the translation notes of a book."""
    book = app.book(book_id)
    profile = app.notes.profile(book_id)
    return NotesOut(
        book=app.book_out(book, now()),
        prepared=book.prepared_at is not None,
        summary=profile.summary if profile else "",
        style=profile.style if profile else "",
        characters=[CharacterOut(**item) for item in profile.characters] if profile else [],
        sources=[SourceOut(**item) for item in profile.sources] if profile else [],
        research_message=profile.research_message if profile else "",
        terms=glossary_out(app, book),
        address=[_address_out(row) for row in app.notes.address(book_id)],
    )


@router.put("/notes")
def save_notes(app: ServicesDep, book_id: str, request: NotesIn) -> NotesOut:
    """Save the summary and style guide of a book; later batches use them."""
    app.book(book_id)
    app.notes.update_profile(book_id, request.summary, request.style)
    return notes(app, book_id)


@router.post("/address")
def save_address(app: ServicesDep, book_id: str, request: AddressIn) -> AddressOut:
    """Create or change a form of address."""
    app.book(book_id)
    row = app.notes.save_address(
        book_id,
        request.speaker,
        request.listener,
        request.self_term,
        request.other_term,
        request.from_chapter,
    )
    return _address_out(row)


@router.delete("/address/{address_id}", status_code=204)
def delete_address(app: ServicesDep, book_id: str, address_id: int) -> None:
    """Delete a form of address."""
    app.book(book_id)
    app.notes.delete_address(book_id, address_id)


@router.post("/prepare")
async def prepare_again(app: ServicesDep, book_id: str) -> BookOut:
    """Generate the notes again and run the pipeline; entries made by the user are kept."""
    await app.jobs.prepare_again(app.book(book_id))
    return app.book_out(app.book(book_id), now())
