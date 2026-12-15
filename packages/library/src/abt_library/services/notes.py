"""Translation notes of a book: profile, generated glossary and forms of address."""

import dataclasses

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from abt_contracts.ir.translation import AddressEntry, BookNotes
from abt_library.errors import ConflictError, InvalidRequestError, NotFoundError
from abt_library.services.documents import now
from abt_library.services.glossary import AUTO_ORIGIN, MANUAL_ORIGIN
from abt_library.services.preparation import Brief, Character, Preparation, Source
from abt_storage.models import AddressTerm, BookBrief, BookProfile, GlossaryTerm


def _brief(summary: str, characters: list[dict], sources: list[dict]) -> Brief:
    """Build a brief from stored JSON lists."""
    return Brief(
        summary=summary,
        characters=[Character(**item) for item in characters],
        sources=[Source(**item) for item in sources],
    )


class NotesStore:
    """Read and change the translation notes of books."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        """Create the store.

        Args:
            sessions: Database session factory.
        """
        self._sessions = sessions

    def profile(self, book_id: str) -> BookProfile | None:
        """Return the preparation profile of a book, or ``None`` before preparation."""
        with self._sessions() as session:
            return session.get(BookProfile, book_id)

    def address(self, book_id: str) -> list[AddressTerm]:
        """Return the forms of address of a book ordered by speaker, listener and chapter."""
        with self._sessions() as session:
            return list(
                session.scalars(
                    select(AddressTerm)
                    .where(AddressTerm.book_id == book_id)
                    .order_by(AddressTerm.speaker, AddressTerm.listener, AddressTerm.from_chapter)
                )
            )

    def book_notes(self, book_id: str) -> BookNotes | None:
        """Return the notes sent with translation batches, or ``None`` when empty."""
        profile = self.profile(book_id)
        entries = [
            AddressEntry(
                speaker=row.speaker,
                listener=row.listener,
                self_term=row.self_term,
                other_term=row.other_term,
                from_chapter=row.from_chapter,
            )
            for row in self.address(book_id)
        ]
        if profile is None and not entries:
            return None
        return BookNotes(
            summary=profile.summary if profile else "",
            style=profile.style if profile else "",
            address=entries,
        )

    def cached_brief(self, identity: str) -> Brief | None:
        """Return a web brief stored for a book identity, or ``None``."""
        with self._sessions() as session:
            row = session.get(BookBrief, identity)
            if row is None:
                return None
            return _brief(row.summary, row.characters, row.sources)

    def store_brief(self, identity: str, brief: Brief) -> None:
        """Store a web brief for a book identity, replacing an earlier one."""
        with self._sessions.begin() as session:
            row = session.get(BookBrief, identity)
            if row is None:
                row = BookBrief(identity=identity, created_at=now())
                session.add(row)
            row.summary = brief.summary
            row.characters = [dataclasses.asdict(item) for item in brief.characters]
            row.sources = [dataclasses.asdict(item) for item in brief.sources]
            row.created_at = now()

    def manual_terms(self, book_id: str) -> set[str]:
        """Return the folded source terms entered by the user."""
        with self._sessions() as session:
            return {
                term.casefold()
                for term in session.scalars(
                    select(GlossaryTerm.source).where(
                        GlossaryTerm.book_id == book_id, GlossaryTerm.origin == MANUAL_ORIGIN
                    )
                )
            }

    def save_preparation(self, book_id: str, result: Preparation) -> None:
        """Replace the generated notes of a book; entries made by the user are kept.

        Args:
            book_id: Book identifier.
            result: Preparation result.
        """
        stamp = now()
        with self._sessions.begin() as session:
            profile = session.get(BookProfile, book_id)
            if profile is None:
                profile = BookProfile(book_id=book_id)
                session.add(profile)
            profile.summary = result.brief.summary
            profile.style = result.style
            profile.characters = [dataclasses.asdict(item) for item in result.brief.characters]
            profile.sources = [dataclasses.asdict(item) for item in result.brief.sources]
            profile.research_message = result.research_message
            profile.updated_at = stamp
            session.execute(
                delete(GlossaryTerm).where(
                    GlossaryTerm.book_id == book_id, GlossaryTerm.origin == AUTO_ORIGIN
                )
            )
            manual = {
                source.casefold()
                for source in session.scalars(
                    select(GlossaryTerm.source).where(GlossaryTerm.book_id == book_id)
                )
            }
            for term in result.terms:
                if term.source.casefold() in manual:
                    continue
                manual.add(term.source.casefold())
                session.add(
                    GlossaryTerm(
                        book_id=book_id,
                        source=term.source,
                        target=term.target,
                        kind=term.kind,
                        origin=AUTO_ORIGIN,
                        created_at=stamp,
                        updated_at=stamp,
                    )
                )
            session.execute(
                delete(AddressTerm).where(
                    AddressTerm.book_id == book_id, AddressTerm.origin == AUTO_ORIGIN
                )
            )
            pairs = {
                (row.speaker, row.listener)
                for row in session.scalars(
                    select(AddressTerm).where(AddressTerm.book_id == book_id)
                )
            }
            for entry in result.address:
                if (entry.speaker, entry.listener) in pairs:
                    continue
                session.add(
                    AddressTerm(
                        book_id=book_id,
                        speaker=entry.speaker,
                        listener=entry.listener,
                        self_term=entry.self_term,
                        other_term=entry.other_term,
                        from_chapter=entry.from_chapter,
                        origin=AUTO_ORIGIN,
                        created_at=stamp,
                        updated_at=stamp,
                    )
                )

    def update_profile(self, book_id: str, summary: str, style: str) -> BookProfile:
        """Set the summary and style guide of a book.

        Returns:
            The stored profile.
        """
        with self._sessions.begin() as session:
            profile = session.get(BookProfile, book_id)
            if profile is None:
                profile = BookProfile(
                    book_id=book_id, characters=[], sources=[], research_message=""
                )
                session.add(profile)
            profile.summary = summary.strip()
            profile.style = style.strip()
            profile.updated_at = now()
        return profile

    def save_address(
        self,
        book_id: str,
        speaker: str,
        listener: str,
        self_term: str,
        other_term: str,
        from_chapter: int,
    ) -> AddressTerm:
        """Create or change a form of address entered by the user.

        Args:
            book_id: Book identifier.
            speaker: Speaking character.
            listener: Character spoken to.
            self_term: Word the speaker uses for themself.
            other_term: Word the speaker uses for the listener.
            from_chapter: First chapter the entry applies to; 0 for the whole book.

        Returns:
            The stored entry.

        Raises:
            InvalidRequestError: If a field is empty, both characters are the same or
                the chapter is negative.
            ConflictError: If the entry was created concurrently.
        """
        fields = [value.strip() for value in (speaker, listener, self_term, other_term)]
        if not all(fields):
            raise InvalidRequestError("Every field of a form of address is required")
        speaker, listener, self_term, other_term = fields
        if speaker.casefold() == listener.casefold():
            raise InvalidRequestError("Speaker and listener must be different characters")
        if from_chapter < 0:
            raise InvalidRequestError("The first chapter of a form of address cannot be negative")
        stamp = now()
        try:
            with self._sessions.begin() as session:
                row = session.scalars(
                    select(AddressTerm).where(
                        AddressTerm.book_id == book_id,
                        AddressTerm.speaker == speaker,
                        AddressTerm.listener == listener,
                        AddressTerm.from_chapter == from_chapter,
                    )
                ).one_or_none()
                if row is None:
                    row = AddressTerm(
                        book_id=book_id,
                        speaker=speaker,
                        listener=listener,
                        from_chapter=from_chapter,
                        created_at=stamp,
                    )
                    session.add(row)
                row.self_term = self_term
                row.other_term = other_term
                row.origin = MANUAL_ORIGIN
                row.updated_at = stamp
        except IntegrityError as exc:
            raise ConflictError(f"{speaker} -> {listener} already exists") from exc
        return row

    def delete_address(self, book_id: str, address_id: int) -> None:
        """Delete a form of address.

        Raises:
            NotFoundError: If the entry does not exist in the book.
        """
        with self._sessions.begin() as session:
            row = session.get(AddressTerm, address_id)
            if row is None or row.book_id != book_id:
                raise NotFoundError(f"Form of address {address_id} not found")
            session.delete(row)
