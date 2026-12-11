"""Document layout generation."""

from collections.abc import Sequence
from typing import TypeVar

from abt_contracts.ir.book import Block, BlockType

BlockT = TypeVar("BlockT", bound=Block)


def side_by_side(first: Block, second: Block, min_overlap: float) -> bool:
    """Return whether two figures sit next to each other on one source page.

    Args:
        first: Block.
        second: Block that follows ``first``.
        min_overlap: Smallest vertical overlap relative to the shorter figure.

    Returns:
        Whether both are figures on the same page that do not overlap horizontally
        and overlap vertically by at least ``min_overlap`` of the shorter one.
    """
    if first.type != BlockType.FIGURE or second.type != BlockType.FIGURE:
        return False
    a, b = first.layout.boxes[0], second.layout.boxes[0]
    if a.page != b.page:
        return False
    ax0, ay0, ax1, ay1 = a.bbox
    bx0, by0, bx1, by1 = b.bbox
    if min(ax1, bx1) > max(ax0, bx0):
        return False
    shorter = min(ay1 - ay0, by1 - by0)
    overlap = min(ay1, by1) - max(ay0, by0)
    return shorter > 0 and overlap / shorter >= min_overlap


def figure_rows(blocks: Sequence[BlockT], min_overlap: float) -> list[list[BlockT]]:
    """Split blocks into rows: side-by-side figures share a row, every other block is alone.

    Args:
        blocks: Blocks in reading order.
        min_overlap: Smallest vertical overlap relative to the shorter figure.

    Returns:
        Rows in reading order; together they hold every block once.
    """
    rows: list[list[BlockT]] = []
    for block in blocks:
        row = rows[-1] if rows else None
        if row is not None and all(side_by_side(member, block, min_overlap) for member in row):
            row.append(block)
        else:
            rows.append([block])
    return rows
