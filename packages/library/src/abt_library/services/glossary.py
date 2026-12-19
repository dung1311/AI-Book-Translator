"""Glossary terms of a book and the blocks they affect."""

from bisect import bisect_right
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from abt_contracts.ir.translation import RenderBlock, RenderDocument
from abt_library.errors import ConflictError, InvalidRequestError, NotFoundError
from abt_library.services.documents import now
from abt_storage.models import GlossaryTerm
from abt_translation.prompts import plain_text, term_pattern

_BLOCK_SEPARATOR = "\n\n"
MANUAL_ORIGIN = "manual"
AUTO_ORIGIN = "auto"
TERM_KIND = "term"


@dataclass(frozen=True)
class AffectedBlock:
    """Block whose source contains a glossary term.

    Attributes:
        block_id: Block identifier.
        page: 1-based page of the block's first region.
        source: Source text without placeholder tags.
        translation: Current translation without placeholder tags, or ``None``.
        manual: Whether the current translation is a manual edit.
    """

    block_id: str
    page: int
    source: str
    translation: str | None
    manual: bool


def _source_texts(block: RenderBlock) -> list[str]:
    """Return the source texts of a block: its text, or its table cell texts."""
    if block.table is not None:
        return [cell.text for row in block.table.rows for cell in row]
    return [block.text]


def affected_blocks(
    document: RenderDocument, term: str, manual: set[str], suffix: str
) -> list[AffectedBlock]:
    """Return the translated or failed blocks whose source contains a term.

    Args:
        document: Render document.
        term: Source term.
        manual: Ids of manually edited blocks.
        suffix: Regex of an optional word ending the term may carry, or ``""``.

    Returns:
        Affected blocks in reading order.
    """
    pattern = term_pattern(term, suffix)
    found: list[AffectedBlock] = []
    for block in document.blocks:
        if block.translation.status == "skipped":
            continue
        texts = [plain_text(text) for text in _source_texts(block)]
        if not any(pattern.search(text) for text in texts):
            continue
        translation = block.translation.text
        found.append(
            AffectedBlock(
                block_id=block.id,
                page=block.layout.boxes[0].page,
                source=" ".join(texts),
                translation=None if translation is None else plain_text(translation),
                manual=block.id in manual,
            )
        )
    return found


def term_block_counts(document: RenderDocument, terms: list[str], suffix: str) -> list[int]:
    """Return the number of translated or failed blocks whose source contains each term.

    Each count equals the length of ``affected_blocks`` for the same term; blocks are
    located with a case-folded substring search over the whole book before the term
    pattern is checked on them.

    Args:
        document: Render document.
        terms: Source terms.
        suffix: Regex of an optional word ending a term may carry, or ``""``.

    Returns:
        Block count per term, in the order of ``terms``.
    """
    sources = [
        [plain_text(text) for text in _source_texts(block)]
        for block in document.blocks
        if block.translation.status != "skipped"
    ]
    folded = [_BLOCK_SEPARATOR.join(texts).casefold() for texts in sources]
    starts: list[int] = []
    offset = 0
    for text in folded:
        starts.append(offset)
        offset += len(text) + len(_BLOCK_SEPARATOR)
    book = _BLOCK_SEPARATOR.join(folded)
    counts: list[int] = []
    for term in terms:
        needle = term.casefold()
        candidates: set[int] = set()
        position = book.find(needle) if needle else -1
        while position >= 0:
            candidates.add(bisect_right(starts, position) - 1)
            position = book.find(needle, position + 1)
        pattern = term_pattern(term, suffix)
        counts.append(
            sum(1 for index in candidates if any(pattern.search(text) for text in sources[index]))
        )
    return counts


class GlossaryService:
    """Store glossary terms of books."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        """Create the service.

        Args:
            sessions: Database session factory.
        """
        self._sessions = sessions

    def terms(self, book_id: str) -> list[GlossaryTerm]:
        """Return the terms of a book ordered by source term."""
        with self._sessions() as session:
            return list(
                session.scalars(
                    select(GlossaryTerm)
                    .where(GlossaryTerm.book_id == book_id)
                    .order_by(GlossaryTerm.source)
                )
            )

    def save(self, book_id: str, source: str, target: str) -> GlossaryTerm:
        """Create a term or change the translation of an existing term.

        Args:
            book_id: Book identifier.
            source: Source term.
            target: Required translation.

        Returns:
            The stored term.

        Raises:
            InvalidRequestError: If a field is empty.
            ConflictError: If the term was created concurrently.
        """
        source, target = source.strip(), target.strip()
        if not source or not target:
            raise InvalidRequestError("Term and translation must not be empty")
        stamp = now()
        try:
            with self._sessions.begin() as session:
                term = session.scalars(
                    select(GlossaryTerm).where(
                        GlossaryTerm.book_id == book_id, GlossaryTerm.source == source
                    )
                ).one_or_none()
                if term is None:
                    term = GlossaryTerm(
                        book_id=book_id,
                        source=source,
                        target=target,
                        kind=TERM_KIND,
                        origin=MANUAL_ORIGIN,
                        created_at=stamp,
                        updated_at=stamp,
                    )
                    session.add(term)
                else:
                    term.target = target
                    term.origin = MANUAL_ORIGIN
                    term.updated_at = stamp
        except IntegrityError as exc:
            raise ConflictError(f"Term {source} already exists") from exc
        return term

    def delete(self, book_id: str, term_id: int) -> None:
        """Delete a term.

        Raises:
            NotFoundError: If the term does not exist in the book.
        """
        with self._sessions.begin() as session:
            term = session.get(GlossaryTerm, term_id)
            if term is None or term.book_id != book_id:
                raise NotFoundError(f"Term {term_id} not found")
            session.delete(term)
