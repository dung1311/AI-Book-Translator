"""Top-to-bottom reading order of page blocks by recursive XY-cut."""

from collections import defaultdict

from abt_contracts.ir.extraction import ExtractedBlock
from abt_contracts.ir.inspection import ReadingOrderSettings
from abt_extraction.writing_systems import right_to_left

_Item = tuple[ExtractedBlock, tuple[float, float, float, float]]


class ReadingOrder:
    """Reorder the blocks of each page in reading order.

    Blocks are grouped by the page of their first box and pages keep their order.
    Within a page, header types come first and footer types last; the remaining
    blocks are ordered by recursive XY-cut: a set is split at empty vertical strips
    into columns read left to right, or right to left on a page whose block text is
    mostly in a right-to-left script; otherwise it is split at empty horizontal strips
    into rows, and a row is read together with the rows before it when either has
    several columns and their union keeps that many columns, so two columns
    interrupted by aligned gaps are not interleaved.
    """

    def __init__(self, settings: ReadingOrderSettings) -> None:
        """Create the orderer.

        Args:
            settings: Reading order settings.
        """
        self._settings = settings
        self._top = set(settings.top_types)
        self._bottom = set(settings.bottom_types)

    def apply(self, blocks: list[ExtractedBlock]) -> list[ExtractedBlock]:
        """Return the blocks in reading order.

        Args:
            blocks: Blocks with at least one layout box each.

        Returns:
            The same blocks, reordered within each page.
        """
        pages: dict[int, list[ExtractedBlock]] = defaultdict(list)
        for block in blocks:
            pages[block.layout.boxes[0].page].append(block)
        ordered: list[ExtractedBlock] = []
        for page in sorted(pages):
            ordered.extend(self._page(pages[page]))
        return ordered

    def _page(self, blocks: list[ExtractedBlock]) -> list[ExtractedBlock]:
        """Return the blocks of one page in reading order."""
        top = [block for block in blocks if block.type in self._top]
        bottom = [block for block in blocks if block.type in self._bottom]
        body = [
            (block, block.layout.boxes[0].bbox)
            for block in blocks
            if block.type not in self._top and block.type not in self._bottom
        ]
        rtl = right_to_left(" ".join(block.text for block, _ in body))
        return top + [block for block, _ in self._cut(body, rtl)] + bottom

    def _cut(self, items: list[_Item], rtl: bool) -> list[_Item]:
        """Order a set of blocks by recursive XY-cut.

        Args:
            items: Blocks with their box on the page.
            rtl: Whether columns and blocks side by side are read right to left.

        Returns:
            The items in reading order.
        """
        if len(items) <= 1:
            return items
        columns = _split(items, axis=0, min_gap=self._settings.min_column_gap_pt)
        if len(columns) > 1:
            if rtl:
                columns.reverse()
            return [item for column in columns for item in self._cut(column, rtl)]
        rows = _split(items, axis=1, min_gap=self._settings.min_row_gap_pt)
        if len(rows) == 1:
            if rtl:
                return sorted(items, key=lambda item: (item[1][1], -item[1][2]))
            return sorted(items, key=lambda item: (item[1][1], item[1][0]))
        groups: list[list[_Item]] = [rows[0]]
        for row in rows[1:]:
            columns = max(self._columns(groups[-1]), self._columns(row))
            joined = groups[-1] + row
            if columns > 1 and self._columns(joined) == columns:
                groups[-1] = joined
            else:
                groups.append(row)
        return [item for group in groups for item in self._cut(group, rtl)]

    def _columns(self, items: list[_Item]) -> int:
        """Return the number of columns a set of blocks splits into."""
        return len(_split(items, axis=0, min_gap=self._settings.min_column_gap_pt))


def _split(items: list[_Item], axis: int, min_gap: float) -> list[list[_Item]]:
    """Split items at empty strips along one axis.

    Args:
        items: Blocks with their box ``(x0, y0, x1, y1)``.
        axis: 0 to split along x into columns, 1 to split along y into rows.
        min_gap: Minimum strip width; a gap must be strictly wider to split.

    Returns:
        Groups in increasing coordinate order; one group when there is no strip.
    """
    ordered = sorted(items, key=lambda item: item[1][axis])
    groups: list[list[_Item]] = [[ordered[0]]]
    end = ordered[0][1][axis + 2]
    for item in ordered[1:]:
        start = item[1][axis]
        if start - end > min_gap:
            groups.append([item])
        else:
            groups[-1].append(item)
        end = max(end, item[1][axis + 2])
    return groups
