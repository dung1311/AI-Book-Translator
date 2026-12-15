"""Score extracted documents against fixture ground truth."""

from collections import Counter
from difflib import SequenceMatcher
from typing import Annotated

import regex
from pydantic import Field

from abt_contracts.ir.book import Block, BlockType, BookDocument
from abt_contracts.ir.common import StrictModel

_TAG = regex.compile(r"<[^>]+>")
_SPACE = regex.compile(r"\s+")
_QUOTES = str.maketrans({"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'"})
_WORD = regex.compile(r"[\p{L}\p{N}]+")
_DIGITS = regex.compile(r"^\d+$")
_LIST_MARKER = regex.compile(r"^(?:\(?[0-9]{1,3}[.)]|\(?[a-z][.)]|[•●▪◦‣∙·*\u2013-])\s+")
_FURNITURE = {BlockType.PAGE_HEADER, BlockType.PAGE_FOOTER}
_HEADINGS = {BlockType.CHAPTER, BlockType.SECTION, BlockType.HEADING}
_PARAGRAPHS = {BlockType.PARAGRAPH, BlockType.LIST_ITEM, BlockType.CAPTION}
_OBJECTS = (BlockType.FIGURE, BlockType.TABLE, BlockType.EQUATION)
_EDGE_WORDS = 6
_NONE = "-"


class TruthBlock(StrictModel):
    """Expected block of a fixture.

    Attributes:
        type: Expected block kind.
        text: Expected text without markup; empty for figures, tables and equations.
    """

    type: Annotated[BlockType, Field(strict=False)]
    text: str


class GroundTruth(StrictModel):
    """Expected extraction result of a fixture PDF.

    Attributes:
        fixture: Fixture name.
        pdf: Path of the PDF relative to the fixtures directory.
        source: Origin of the text.
        scan: Whether the PDF has no text layer.
        blocks: Expected body blocks in reading order, footnotes excluded.
        footnotes: Expected footnote texts in order of their references.
        furniture: Running header and footer texts that must not appear in the body.
    """

    fixture: str
    pdf: str
    source: str
    scan: bool
    blocks: list[TruthBlock]
    footnotes: list[str]
    furniture: list[str]


class ObjectScore(StrictModel):
    """Found and expected numbers of one non-text block type.

    Attributes:
        found: Blocks of the type in the extraction, capped at ``expected``.
        expected: Blocks of the type in the ground truth.
    """

    found: int
    expected: int


class FixtureScore(StrictModel):
    """Scores of one extracted fixture; ratios are between 0 and 1.

    Attributes:
        fixture: Fixture name.
        pages: Pages of the PDF.
        seconds: Extraction time, when the extraction was run for this score.
        word_recall: Share of expected words present in the body.
        word_precision: Share of body words that are expected.
        order: Share of expected words found in the expected order.
        paragraphs: Expected paragraphs, list items and captions.
        paragraphs_exact: Of those, the share extracted as exactly one block.
        paragraphs_split: Number whose start and end fall in different blocks.
        blocks_merged: Number of extracted blocks holding two or more expected paragraphs.
        headings: Expected chapter, section and heading blocks.
        headings_found: Of those, the share extracted as a heading of any level.
        headings_typed: Of those, the share extracted with the expected level.
        heading_precision: Share of extracted headings that are expected headings.
        footnotes: Expected footnotes.
        footnotes_found: Of those, the share extracted as footnote blocks.
        objects: Found and expected figures, tables and equations.
        furniture_leaks: Body blocks that hold only a running header text or a page
            number.
    """

    fixture: str
    pages: int
    seconds: float | None = None
    word_recall: float
    word_precision: float
    order: float
    paragraphs: int
    paragraphs_exact: float
    paragraphs_split: int
    blocks_merged: int
    headings: int
    headings_found: float
    headings_typed: float
    heading_precision: float
    footnotes: int
    footnotes_found: float
    objects: dict[str, ObjectScore]
    furniture_leaks: int


