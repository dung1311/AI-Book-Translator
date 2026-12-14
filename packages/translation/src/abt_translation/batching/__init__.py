"""Translation items and their grouping into batches."""

from dataclasses import dataclass

import regex

from abt_contracts.ir.book import Block, BlockType
from abt_contracts.ir.translation import BatchingSettings

_HAS_WORD = regex.compile(r"\p{L}{2,}")
_INLINE_LATEX = regex.compile(r"\$[^$]+\$")
_MASK_PREFIX = "x"
_PLACEHOLDER_FREE = regex.compile(r"<x\d+/>")


@dataclass(frozen=True)
class Item:
    """One text sent to the model.

    Attributes:
        id: Item id used in the request; the block id, or ``<block id>.r<R>c<C>`` for a
            table cell.
        block_id: Id of the owning block.
        cell: ``(row, cell)`` indexes for a table cell, otherwise ``None``.
        text: Source text sent to the model; inline LaTeX of table cells is replaced by
            ``<xN/>`` placeholders.
        masked: LaTeX segments replaced by ``<x1/>``, ``<x2/>``, ... in order.
        chapter_start: Whether the item is a chapter heading.
    """

    id: str
    block_id: str
    cell: tuple[int, int] | None
    text: str
    masked: tuple[str, ...] = ()
    chapter_start: bool = False

    def unmask(self, translation: str) -> str:
        """Put the masked LaTeX segments back into a translation.

        Args:
            translation: Translation containing the item's ``<xN/>`` placeholders.

        Returns:
            Translation with every placeholder replaced by its LaTeX segment.
        """
        for number, segment in enumerate(self.masked, start=1):
            translation = translation.replace(f"<{_MASK_PREFIX}{number}/>", segment)
        return translation


def mask_latex(text: str) -> tuple[str, tuple[str, ...]]:
    """Replace inline ``$...$`` LaTeX segments with numbered placeholders.

    Args:
        text: Table cell text.

    Returns:
        Text with ``<x1/>``, ``<x2/>``, ... and the replaced segments in order.
    """
    segments: list[str] = []

    def replace(match: regex.Match[str]) -> str:
        segments.append(match.group(0))
        return f"<{_MASK_PREFIX}{len(segments)}/>"

    return _INLINE_LATEX.sub(replace, text), tuple(segments)


@dataclass(frozen=True)
class Batch:
    """Consecutive items translated in one request.

    Attributes:
        items: Items in reading order.
        context: Preceding source texts sent as reference only.
        chapter: Number of chapter headings before or at the batch's first item; 0 for
            text before the first chapter.
    """

    items: list[Item]
    context: list[str]
    chapter: int = 0


def collect_items(blocks: list[Block], translate_types: set[BlockType]) -> list[Item]:
    """List the texts to translate in reading order.

    Text blocks yield one item when their text is not empty. Tables yield one item per
    cell whose text, outside inline LaTeX, contains a word of at least two letters;
    inline LaTeX of such cells is masked.

    Args:
        blocks: Source blocks in reading order.
        translate_types: Block types to translate.

    Returns:
        Items in reading order.
    """
    items: list[Item] = []
    for block in blocks:
        if block.type not in translate_types:
            continue
        if block.type == BlockType.TABLE:
            if block.table is None:
                continue
            for row_index, row in enumerate(block.table.rows):
                for cell_index, cell in enumerate(row):
                    masked_text, segments = mask_latex(cell.text)
                    if _HAS_WORD.search(_PLACEHOLDER_FREE.sub(" ", masked_text)):
                        items.append(
                            Item(
                                id=f"{block.id}.r{row_index}c{cell_index}",
                                block_id=block.id,
                                cell=(row_index, cell_index),
                                text=masked_text,
                                masked=segments,
                            )
                        )
            continue
        if block.text.strip():
            items.append(
                Item(
                    id=block.id,
                    block_id=block.id,
                    cell=None,
                    text=block.text,
                    chapter_start=block.type == BlockType.CHAPTER,
                )
            )
    return items


def make_batches(items: list[Item], settings: BatchingSettings) -> list[Batch]:
    """Group consecutive items into batches within the configured limits.

    An item longer than ``max_source_chars`` forms a batch of its own, and a chapter
    heading always starts a batch. The context of a batch is the text of up to
    ``context_blocks`` preceding non-cell items.

    Args:
        items: Items in reading order.
        settings: Batch limits.

    Returns:
        Batches in reading order.
    """
    batches: list[Batch] = []
    current: list[Item] = []
    chars = 0
    previous: list[str] = []
    context: list[str] = []
    chapter = 0
    for item in items:
        full = len(current) >= settings.max_items
        too_long = chars + len(item.text) > settings.max_source_chars
        if current and (full or too_long or item.chapter_start):
            batches.append(Batch(items=current, context=context, chapter=chapter))
            current, chars = [], 0
        if item.chapter_start:
            chapter += 1
        if not current:
            context = previous[-settings.context_blocks :] if settings.context_blocks else []
        current.append(item)
        chars += len(item.text)
        if item.cell is None:
            previous.append(item.text)
    if current:
        batches.append(Batch(items=current, context=context, chapter=chapter))
    return batches
