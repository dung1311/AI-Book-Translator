"""Joining of paragraphs split by page or region breaks."""

import regex

from abt_contracts.ir.book import BlockLayout, Mark
from abt_contracts.ir.extraction import ExtractedBlock
from abt_contracts.ir.inspection import MergeSettings
from abt_extraction.text.hyphenation import Hyphenation
from abt_extraction.writing_systems import separator

_PLACEHOLDER = regex.compile(r"<(/?)(m|fn|x)(\d+)(/?)>")
_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")
_NAME_NUMBER = regex.compile(r"^(m|fn|x)(\d+)$")
_ENDS_HYPHENATED = regex.compile(r"\p{L}-$")
_HYPHEN = "-"
_SOFT_HYPHEN = "\u00ad"


def _plain(text: str) -> str:
    """Return a text without placeholder tags, stripped."""
    return _TAG.sub("", text).strip()


def _renumber(block: ExtractedBlock, offset: int) -> tuple[str, dict[str, Mark]]:
    """Shift the placeholder numbers of a block.

    Args:
        block: Block whose placeholders are renumbered.
        offset: Amount added to every placeholder number.

    Returns:
        Text and marks with renumbered placeholder names.
    """

    def rename(match: regex.Match[str]) -> str:
        closing, prefix, number, self_closing = match.groups()
        if f"{prefix}{number}" not in block.marks:
            return match.group(0)
        return f"<{closing}{prefix}{int(number) + offset}{self_closing}>"

    text = _PLACEHOLDER.sub(rename, block.text)
    marks: dict[str, Mark] = {}
    for name, mark in block.marks.items():
        match = _NAME_NUMBER.match(name)
        marks[f"{match.group(1)}{int(match.group(2)) + offset}" if match else name] = mark
    return text, marks


def _join(
    first: ExtractedBlock, second: ExtractedBlock, hyphenation: Hyphenation
) -> ExtractedBlock:
    """Join two parts of a paragraph into one block.

    A word broken by a soft hyphen or a hyphen at the end of the first part is joined
    with the second part, without the hyphen unless ``hyphenation`` says it belongs to
    the word; other parts are joined with ``writing_systems.separator``.

    Args:
        first: First part.
        second: Continuation.
        hyphenation: Vocabulary of the document.

    Returns:
        Joined block with both layouts' boxes and the lower confidence.
    """
    offset = max(
        (int(match.group(2)) for name in first.marks if (match := _NAME_NUMBER.match(name))),
        default=0,
    )
    second_text, second_marks = _renumber(second, offset)
    head = first.text.rstrip()
    if head.endswith(_SOFT_HYPHEN):
        text = head[: -len(_SOFT_HYPHEN)] + second_text.lstrip()
    elif _ENDS_HYPHENATED.search(head):
        kept = (
            head
            if hyphenation.keeps_hyphen(_plain(head), _plain(second_text))
            else head[: -len(_HYPHEN)]
        )
        text = kept + second_text.lstrip()
    else:
        tail = second_text.lstrip()
        text = f"{head}{separator(_plain(head), _plain(tail))}{tail}"
    layout = BlockLayout(
        boxes=[*first.layout.boxes, *second.layout.boxes],
        confidence=min(first.layout.confidence, second.layout.confidence),
    )
    return first.model_copy(
        update={"text": text, "marks": {**first.marks, **second_marks}, "layout": layout}
    )


def _strip_soft_hyphen(block: ExtractedBlock) -> ExtractedBlock:
    """Remove a soft hyphen ending the text of a block."""
    if not block.text.endswith(_SOFT_HYPHEN):
        return block
    return block.model_copy(update={"text": block.text[: -len(_SOFT_HYPHEN)]})


class ParagraphMerger:
    """Join paragraphs and list items that continue after a page or region break."""

    def __init__(self, settings: MergeSettings) -> None:
        """Prepare the merger.

        Args:
            settings: Paragraph joining settings.
        """
        self._continuations = {
            first: set(following) for first, following in settings.continuations.items()
        }
        self._skip_types = set(settings.skip_types)
        self._ignorable = regex.compile(settings.ignorable_pattern)
        self._continue_end = regex.compile(settings.continue_end_pattern)
        self._continue_start = regex.compile(settings.continue_start_pattern)

    def _skippable(self, block: ExtractedBlock) -> bool:
        """Return whether a block may lie between two parts of a paragraph."""
        if block.type in self._skip_types:
            return True
        return block.type in self._continuations and bool(self._ignorable.match(_plain(block.text)))

    def _continues(self, first: ExtractedBlock, second: ExtractedBlock) -> bool:
        """Return whether a block continues in another block.

        Args:
            first: Block of a type listed in ``continuations``.
            second: Next non-skippable block.

        Returns:
            True when the second block's type is a continuation type of the first, the
            first text matches ``continue_end_pattern`` and the second matches
            ``continue_start_pattern``.
        """
        if second.type not in self._continuations[first.type]:
            return False
        head, tail = _plain(first.text), _plain(second.text)
        if not head or not tail:
            return False
        return bool(self._continue_end.search(head)) and bool(self._continue_start.search(tail))

    def merge(self, blocks: list[ExtractedBlock]) -> list[ExtractedBlock]:
        """Join continued paragraphs across skippable blocks.

        Skippable blocks between two joined parts keep their order and follow the joined
        block.

        Args:
            blocks: Blocks in reading order.

        Returns:
            Blocks with continued paragraphs joined and soft hyphens ending a text
            removed.
        """
        hyphenation = Hyphenation(_plain(block.text) for block in blocks)
        result: list[ExtractedBlock] = []
        index = 0
        while index < len(blocks):
            current = blocks[index]
            index += 1
            if current.type not in self._continuations or self._skippable(current):
                result.append(current)
                continue
            moved: list[ExtractedBlock] = []
            while True:
                probe = index
                while probe < len(blocks) and self._skippable(blocks[probe]):
                    probe += 1
                if probe >= len(blocks) or not self._continues(current, blocks[probe]):
                    break
                moved.extend(blocks[index:probe])
                current = _join(current, blocks[probe], hyphenation)
                index = probe + 1
            result.append(current)
            result.extend(moved)
        return [_strip_soft_hyphen(block) for block in result]
