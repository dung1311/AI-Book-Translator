"""Composition of classified spans into text with inline placeholders."""

from collections.abc import Sequence
from dataclasses import dataclass, field

import regex

from abt_contracts.ir.book import Box, FootnoteRefMark, LinkMark, Mark, MathMark, StyleMark
from abt_extraction.text.hyphenation import Hyphenation
from abt_extraction.text.spans import LinkTarget, Span, SpanKind
from abt_extraction.writing_systems import (
    attach_marks,
    leading_punctuation,
    right_to_left,
    separator,
)

_HYPHEN = "-"
_SOFT_HYPHEN = "\u00ad"
_SPACE = " "
_WHITESPACE_RUN = regex.compile(r"\s+")
_WHITESPACE_SPLIT = regex.compile(r"(\s+)")
_ENDS_WITH_HYPHENATED_WORD = regex.compile(r"(\S*\p{L})-$")
_STARTS_LOWERCASE = regex.compile(r"^\p{Ll}")

_Style = tuple[LinkTarget | None, bool, bool, bool]
_NO_STYLE: _Style = (None, False, False, False)
_LINK, _BOLD, _ITALIC, _CODE = range(4)


@dataclass
class _Text:
    """Run of plain text with its style ``(link, bold, italic, code)``."""

    text: str
    style: _Style


@dataclass
class _Math:
    """Inline formula made of adjacent math spans on one line."""

    source: str
    boxes: list[Box]


@dataclass
class _Footnote:
    """Footnote marker."""

    label: str


_Token = _Text | _Math | _Footnote


@dataclass
class ComposedText:
    """Text with placeholders and the marks they refer to.

    Attributes:
        text: Text with ``<mN>...</mN>``, ``<fnN/>`` and ``<xN/>`` placeholders.
        marks: Mark per placeholder name.
    """

    text: str
    marks: dict[str, Mark] = field(default_factory=dict)


def _line_tokens(spans: Sequence[Span], page: int) -> list[_Token]:
    """Turn the spans of one line into tokens, grouping adjacent math spans.

    Math spans keep their raw text, including inner whitespace; whitespace at the edges
    of footnote markers becomes unstyled text.

    Args:
        spans: Spans of one line in reading order.
        page: 1-based page number of the line.

    Returns:
        Tokens of the line.
    """
    tokens: list[_Token] = []
    for span in spans:
        previous = tokens[-1] if tokens else None
        if span.kind is SpanKind.TEXT:
            tokens.append(
                _Text(text=span.text, style=(span.link, span.bold, span.italic, span.code))
            )
        elif span.kind is SpanKind.MATH:
            box = Box(page=page, bbox=span.bbox)
            if isinstance(previous, _Math):
                previous.source += span.text
                previous.boxes.append(box)
            else:
                tokens.append(_Math(source=span.text, boxes=[box]))
        else:
            leading = span.text[: len(span.text) - len(span.text.lstrip())]
            trailing = span.text[len(span.text.rstrip()) :]
            if leading:
                tokens.append(_Text(text=leading, style=_NO_STYLE))
            tokens.append(_Footnote(label=span.text.strip()))
            if trailing:
                tokens.append(_Text(text=trailing, style=_NO_STYLE))
    return tokens


def _fix_rtl_line(line: list[_Token]) -> None:
    """Repair a right-to-left line: join combining marks to their letters and move the
    punctuation extracted at its start to its end.

    Args:
        line: Tokens of one line, updated in place.
    """
    texts = [token for token in line if isinstance(token, _Text)]
    if not texts or not right_to_left("".join(token.text for token in texts)):
        return
    for token in texts:
        token.text = attach_marks(token.text)
    first = line[0]
    if not isinstance(first, _Text):
        return
    punctuation, rest = leading_punctuation(first.text)
    if not punctuation:
        return
    first.text = rest
    last = texts[-1]
    last.text = last.text.rstrip() + punctuation


