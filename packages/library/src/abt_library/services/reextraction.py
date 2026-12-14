"""Moving block-keyed records of a book to the blocks of a new extraction."""

from collections import defaultdict
from dataclasses import dataclass

import regex
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from abt_contracts.ir.book import Block, BookDocument
from abt_storage.models import BlockRevision, MemoryEntry

_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")
_SPACE = regex.compile(r"\s+")
DETACHED_PREFIX = "detached-"


@dataclass(frozen=True)
class Remapping:
    """Outcome of moving records to new block ids.

    Attributes:
        moved_blocks: Old blocks whose records now belong to a new block.
        detached_blocks: Old blocks with revisions but no matching new block; their
            revisions keep the old id behind ``DETACHED_PREFIX``.
    """

    moved_blocks: int
    detached_blocks: int


def _content(block: Block) -> str:
    """Return the comparable text of a block: tags removed, spaces collapsed."""
    if block.table is not None:
        text = " ".join(cell.text for row in block.table.rows for cell in row)
    else:
        text = block.text
    return _SPACE.sub(" ", _TAG.sub("", text)).strip()


def match_blocks(old: BookDocument, new: BookDocument) -> dict[str, str]:
    """Map old block ids to new block ids with the same type and comparable text.

    Among several new blocks with the same text, the one whose relative position in
    the book is closest to the old block's is chosen; each new block is used once.
    Blocks without text are not matched.

    Args:
        old: Previous source document.
        new: New source document.

    Returns:
        New block id per matched old block id.
    """
    candidates: dict[tuple[str, str], list[tuple[float, str]]] = defaultdict(list)
    new_total = max(1, len(new.blocks) - 1)
    for index, block in enumerate(new.blocks):
        content = _content(block)
        if content:
            candidates[(block.type.value, content)].append((index / new_total, block.id))
    old_total = max(1, len(old.blocks) - 1)
    used: set[str] = set()
    mapping: dict[str, str] = {}
    for index, block in enumerate(old.blocks):
        options = [
            (abs(position - index / old_total), block_id)
            for position, block_id in candidates.get((block.type.value, _content(block)), [])
            if block_id not in used
        ]
        if options:
            _distance, block_id = min(options)
            mapping[block.id] = block_id
            used.add(block_id)
    return mapping


def remap_records(session: Session, book_id: str, mapping: dict[str, str]) -> Remapping:
    """Move the revisions and memory entries of a book to new block ids.

    Revisions of unmatched blocks are kept under ``DETACHED_PREFIX`` plus the old id;
    memory entries of unmatched blocks are deleted.

    Args:
        session: Database session inside a transaction.
        book_id: Book identifier.
        mapping: New block id per old block id.

    Returns:
        Counts of moved and detached blocks.
    """
    revisions = session.scalars(
        select(BlockRevision).where(
            BlockRevision.book_id == book_id,
            BlockRevision.block_id.not_like(f"{DETACHED_PREFIX}%"),
        )
    ).all()
    moved: set[str] = set()
    detached: set[str] = set()
    for revision in revisions:
        old_id = revision.block_id
        if old_id in mapping:
            revision.block_id = mapping[old_id]
            moved.add(old_id)
        else:
            revision.block_id = f"{DETACHED_PREFIX}{old_id}"
            detached.add(old_id)
    entries = session.scalars(select(MemoryEntry).where(MemoryEntry.book_id == book_id)).all()
    stale = [entry.id for entry in entries if entry.block_id not in mapping]
    if stale:
        session.execute(delete(MemoryEntry).where(MemoryEntry.id.in_(stale)))
    session.flush()
    for entry in entries:
        if entry.id not in stale:
            entry.block_id = f"{DETACHED_PREFIX}{entry.block_id}"
    session.flush()
    for entry in entries:
        if entry.id not in stale:
            old_id = entry.block_id.removeprefix(DETACHED_PREFIX)
            entry.block_id = mapping[old_id]
            moved.add(old_id)
    return Remapping(moved_blocks=len(moved), detached_blocks=len(detached))
