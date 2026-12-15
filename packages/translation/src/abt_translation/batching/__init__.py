"""Translation items and their grouping into batches."""

from dataclasses import dataclass

import regex

from abt_contracts.ir.book import Block, BlockType
from abt_contracts.ir.translation import BatchingSettings

_HAS_WORD = regex.compile(r"\p{L}{2,}")
_INLINE_LATEX = regex.compile(r"\$[^$]+\$")
_MASK_PREFIX = "x"
_PLACEHOLDER_FREE = regex.compile(r"<x\d+/>")
_TAG = regex.compile(r"<(/?)([A-Za-z][A-Za-z0-9_]*)(/?)>")
_INNERMOST_PAIR = regex.compile(r"<(m\d+)>([^<]*)</\1>")
_WORD = regex.compile(r"\p{L}+")
_WHOLE_TEXT = ""
_CODE_KIND = "code"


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
        chapter: Number of chapter headings before or at the item; 0 for text before
            the first chapter.
        capitals: Names of the ``<mN>`` pairs whose all-capital source text is sent
            with only initial capitals, or ``""`` for the whole text; their
            translation is restored to capitals.
        verbatim: ``(name, source text)`` of the code ``<mN>`` pairs, whose text in
            the translation is replaced by the source text.
    """

    id: str
    block_id: str
    cell: tuple[int, int] | None
    text: str
    masked: tuple[str, ...] = ()
    chapter_start: bool = False
    chapter: int = 0
    capitals: tuple[str, ...] = ()
    verbatim: tuple[tuple[str, str], ...] = ()

    def restore(self, translation: str) -> str:
        """Put capitals and masked LaTeX segments back into a translation.

        Args:
            translation: Translation containing the item's placeholders.

        Returns:
            Translation with the text of every pair in ``capitals`` (or all text) in
            capitals, the text of every pair in ``verbatim`` replaced by its source text
            and every ``<xN/>`` placeholder replaced by its LaTeX segment.
        """
        if _WHOLE_TEXT in self.capitals:
            translation = _upper_outside_tags(translation)
        else:
            for name in self.capitals:
                translation = regex.sub(
                    rf"<{name}>([^<]*)</{name}>",
                    lambda match, name=name: f"<{name}>{match.group(1).upper()}</{name}>",
                    translation,
                )
        for name, source in self.verbatim:
            translation = regex.sub(
                rf"<{name}>.*?</{name}>",
                lambda _match, name=name, source=source: f"<{name}>{source}</{name}>",
                translation,
                flags=regex.DOTALL,
            )
        for number, segment in enumerate(self.masked, start=1):
            translation = translation.replace(f"<{_MASK_PREFIX}{number}/>", segment)
        return translation


def code_pairs(block: Block) -> tuple[tuple[str, str], ...]:
    """Return ``(name, source text)`` of the code ``<mN>`` pairs of a block."""
    pairs: list[tuple[str, str]] = []
    for name, mark in block.marks.items():
        if mark.kind != _CODE_KIND:
            continue
        match = regex.search(rf"<{name}>(.*?)</{name}>", block.text, flags=regex.DOTALL)
        if match is not None:
            pairs.append((name, match.group(1)))
    return tuple(pairs)


def _without_code(text: str, pairs: tuple[tuple[str, str], ...]) -> str:
    """Return a text without the code pairs and their content."""
    for name, _source in pairs:
        text = regex.sub(rf"<{name}>.*?</{name}>", " ", text, flags=regex.DOTALL)
    return text


def _upper_outside_tags(text: str) -> str:
    """Return a text in capitals with its tags unchanged."""
    parts: list[str] = []
    position = 0
    for match in _TAG.finditer(text):
        parts.extend((text[position : match.start()].upper(), match.group(0)))
        position = match.end()
    parts.append(text[position:].upper())
    return "".join(parts)


def _initial_capitals(text: str) -> str:
    """Return a text with each word lowered after its first letter."""
    return _WORD.sub(lambda match: match.group(0)[0] + match.group(0)[1:].lower(), text)


def _all_capitals(text: str, min_words: int) -> bool:
    """Return whether a text has at least ``min_words`` words, all in capitals."""
    words = _WORD.findall(text)
    return len(words) >= min_words and all(word.isupper() for word in words)


def ease_capitals(text: str, min_words: int) -> tuple[str, tuple[str, ...]]:
    """Lower all-capital runs of a text after their initial letters.

    Args:
        text: Source text with placeholders.
        min_words: Fewest words of a run in capitals that is lowered.

    Returns:
        The text with the whole text, or else the text of each innermost ``<mN>``
        pair, lowered when it is in capitals, and the lowered pair names (``""`` for
        the whole text).
    """
    if _all_capitals(_TAG.sub(" ", text), min_words):
        return _lower_outside_tags(text), (_WHOLE_TEXT,)
    names: list[str] = []

    def lower(match: regex.Match[str]) -> str:
        name, inner = match.group(1), match.group(2)
        if not _all_capitals(inner, min_words):
            return match.group(0)
        names.append(name)
        return f"<{name}>{_initial_capitals(inner)}</{name}>"

    return _INNERMOST_PAIR.sub(lower, text), tuple(names)


def _lower_outside_tags(text: str) -> str:
    """Return a text with initial capitals only and its tags unchanged."""
    parts: list[str] = []
    position = 0
    for match in _TAG.finditer(text):
        parts.extend((_initial_capitals(text[position : match.start()]), match.group(0)))
        position = match.end()
    parts.append(_initial_capitals(text[position:]))
    return "".join(parts)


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


_HEADING_TYPES = frozenset({BlockType.CHAPTER, BlockType.SECTION, BlockType.HEADING})


def kept_blocks(blocks: list[Block], sections: regex.Pattern[str]) -> set[str]:
    """Return the ids of blocks inside sections kept in the source language.

    Args:
        blocks: Source blocks in reading order.
        sections: Pattern matched against the whole plain text of each heading.

    Returns:
        Ids of the blocks after a matching chapter, section or heading block up to the
        next one of those types.
    """
    kept: set[str] = set()
    inside = False
    for block in blocks:
        if block.type in _HEADING_TYPES:
            inside = sections.fullmatch(_TAG.sub("", block.text).strip()) is not None
        elif inside:
            kept.add(block.id)
    return kept


def collect_items(
    blocks: list[Block], translate_types: set[BlockType], min_capital_words: int
) -> list[Item]:
    """List the texts to translate in reading order.

    Text blocks yield one item when their text is not empty and, for blocks other than
    chapter headings, has a word of at least two letters outside code. Tables yield one item per
    cell whose text, outside inline LaTeX, contains a word of at least two letters;
    inline LaTeX of such cells is masked. All-capital runs are eased by
    ``ease_capitals``.

    Args:
        blocks: Source blocks in reading order.
        translate_types: Block types to translate.
        min_capital_words: Fewest words of an all-capital run that is eased.

    Returns:
        Items in reading order, numbered with the chapter headings yielded so far.
    """
    items: list[Item] = []
    chapter = 0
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
                        eased, capitals = ease_capitals(masked_text, min_capital_words)
                        items.append(
                            Item(
                                id=f"{block.id}.r{row_index}c{cell_index}",
                                block_id=block.id,
                                cell=(row_index, cell_index),
                                text=eased,
                                masked=segments,
                                chapter=chapter,
                                capitals=capitals,
                            )
                        )
            continue
        if block.text.strip():
            verbatim = code_pairs(block)
            if (
                verbatim
                and block.type != BlockType.CHAPTER
                and not _HAS_WORD.search(_TAG.sub(" ", _without_code(block.text, verbatim)))
            ):
                continue
            eased, capitals = ease_capitals(block.text, min_capital_words)
            if block.type == BlockType.CHAPTER:
                chapter += 1
            items.append(
                Item(
                    id=block.id,
                    block_id=block.id,
                    cell=None,
                    text=eased,
                    chapter_start=block.type == BlockType.CHAPTER,
                    chapter=chapter,
                    capitals=capitals,
                    verbatim=verbatim,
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
