"""Recognition of page numbers labelled as body text."""

import regex

from abt_contracts.ir.book import BlockType
from abt_contracts.ir.extraction import ExtractedBlock
from abt_contracts.ir.inspection import PageNumberSettings

_TAG = regex.compile(r"<[^>]+>")
_TEXT_TYPES = {BlockType.PARAGRAPH, BlockType.HEADING}


def mark_page_numbers(
    blocks: list[ExtractedBlock], page_heights: list[float], settings: PageNumberSettings
) -> list[ExtractedBlock]:
    """Retype paragraph and heading blocks that hold only a page number.

    Args:
        blocks: Blocks in reading order.
        page_heights: Displayed height in points of each page, page 1 first.
        settings: Page number settings.

    Returns:
        The blocks, where a single-box paragraph or heading whose text matches
        ``pattern`` becomes ``page_header`` when its box lies within
        ``max_margin_ratio`` of the page height from the top edge, or ``page_footer``
        when it lies that close to the bottom edge.
    """
    pattern = regex.compile(settings.pattern)
    result: list[ExtractedBlock] = []
    for block in blocks:
        kind = block.type
        boxes = block.layout.boxes
        if (
            kind in _TEXT_TYPES
            and len(boxes) == 1
            and pattern.match(_TAG.sub("", block.text).strip()) is not None
        ):
            height = page_heights[boxes[0].page - 1]
            margin = settings.max_margin_ratio * height
            _x0, top, _x1, bottom = boxes[0].bbox
            if bottom <= margin:
                kind = BlockType.PAGE_HEADER
            elif top >= height - margin:
                kind = BlockType.PAGE_FOOTER
        result.append(block if kind == block.type else block.model_copy(update={"type": kind}))
    return result
