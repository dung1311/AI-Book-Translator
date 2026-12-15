"""Composition of text-layer spans into block text with placeholders."""

from abt_contracts.ir.book import StyleMark
from abt_extraction.text.compose import compose, compose_code
from abt_extraction.text.hyphenation import Hyphenation
from abt_extraction.text.spans import Span, SpanKind


def _span(
    text: str,
    x0: float,
    line: int,
    *,
    bold: bool = False,
    italic: bool = False,
    code: bool = False,
) -> Span:
    width = 5.0 * len(text)
    return Span(
        text=text,
        bbox=(x0, line * 12.0, x0 + width, line * 12.0 + 10.0),
        line=(0, line),
        kind=SpanKind.TEXT,
        italic=italic,
        bold=bold,
        code=code,
        link=None,
    )


def test_inline_code_becomes_a_code_mark() -> None:
    line = [_span("Run ", 0, 0), _span("git status", 20, 0, code=True), _span(" now.", 70, 0)]
    composed = compose([(1, [line])], Hyphenation([]))
    assert composed.text == "Run <m1>git status</m1> now."
    assert composed.marks == {"m1": StyleMark(kind="code")}


def test_style_covering_the_whole_block_is_dropped_except_code() -> None:
    bold = compose([(1, [[_span("All bold", 0, 0, bold=True)]])], Hyphenation([]))
    assert bold.text == "All bold"
    assert bold.marks == {}
    code = compose([(1, [[_span("ls -la", 0, 0, code=True)]])], Hyphenation([]))
    assert code.text == "<m1>ls -la</m1>"


def test_hyphenated_line_break_is_joined() -> None:
    lines = [[_span("a long trans-", 0, 0)], [_span("lation here", 0, 1)]]
    composed = compose([(1, lines)], Hyphenation(["translation"]))
    assert composed.text == "a long translation here"


def test_code_block_keeps_lines_and_indentation() -> None:
    lines = [
        [_span("def main():", 0, 0)],
        [_span("return 1", 20, 1)],
        [_span("  # kept", 0, 2)],
    ]
    composed = compose_code([(1, lines)])
    assert composed.text == "def main():\n    return 1\n  # kept"
    assert composed.marks == {}
