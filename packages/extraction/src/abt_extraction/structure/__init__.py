"""Chapter and section levels of heading blocks."""

from dataclasses import dataclass
from difflib import SequenceMatcher

import regex

from abt_contracts.ir.book import BlockType
from abt_contracts.ir.extraction import ExtractedBlock
from abt_contracts.ir.inspection import StructureSettings

_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")
_NON_WORD = regex.compile(r"[^\p{L}\p{N}]+")
_LABEL_TAIL = regex.compile(r"[\s.:\-\u2013\u2014]*")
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
        self._part_word = regex.compile(settings.part_pattern, regex.IGNORECASE)

    def _key(self, text: str) -> str:
        """Return a heading text without tags, a leading chapter label or numbering,
        case and punctuation; the label is kept when nothing else remains."""
        plain = _TAG.sub("", text).strip()
        label = self._chapter_word.match(plain)
        if label and plain[label.end() :].strip(" .:-\u2013\u2014"):
            plain = plain[label.end() :]
        match = self._numbering.match(plain.strip(" .:-\u2013\u2014"))
        if match:
            plain = plain.strip(" .:-\u2013\u2014")[match.end() :]
        return _NON_WORD.sub(" ", plain).casefold().strip()

    def _is_label(self, block: ExtractedBlock) -> bool:
        """Return whether a heading block holds only a chapter label such as ``CHAPTER 2``."""
        if block.type != BlockType.HEADING or block.marks:
            return False
        plain = _TAG.sub("", block.text).strip()
        label = self._chapter_word.match(plain)
        return label is not None and _LABEL_TAIL.fullmatch(plain[label.end() :]) is not None

    def _join_labels(
        self, blocks: list[ExtractedBlock], depths: dict[int, int]
    ) -> tuple[list[ExtractedBlock], dict[int, int]]:
        """Join each heading holding only a chapter label to the heading after it.

        The label is joined when the next block is a heading on the same page that is
        chapter-level or has no structure depth; the joined block keeps the next
        block's place, is chapter-level and covers the boxes of both.

        Args:
            blocks: Blocks in reading order.
            depths: Structure depth per block index.

        Returns:
            Blocks with labels joined, and the depths re-indexed to them.
        """
        joined: list[ExtractedBlock] = []
        new_depths: dict[int, int] = {}
        index = 0
        while index < len(blocks):
            block = blocks[index]
            following = blocks[index + 1] if index + 1 < len(blocks) else None
            if (
                following is not None
                and self._is_label(block)
                and following.type == BlockType.HEADING
                and following.layout.boxes[0].page == block.layout.boxes[-1].page
                and depths.get(index + 1, 1) == 1
                and not self._is_label(following)
            ):
                label = _TAG.sub("", block.text).strip().rstrip(" .:-\u2013\u2014")
                layout = following.layout.model_copy(
                    update={
                        "boxes": [*block.layout.boxes, *following.layout.boxes],
                        "confidence": min(block.layout.confidence, following.layout.confidence),
                    }
                )
                new_depths[len(joined)] = 1
                joined.append(
                    following.model_copy(
                        update={"text": f"{label} {following.text}", "layout": layout}
                    )
                )
                index += 2
                continue
            if index in depths:
                new_depths[len(joined)] = depths[index]
            joined.append(block)
            index += 1
        return joined, new_depths

    def apply(
        self, blocks: list[ExtractedBlock], outline: list[OutlineEntry], title: str
    ) -> list[ExtractedBlock]:
        """Return the blocks with chapter and section headings retyped.

        The outline is used when it matches at least ``min_outline_match`` of its
        entries; otherwise heading numbering decides. A heading holding only a chapter
        label is then joined to the chapter heading after it (see ``_join_labels``).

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
        blocks, depths = self._join_labels(blocks, depths)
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
        match. Entries nested in a part that holds chapters are one level shallower
        (see ``_part_groups``). Entries are matched in order to the best-scoring later heading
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
        shifted = self._part_groups(entries, top)
        for position, entry in enumerate(entries):
            shift = 1 if position in shifted else 0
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
                depths[best[1]] = entry.level - top + 1 - shift
                start = best[1] + 1
        if len(depths) < self._settings.min_outline_match * len(entries):
            return None
        return depths

    def _part_groups(self, entries: list[OutlineEntry], top: int) -> set[int]:
        """Return the positions of outline entries nested in a part that holds chapters.

        A part is a top-level entry matching ``part_pattern``; it holds chapters when
        one of its direct children matches ``chapter_pattern`` but not ``part_pattern``.

        Args:
            entries: Outline entries in order.
            top: Top outline level.

        Returns:
            Positions of the entries below such parts.
        """
        shifted: set[int] = set()
        group: list[int] = []
        holds_chapters = False
        in_part = False
        for position, entry in enumerate([*entries, None]):
            if entry is None or entry.level == top:
                if holds_chapters:
                    shifted.update(group)
                group = []
                holds_chapters = False
                in_part = (
                    entry is not None and self._part_word.match(entry.title.strip()) is not None
                )
                continue
            if not in_part:
                continue
            group.append(position)
            title = entry.title.strip()
            if (
                entry.level == top + 1
                and self._chapter_word.match(title)
                and not self._part_word.match(title)
            ):
                holds_chapters = True
        return shifted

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