def normalize(text: str) -> str:
    """Return text without markup tags, with straight quotes and single spaces.

    Args:
        text: Block text.

    Returns:
        Normalized text.
    """
    return _SPACE.sub(" ", _TAG.sub("", text).translate(_QUOTES)).strip()


def words(text: str) -> list[str]:
    """Return the lowercase words of a text.

    Args:
        text: Normalized text.

    Returns:
        Letter and digit runs in order.
    """
    return [word.lower() for word in _WORD.findall(text)]


def _ratio(part: float, whole: int) -> float:
    """Return ``part / whole``, or 1 when ``whole`` is 0."""
    return part / whole if whole else 1.0


def score(document: BookDocument, truth: GroundTruth) -> FixtureScore:
    """Compare an extracted document with its ground truth.

    Args:
        document: Extraction result.
        truth: Ground truth of the same PDF.

    Returns:
        Scores of the extraction.
    """
    body = [
        block
        for block in document.blocks
        if block.type not in _FURNITURE and block.type != BlockType.FOOTNOTE
    ]
    texts = [_LIST_MARKER.sub("", normalize(block.text)) for block in body]
    expected_words = [
        word
        for block in truth.blocks
        for word in words(_LIST_MARKER.sub("", normalize(block.text)))
    ]
    found_words = [word for text in texts for word in words(text)]
    common = sum((Counter(expected_words) & Counter(found_words)).values())
    matcher = SequenceMatcher(None, expected_words, found_words, autojunk=False)
    in_order = sum(match.size for match in matcher.get_matching_blocks())
    paragraphs = [
        _LIST_MARKER.sub("", normalize(block.text))
        for block in truth.blocks
        if block.type in _PARAGRAPHS
    ]
    distinct = set(texts)
    exact = sum(1 for text in paragraphs if text in distinct)
    headings, found, typed, precision = _heading_scores(body, truth)
    return FixtureScore(
        fixture=truth.fixture,
        pages=document.page_count,
        word_recall=_ratio(common, len(expected_words)),
        word_precision=_ratio(common, len(found_words)),
        order=_ratio(in_order, len(expected_words)),
        paragraphs=len(paragraphs),
        paragraphs_exact=_ratio(exact, len(paragraphs)),
        paragraphs_split=_split_count(paragraphs, texts),
        blocks_merged=sum(
            1 for text in texts if sum(1 for paragraph in paragraphs if paragraph in text) > 1
        ),
        headings=headings,
        headings_found=found,
        headings_typed=typed,
        heading_precision=precision,
        footnotes=len(truth.footnotes),
        footnotes_found=_footnote_share(document.blocks, truth),
        objects=_object_scores(body, truth),
        furniture_leaks=sum(
            1 for text in texts if text in truth.furniture or _DIGITS.match(text) is not None
        ),
    )


def _split_count(paragraphs: list[str], texts: list[str]) -> int:
    """Count expected paragraphs whose first and last words lie in different blocks.

    Args:
        paragraphs: Expected paragraph texts.
        texts: Extracted body texts.

    Returns:
        Number of split paragraphs.
    """
    split = 0
    distinct = set(texts)
    for paragraph in paragraphs:
        tokens = paragraph.split(" ")
        if len(tokens) < 2 * _EDGE_WORDS or paragraph in distinct:
            continue
        head = " ".join(tokens[:_EDGE_WORDS])
        tail = " ".join(tokens[-_EDGE_WORDS:])
        if not any(head in text and tail in text for text in texts) and any(
            head in text for text in texts
        ):
            split += 1
    return split


