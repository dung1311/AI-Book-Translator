"""Proposed block translations that the user accepts or rejects."""

import json
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from abt_contracts.ir.translation import BlockTranslation, RenderDocument, TranslationStatus
from abt_library.errors import NotFoundError
from abt_library.services.documents import RETRANSLATE, BookStore, now, replace_translations
from abt_storage.models import BlockRevision, RevisionProposal


@dataclass(frozen=True)
class Proposal:
    """A proposal with the block it changes.

    Attributes:
        id: Proposal identifier.
        block_id: Block identifier.
        page: First page of the block.
        source: Source text of the block.
        previous_text: Translation when the proposal was made.
        current_text: Translation now.
        translation: Proposed translation.
        note: Description of the change.
        stale: Whether the translation changed since the proposal was made.
    """

    id: int
    block_id: str
    page: int
    source: str
    previous_text: str | None
    current_text: str | None
    translation: BlockTranslation
    note: str
    stale: bool


@dataclass(frozen=True)
class Decision:
    """Outcome of accepting proposals.

    Attributes:
        applied: Proposals written into the render IR.
        stale: Proposals kept because their block changed since they were made.
    """

    applied: int
    stale: int


def _translation(row: RevisionProposal) -> BlockTranslation:
    """Return the proposed translation of a proposal row."""
    return BlockTranslation.model_validate_json(json.dumps(row.translation))


class ProposalStore:
    """Store, list, accept and reject proposed block translations."""

    def __init__(self, sessions: sessionmaker[Session], books: BookStore) -> None:
        """Create the store.

        Args:
            sessions: Database session factory.
            books: Book store.
        """
        self._sessions = sessions
        self._books = books

    def store(
        self,
        book_id: str,
        document: RenderDocument,
        results: dict[str, BlockTranslation],
        note: str,
    ) -> None:
        """Record new proposals, replacing earlier proposals of the same blocks.

        Translations that are not ``translated`` or equal the current translation are
        skipped.

        Args:
            book_id: Book identifier.
            document: Current render IR of the book.
            results: Proposed translation per block id.
            note: Description of the change.
        """
        current = {block.id: block.translation for block in document.blocks}
        stamp = now()
        with self._sessions.begin() as session:
            for block_id, translation in results.items():
                before = current.get(block_id)
                if translation.status != TranslationStatus.TRANSLATED or (
                    before is not None
                    and (translation.text, translation.cells) == (before.text, before.cells)
                ):
                    continue
                values = {
                    "previous_text": None if before is None else before.text,
                    "translation": translation.model_dump(mode="json"),
                    "note": note,
                    "created_at": stamp,
                }
                session.execute(
                    insert(RevisionProposal)
                    .values(book_id=book_id, block_id=block_id, **values)
                    .on_conflict_do_update(
                        index_elements=[RevisionProposal.book_id, RevisionProposal.block_id],
                        set_=values,
                    )
                )

    def _rows(self, book_id: str, ids: list[int] | None) -> list[RevisionProposal]:
        """Return proposals of a book, all or by identifier, oldest first."""
        query = select(RevisionProposal).where(RevisionProposal.book_id == book_id)
        if ids is not None:
            query = query.where(RevisionProposal.id.in_(ids))
        with self._sessions() as session:
            return list(session.scalars(query.order_by(RevisionProposal.id)))

    def count(self, book_id: str) -> int:
        """Return the number of proposals of a book."""
        return len(self._rows(book_id, None))

    def pending(self, book_id: str) -> list[Proposal]:
        """Return the proposals of a book in reading order with their blocks.

        Proposals of blocks missing from the render IR are left out.
        """
        rows = {row.block_id: row for row in self._rows(book_id, None)}
        if not rows:
            return []
        document = self._books.render_document(self._books.get(book_id))
        proposals = []
        for block in document.blocks:
            row = rows.get(block.id)
            if row is None:
                continue
            proposals.append(
                Proposal(
                    id=row.id,
                    block_id=block.id,
                    page=block.layout.boxes[0].page,
                    source=block.text,
                    previous_text=row.previous_text,
                    current_text=block.translation.text,
                    translation=_translation(row),
                    note=row.note,
                    stale=row.previous_text != block.translation.text,
                )
            )
        return proposals

    def accept(self, book_id: str, ids: list[int], correlation_id: str) -> Decision:
        """Write proposals into the render IR and delete them.

        A proposal whose block translation changed since it was made is kept.

        Args:
            book_id: Book identifier.
            ids: Proposal identifiers.
            correlation_id: Origin of the change events.

        Returns:
            Numbers of applied and kept proposals.

        Raises:
            NotFoundError: If the book has no render IR.
        """
        rows = self._rows(book_id, ids)
        applied: list[RevisionProposal] = []
        revisions: list[BlockRevision] = []
        stamp = now()

        def update(current: RenderDocument | None) -> RenderDocument:
            if current is None:
                raise NotFoundError(f"Book {book_id} has no translation yet")
            texts = {block.id: block.translation.text for block in current.blocks}
            results: dict[str, BlockTranslation] = {}
            for row in rows:
                if row.block_id in texts and texts[row.block_id] == row.previous_text:
                    translation = _translation(row)
                    results[row.block_id] = translation
                    applied.append(row)
                    revisions.append(
                        BlockRevision(
                            book_id=book_id,
                            block_id=row.block_id,
                            kind=RETRANSLATE,
                            previous_text=row.previous_text,
                            text=translation.text,
                            note=row.note,
                            created_at=stamp,
                        )
                    )
            return replace_translations(current, results)

        if rows:
            self._books.write_render(book_id, update, revisions, correlation_id)
        self.reject(book_id, [row.id for row in applied])
        return Decision(applied=len(applied), stale=len(rows) - len(applied))

    def reject(self, book_id: str, ids: list[int]) -> None:
        """Delete proposals of a book."""
        if not ids:
            return
        with self._sessions.begin() as session:
            session.execute(
                delete(RevisionProposal).where(
                    RevisionProposal.book_id == book_id, RevisionProposal.id.in_(ids)
                )
            )