def _join_lines(lines: list[list[_Token]], hyphenation: Hyphenation) -> list[_Token]:
    """Concatenate line tokens, joining hyphenated words.

    A line ending in a soft hyphen is joined to the next line without the soft hyphen;
    a line ending in a letter and ``-`` is joined when the next line starts with a
    lowercase letter, keeping the hyphen when ``hyphenation`` says it belongs to the
    word. Other text lines are separated by ``writing_systems.separator``.

    Args:
        lines: Tokens of each line.
        hyphenation: Vocabulary of the document.

    Returns:
        Tokens of all lines with separators between lines.
    """
    joined: list[_Token] = []
    for line in lines:
        if not line:
            continue
        if joined:
            previous = joined[-1]
            first = line[0]
            match = (
                _ENDS_WITH_HYPHENATED_WORD.search(previous.text.rstrip())
                if isinstance(previous, _Text)
                else None
            )
            if (
                isinstance(previous, _Text)
                and isinstance(first, _Text)
                and previous.text.rstrip().endswith(_SOFT_HYPHEN)
            ):
                previous.text = previous.text.rstrip()[: -len(_SOFT_HYPHEN)]
                first.text = first.text.lstrip()
            elif (
                match is not None
                and isinstance(previous, _Text)
                and isinstance(first, _Text)
                and _STARTS_LOWERCASE.match(first.text.lstrip())
            ):
                stripped = previous.text.rstrip()
                keep_hyphen = hyphenation.keeps_hyphen(stripped, first.text)
                previous.text = stripped if keep_hyphen else stripped[: -len(_HYPHEN)]
                first.text = first.text.lstrip()
            elif isinstance(previous, _Text) and isinstance(first, _Text):
                gap = separator(previous.text, first.text)
                if gap:
                    joined.append(_Text(text=gap, style=_NO_STYLE))
                else:
                    previous.text = previous.text.rstrip()
                    first.text = first.text.lstrip()
            else:
                joined.append(_Text(text=_SPACE, style=_NO_STYLE))
        joined.extend(line)
    return joined


def _drop_full_coverage(tokens: list[_Token]) -> None:
    """Remove each link, bold or italic component that covers all non-whitespace text
    of the tokens; code covering all text is kept.

    Args:
        tokens: Tokens to update in place.
    """
    styled = [t for t in tokens if isinstance(t, _Text) and t.text.strip()]
    if not styled:
        return
    links = {t.style[_LINK] for t in styled}
    drop_link = len(links) == 1 and None not in links
    drop_bold = all(t.style[_BOLD] for t in styled)
    drop_italic = all(t.style[_ITALIC] for t in styled)
    for token in tokens:
        if isinstance(token, _Text):
            link, bold, italic, code = token.style
            token.style = (
                None if drop_link else link,
                False if drop_bold else bold,
                False if drop_italic else italic,
                code,
            )


def _segments(tokens: list[_Token]) -> list[_Token]:
    """Split text tokens at whitespace and give whitespace the shared style of its neighbours.

    Args:
        tokens: Tokens after line joining.

    Returns:
        Tokens where whitespace-only text runs carry the common style prefix of the
        nearest non-whitespace runs before and after them.
    """
    parts: list[_Token] = []
    for token in tokens:
        if not isinstance(token, _Text):
            parts.append(token)
            continue
        parts.extend(
            _Text(text=piece, style=token.style)
            for piece in _WHITESPACE_SPLIT.split(token.text)
            if piece
        )
    for index, part in enumerate(parts):
        if not isinstance(part, _Text) or part.text.strip():
            continue
        before = next((p for p in reversed(parts[:index]) if not _is_space(p)), None)
        after = next((p for p in parts[index + 1 :] if not _is_space(p)), None)
        part.style = _common_style(_style_of(before), _style_of(after))
    return parts


def _is_space(token: _Token) -> bool:
    """Return whether a token is a whitespace-only text run."""
    return isinstance(token, _Text) and not token.text.strip()


def _style_of(token: _Token | None) -> _Style:
    """Return the style of a token; placeholders and missing tokens are unstyled."""
    return token.style if isinstance(token, _Text) else _NO_STYLE


def _common_style(first: _Style, second: _Style) -> _Style:
    """Return the style components shared by two styles, respecting nesting order.

    Args:
        first: Style before the whitespace.
        second: Style after the whitespace.

    Returns:
        Shared style; an inner component is kept only when every outer one is shared.
    """
    shared: list[object] = [None, False, False, False]
    for position in (_LINK, _BOLD, _ITALIC, _CODE):
        if first[position] != second[position]:
            break
        shared[position] = first[position]
    link = shared[_LINK]
    return (
        link if isinstance(link, LinkTarget) else None,
        bool(shared[_BOLD]),
        bool(shared[_ITALIC]),
        bool(shared[_CODE]),
    )


def _open_marks(style: _Style) -> list[Mark]:
    """List the marks to open for a style, outermost first.

    Args:
        style: ``(link, bold, italic, code)``.

    Returns:
        Marks for each active component in nesting order.
    """
    link, bold, italic, code = style
    marks: list[Mark] = []
    if link is not None:
        marks.append(LinkMark(kind="link", href=link.href, page=link.page, point=link.point))
    if bold:
        marks.append(StyleMark(kind="bold"))
    if italic:
        marks.append(StyleMark(kind="italic"))
    if code:
        marks.append(StyleMark(kind="code"))
    return marks


