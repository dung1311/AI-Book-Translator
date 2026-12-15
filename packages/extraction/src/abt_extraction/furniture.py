"""Recognition of page numbers labelled as body text and of table of contents headings."""

import regex

from abt_contracts.ir.book import BlockType
from abt_contracts.ir.extraction import ExtractedBlock
from abt_contracts.ir.inspection import PageNumberSettings

_TAG = regex.compile(r"<[^>]+>")
_TEXT_TYPES = {BlockType.PARAGRAPH, BlockType.HEADING}
_HEADING_TYPES = {BlockType.CHAPTER, BlockType.SECTION, BlockType.HEADING}
_FURNITURE_TYPES = {BlockType.PAGE_HEADER, BlockType.PAGE_FOOTER}


def mark_toc_headings(blocks: list[ExtractedBlock]) -> list[ExtractedBlock]:
    """Retype the heading that introduces a table of contents.

    Args:
        blocks: Blocks in reading order.

    Returns:
        The blocks, where a chapter, section or heading block whose next block other
        than a page header or footer is a ``toc`` block becomes ``toc``.
    """
    result = list(blocks)
    for index, block in enumerate(result):
        if block.type not in _HEADING_TYPES:
            continue
        following = next(
            (later for later in result[index + 1 :] if later.type not in _FURNITURE_TYPES),
            None,
        )
        if following is not None and following.type == BlockType.TOC:
            result[index] = block.model_copy(update={"type": BlockType.TOC})
    return result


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