def _heading_scores(body: list[Block], truth: GroundTruth) -> tuple[int, float, float, float]:
    """Score heading detection.

    Args:
        body: Extracted body blocks.
        truth: Ground truth.

    Returns:
        Number of expected headings, share found, share found with the expected level,
        and share of extracted headings that are expected.
    """
    expected = [
        (block.type, normalize(block.text)) for block in truth.blocks if block.type in _HEADINGS
    ]
    extracted = [(block.type, normalize(block.text)) for block in body if block.type in _HEADINGS]
    extracted_items = set(extracted)
    extracted_texts = {text for _, text in extracted}
    expected_texts = {text for _, text in expected}
    return (
        len(expected),
        _ratio(sum(1 for _, text in expected if text in extracted_texts), len(expected)),
        _ratio(sum(1 for item in expected if item in extracted_items), len(expected)),
        _ratio(sum(1 for _, text in extracted if text in expected_texts), len(extracted)),
    )


def _footnote_share(blocks: list[Block], truth: GroundTruth) -> float:
    """Return the share of expected footnotes extracted as footnote blocks.

    Args:
        blocks: All extracted blocks.
        truth: Ground truth.

    Returns:
        Share of footnote texts contained in some footnote block.
    """
    notes = [normalize(block.text) for block in blocks if block.type == BlockType.FOOTNOTE]
    found = sum(1 for text in truth.footnotes if any(normalize(text) in note for note in notes))
    return _ratio(found, len(truth.footnotes))


def _object_scores(body: list[Block], truth: GroundTruth) -> dict[str, ObjectScore]:
    """Count figures, tables and equations.

    Args:
        body: Extracted body blocks.
        truth: Ground truth.

    Returns:
        Scores per block type present in the ground truth.
    """
    scores: dict[str, ObjectScore] = {}
    for kind in _OBJECTS:
        expected = sum(1 for block in truth.blocks if block.type == kind)
        if expected:
            found = sum(1 for block in body if block.type == kind)
            scores[kind.value] = ObjectScore(found=min(found, expected), expected=expected)
    return scores


def report_markdown(scores: list[FixtureScore]) -> str:
    """Format scores as a Markdown table with one row per fixture.

    Args:
        scores: Fixture scores.

    Returns:
        Markdown text: the table followed by a legend of the columns.
    """
    header = (
        "| Fixture | Pages | Seconds | Words recall | Words precision | Order | "
        "Paragraphs exact | Split | Merged | Headings found | Heading level | "
        "Heading precision | Footnotes | Objects | Header leaks |"
    )
    rows = [header, "| " + " | ".join(["---"] * (header.count("|") - 1)) + " |"]
    for item in scores:
        objects = ", ".join(
            f"{kind} {value.found}/{value.expected}" for kind, value in item.objects.items()
        )
        seconds = f"{item.seconds:.0f}" if item.seconds is not None else _NONE
        footnotes = f"{item.footnotes_found:.0%} of {item.footnotes}" if item.footnotes else _NONE
        rows.append(
            f"| {item.fixture} | {item.pages} | {seconds} | {item.word_recall:.1%} | "
            f"{item.word_precision:.1%} | {item.order:.1%} | "
            f"{item.paragraphs_exact:.0%} of {item.paragraphs} | {item.paragraphs_split} | "
            f"{item.blocks_merged} | {item.headings_found:.0%} of {item.headings} | "
            f"{item.headings_typed:.0%} | {item.heading_precision:.0%} | {footnotes} | "
            f"{objects or _NONE} | {item.furniture_leaks} |"
        )
    legend = (
        "Words recall/precision: expected words found in the body / body words expected. "
        "Order: expected words found in expected order. Paragraphs exact: paragraphs, list "
        "items and captions extracted as exactly one block. Split: paragraphs whose start "
        "and end are in different blocks. Merged: blocks holding several expected "
        "paragraphs. Heading level: headings extracted with the expected chapter/section "
        "level. Header leaks: body blocks holding only the running header or a page number."
    )
    return "\n".join(rows) + "\n\n" + legend + "\n"


__all__ = [
    "FixtureScore",
    "GroundTruth",
    "ObjectScore",
    "TruthBlock",
    "normalize",
    "report_markdown",
    "score",
    "words",
]