def _stack_keys(style: _Style) -> list[object]:
    """Return comparable keys for the open-tag stack of a style, outermost first."""
    link, bold, italic, code = style
    keys: list[object] = []
    if link is not None:
        keys.append(("link", link))
    if bold:
        keys.append("bold")
    if italic:
        keys.append("italic")
    if code:
        keys.append("code")
    return keys


def _emit(tokens: list[_Token]) -> ComposedText:
    """Write tokens as text with placeholders and collect their marks.

    Args:
        tokens: Segmented tokens.

    Returns:
        Composed text with whitespace collapsed and trimmed, and soft hyphens removed
        except one ending the text.
    """
    out: list[str] = []
    marks: dict[str, Mark] = {}
    stack: list[tuple[object, str]] = []
    counter = 0

    def next_name(prefix: str) -> str:
        nonlocal counter
        counter += 1
        return f"{prefix}{counter}"

    def close_to(depth: int) -> None:
        while len(stack) > depth:
            out.append(f"</{stack.pop()[1]}>")

    for token in tokens:
        if isinstance(token, _Text):
            keys = _stack_keys(token.style)
            common = 0
            while common < min(len(stack), len(keys)) and stack[common][0] == keys[common]:
                common += 1
            close_to(common)
            for key, mark in list(zip(keys, _open_marks(token.style), strict=True))[common:]:
                name = next_name("m")
                marks[name] = mark
                stack.append((key, name))
                out.append(f"<{name}>")
            out.append(token.text)
            continue
        close_to(0)
        if isinstance(token, _Math):
            source = token.source.strip()
            if token.source[:1].isspace():
                out.append(_SPACE)
            name = next_name("x")
            marks[name] = MathMark(kind="math", source=source, boxes=token.boxes)
            out.append(f"<{name}/>")
            if token.source[-1:].isspace():
                out.append(_SPACE)
            continue
        name = next_name("fn")
        marks[name] = FootnoteRefMark(kind="footnote_ref", label=token.label)
        out.append(f"<{name}/>")
    close_to(0)
    text = _WHITESPACE_RUN.sub(_SPACE, "".join(out)).strip()
    trailing = _SOFT_HYPHEN if text.endswith(_SOFT_HYPHEN) else ""
    body = text[: len(text) - len(trailing)].replace(_SOFT_HYPHEN, "")
    return ComposedText(text=body + trailing, marks=marks)


def compose(boxes: list[tuple[int, list[list[Span]]]], hyphenation: Hyphenation) -> ComposedText:
    """Compose the spans of a block into text with placeholders.

    Lines are joined with hyphenation handling, also across boxes.

    Args:
        boxes: For each box of the block, its 1-based page number and its lines of spans.
        hyphenation: Vocabulary of the document.

    Returns:
        Composed text and marks.
    """
    lines: list[list[_Token]] = []
    for page, box_lines in boxes:
        for line in box_lines:
            tokens = _line_tokens(line, page)
            _fix_rtl_line(tokens)
            lines.append(tokens)
    tokens = _join_lines(lines, hyphenation)
    _drop_full_coverage(tokens)
    return _emit(_segments(tokens))


def compose_code(boxes: list[tuple[int, list[list[Span]]]]) -> ComposedText:
    """Compose the spans of a code block into plain text, one text line per line.

    Line text is kept as extracted, with trailing whitespace removed. A line without
    leading whitespace that starts to the right of the leftmost line of its box is
    indented with spaces, one per average character width of the box.

    Args:
        boxes: For each box of the block, its 1-based page number and its lines of spans.

    Returns:
        Composed text without marks.
    """
    out: list[str] = []
    for _page, lines in boxes:
        spans = [span for line in lines for span in line]
        if not spans:
            continue
        chars = sum(len(span.text) for span in spans)
        width = sum(span.bbox[2] - span.bbox[0] for span in spans) / max(chars, 1)
        left = min(line[0].bbox[0] for line in lines if line)
        for line in lines:
            if not line:
                continue
            text = "".join(span.text for span in line).rstrip()
            if text and not text[0].isspace() and width > 0:
                text = _SPACE * round((line[0].bbox[0] - left) / width) + text
            out.append(text)
    return ComposedText(text="\n".join(out).strip("\n"))
