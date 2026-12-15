"""Chapter and section levels of heading blocks."""

from dataclasses import dataclass
from difflib import SequenceMatcher

import regex

from abt_contracts.ir.book import BlockType
from abt_contracts.ir.extraction import ExtractedBlock
from abt_contracts.ir.inspection import StructureSettings

_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")
_NON_WORD = regex.compile(r"[^\p{L}\p{N}]+")
_LEVEL_TYPES = (BlockType.CHAPTER, BlockType.SECTION)


@dataclass(frozen=True)
class OutlineEntry:
    """Entry of a PDF outline.

    Attributes:
        level: 1-based nesting level.
        title: Entry title.
        page: 1-based target page.
    """

    level: int
    title: str
    page: int


def _level_type(depth: int) -> BlockType:
    """Return the block type of a heading at a 1-based structure depth."""
    return _LEVEL_TYPES[depth - 1] if depth <= len(_LEVEL_TYPES) else BlockType.HEADING


class StructureDetector:
    """Mark heading blocks as chapters or sections."""

    def __init__(self, settings: StructureSettings) -> None:
        """Prepare the detector.

        Args:
            settings: Structure detection settings.
        """
        self._settings = settings
        self._numbering = regex.compile(settings.numbering_pattern)
        self._chapter_word = regex.compile(settings.chapter_pattern, regex.IGNORECASE)

    def _key(self, text: str) -> str:
        """Return a heading text without tags, leading numbering, case and punctuation."""
        plain = _TAG.sub("", text).strip()
        match = self._numbering.match(plain)
        if match:
            plain = plain[match.end() :]
        return _NON_WORD.sub(" ", plain).casefold().strip()

    def apply(
        self, blocks: list[ExtractedBlock], outline: list[OutlineEntry], title: str
    ) -> list[ExtractedBlock]:
        """Return the blocks with chapter and section headings retyped.

        The outline is used when it matches at least ``min_outline_match`` of its
        entries; otherwise heading numbering decides.

        Args:
            blocks: Blocks in reading order.
            outline: PDF outline entries in order.
            title: Title in the PDF metadata; empty when absent.

        Returns:
            Blocks where chapter-level headings have type ``chapter`` and section-level
            headings type ``section``; other blocks are unchanged.
        """
        depths = self._outline_depths(blocks, outline, title)
        if depths is None:
            depths = self._numbering_depths(blocks)
        return [
            block.model_copy(update={"type": _level_type(depths[index])})
            if index in depths
            else block
            for index, block in enumerate(blocks)
        ]

    def _outline_depths(
        self, blocks: list[ExtractedBlock], outline: list[OutlineEntry], title: str
    ) -> dict[int, int] | None:
        """Match outline entries to heading blocks.

        A single top-level entry targeting page 1 above deeper entries is a book title
        and is ignored, unless the PDF metadata has a title that the entry does not
        match. Entries are matched in order to the best-scoring later heading
        block within ``page_tolerance`` pages of the entry's page; ties go to the
        earlier block.

        Args:
            blocks: Blocks in reading order.
            outline: PDF outline entries.
            title: Title in the PDF metadata; empty when absent.

        Returns:
            Structure depth per matched block index, or ``None`` when the outline is
            missing or too few entries match.
        """
        entries = list(outline)
        while entries:
            top = min(entry.level for entry in entries)
            roots = [entry for entry in entries if entry.level == top]
            if len(roots) != 1 or len(entries) == 1 or roots[0].page != 1:
                break
            book = self._key(title)
            if book and not self._title_score(book, self._key(roots[0].title)):
                break
            entries = [entry for entry in entries if entry.level != top]
        if not entries:
            return None
        top = min(entry.level for entry in entries)
        tolerance = self._settings.page_tolerance
        depths: dict[int, int] = {}
        start = 0
        for entry in entries:
            title = self._key(entry.title)
            if not title:
                continue
            best: tuple[float, int] | None = None
            for index in range(start, len(blocks)):
                block = blocks[index]
                page = block.layout.boxes[0].page
                if page > entry.page + tolerance:
                    break
                if block.type != BlockType.HEADING or page < entry.page - tolerance:
                    continue
                score = self._title_score(title, self._key(block.text))
                if score > 0 and (best is None or score > best[0]):
                    best = (score, index)
            if best is not None:
                depths[best[1]] = entry.level - top + 1
                start = best[1] + 1
        if len(depths) < self._settings.min_outline_match * len(entries):
            return None
        return depths

    def _title_score(self, title: str, heading: str) -> float:
        """Return how well a heading text matches an outline title.

        Args:
            title: Outline title key.
            heading: Heading text key.

        Returns:
            The character similarity ratio when it reaches ``min_title_similarity``,
            else the share of title words found in the heading when it reaches
            ``min_word_coverage`` and the heading has at most ``max_heading_words_ratio``
            times as many words, else 0.
        """
        settings = self._settings
        ratio = SequenceMatcher(None, title, heading).ratio()
        if ratio >= settings.min_title_similarity:
            return ratio
        title_words = title.split()
        heading_words = heading.split()
        if len(heading_words) > settings.max_heading_words_ratio * len(title_words):
            return 0.0
        found = set(heading_words)
        coverage = sum(word in found for word in title_words) / len(title_words)
        return coverage * ratio if coverage >= settings.min_word_coverage else 0.0

    def _numbering_depths(self, blocks: list[ExtractedBlock]) -> dict[int, int]:
        """Return structure depths of headings from their numbering.

        ``Chapter``-like words give depth 1; dotted numbers such as ``3`` or ``3.2``
        give one depth per number. Nothing is returned when fewer than
        ``min_chapters`` headings reach depth 1.

        Args:
            blocks: Blocks in reading order.

        Returns:
            Structure depth per numbered heading index.
        """
        depths: dict[int, int] = {}
        for index, block in enumerate(blocks):
            if block.type != BlockType.HEADING:
                continue
            plain = _TAG.sub("", block.text).strip()
            if self._chapter_word.match(plain):
                depths[index] = 1
                continue
            match = self._numbering.match(plain)
            if match:
                depths[index] = len(match.group("number").split("."))
        if sum(depth == 1 for depth in depths.values()) < self._settings.min_chapters:
            return {}
        return depths
