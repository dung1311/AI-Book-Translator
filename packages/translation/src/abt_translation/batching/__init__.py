"""Translation items and their grouping into batches."""

from dataclasses import dataclass

import regex

from abt_contracts.ir.book import Block, BlockType
from abt_contracts.ir.translation import BatchingSettings

_HAS_WORD = regex.compile(r"\p{L}{2,}")


@dataclass(frozen=True)
class Item:
    """One text sent to the model.

    Attributes:
        id: Item id used in the request; the block id, or ``<block id>.r<R>c<C>`` for a
            table cell.
        block_id: Id of the owning block.
        cell: ``(row, cell)`` indexes for a table cell, otherwise ``None``.
        text: Source text.
    """

    id: str
    block_id: str
    cell: tuple[int, int] | None
    text: str


@dataclass(frozen=True)
class Batch:
    """Consecutive items translated in one request.

    Attributes:
        items: Items in reading order.
        context: Preceding source texts sent as reference only.
    """

    items: list[Item]
    context: list[str]


def collect_items(blocks: list[Block], translate_types: set[BlockType]) -> list[Item]:
    """List the texts to translate in reading order.

    Text blocks yield one item when their text is not empty. Tables yield one item per
    cell whose text contains a word of at least two letters.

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
                    if _HAS_WORD.search(cell.text):
                        items.append(
                            Item(
                                id=f"{block.id}.r{row_index}c{cell_index}",
                                block_id=block.id,
                                cell=(row_index, cell_index),
                                text=cell.text,
                            )
                        )
            continue
        if block.text.strip():
            items.append(Item(id=block.id, block_id=block.id, cell=None, text=block.text))
    return items


def make_batches(items: list[Item], settings: BatchingSettings) -> list[Batch]:
    """Group consecutive items into batches within the configured limits.

    An item longer than ``max_source_chars`` forms a batch of its own. The context of a
    batch is the text of up to ``context_blocks`` preceding non-cell items.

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
    for item in items:
        full = len(current) >= settings.max_items
        if current and (full or chars + len(item.text) > settings.max_source_chars):
            batches.append(Batch(items=current, context=context))
            current, chars = [], 0
        if not current:
            context = previous[-settings.context_blocks :] if settings.context_blocks else []
        current.append(item)
        chars += len(item.text)
        if item.cell is None:
            previous.append(item.text)
    if current:
        batches.append(Batch(items=current, context=context))
    return batches
