"""Conversion of inline LaTeX math (``$...$``) to simple HTML."""

import re
from dataclasses import dataclass
from html import escape

from pylatexenc.latex2text import LatexNodes2Text

MATH_SEGMENT = re.compile(r"\$([^$]+)\$")

_TOKEN = re.compile(r"\\([A-Za-z]+|.)|([{}^_])|(\s+)|(.)", re.DOTALL)
_SYMBOLS = LatexNodes2Text(math_mode="text")
_SPACES = {",": "\u2009", ":": "\u2005", ";": "\u2005", "!": "", " ": " ", "quad": "\u2003"}
_SPACES["qquad"] = "\u2003\u2003"
_LITERALS = set("{}%$_&#|")
_TEXT_MACROS = {"text", "textrm", "mathrm", "operatorname", "textnormal", "mbox"}
_BOLD_MACROS = {"mathbf", "textbf", "boldsymbol", "bm"}
_ITALIC_MACROS = {"mathit", "textit"}
_STYLE_MACROS = {"mathcal", "mathbb", "mathsf", "mathtt", "mathscr", "mathfrak"}
_FRACTIONS = {"frac", "dfrac", "tfrac"}
_IGNORED = {"left", "right", "big", "Big", "bigg", "Bigg", "displaystyle", "limits"}
_FUNCTIONS = {
    "arg", "cos", "cosh", "deg", "det", "dim", "exp", "gcd", "inf", "lg", "lim",
    "ln", "log", "max", "min", "sin", "sinh", "sup", "tan", "tanh",
}  # fmt: skip
_OPERATORS = set("+=<>·\u00d7≤≥≈±∓→←↔⇒⇔∈∉⊂⊆\u222a∩≠≡\u223c∝")
_MINUS = "\u2212"


@dataclass
class _Cursor:
    """Read position over the tokens of one math segment.

    Attributes:
        tokens: ``(kind, value)`` pairs; kind is ``macro``, ``special``, ``space`` or ``char``.
        index: Next token to read.
    """

    tokens: list[tuple[str, str]]
    index: int = 0

    def peek(self) -> tuple[str, str] | None:
        """Return the next token without consuming it, or ``None`` at the end."""
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def take(self) -> tuple[str, str] | None:
        """Consume and return the next token, or ``None`` at the end."""
        token = self.peek()
        self.index += token is not None
        return token


def _tokens(latex: str) -> list[tuple[str, str]]:
    """Split LaTeX math into tokens.

    Args:
        latex: Math source without the ``$`` delimiters.

    Returns:
        ``(kind, value)`` pairs in source order.
    """
    tokens: list[tuple[str, str]] = []
    for match in _TOKEN.finditer(latex):
        macro, special, space, char = match.groups()
        if macro is not None:
            tokens.append(("macro", macro))
        elif special is not None:
            tokens.append(("special", special))
        elif space is not None:
            tokens.append(("space", space))
        else:
            tokens.append(("char", char))
    return tokens


def _skip_spaces(cursor: _Cursor) -> None:
    """Consume whitespace tokens at the cursor."""
    while (token := cursor.peek()) is not None and token[0] == "space":
        cursor.take()


def _raw_group(cursor: _Cursor) -> str:
    """Consume a brace group and return its source text unconverted.

    Args:
        cursor: Cursor at the group or at a single token.

    Returns:
        The raw text inside the braces, or the single token text.
    """
    _skip_spaces(cursor)
    token = cursor.take()
    if token is None:
        return ""
    if token != ("special", "{"):
        return token[1]
    depth, parts = 1, []
    while (token := cursor.take()) is not None:
        if token == ("special", "{"):
            depth += 1
        elif token == ("special", "}"):
            depth -= 1
            if depth == 0:
                break
        parts.append("\\" + token[1] if token[0] == "macro" else token[1])
    return "".join(parts)


def _argument(cursor: _Cursor) -> tuple[str, int]:
    """Convert the next argument: a brace group or a single atom.

    Args:
        cursor: Cursor at the argument.

    Returns:
        HTML of the argument and the number of atoms it holds.
    """
    _skip_spaces(cursor)
    if cursor.peek() == ("special", "{"):
        cursor.take()
        return _sequence(cursor, closing=True)
    atom = _atom(cursor)
    return atom, 1 if atom else 0


def _wrapped(html: str, atoms: int) -> str:
    """Return HTML in parentheses when it holds more than one atom."""
    return f"({html})" if atoms > 1 else html


def _macro(name: str, cursor: _Cursor) -> str:
    """Convert one macro and the arguments it consumes.

    Args:
        name: Macro name without the backslash.
        cursor: Cursor after the macro.

    Returns:
        HTML of the macro.
    """
    if name in _SPACES:
        return _SPACES[name]
    if name in _LITERALS:
        return escape(name)
    if name in _IGNORED:
        return ""
    if name in _TEXT_MACROS:
        return escape(_raw_group(cursor))
    if name in _BOLD_MACROS:
        return f"<b>{_argument(cursor)[0]}</b>"
    if name in _ITALIC_MACROS:
        return f"<i>{escape(_raw_group(cursor))}</i>"
    if name in _STYLE_MACROS:
        return _argument(cursor)[0]
    if name in _FRACTIONS:
        numerator = _wrapped(*_argument(cursor))
        denominator = _wrapped(*_argument(cursor))
        return f"{numerator}/{denominator}"
    if name == "sqrt":
        _skip_spaces(cursor)
        degree = ""
        if cursor.peek() == ("char", "["):
            cursor.take()
            while (token := cursor.take()) is not None and token != ("char", "]"):
                degree += token[1]
        radicand, atoms = _argument(cursor)
        index = f"<sup>{escape(degree)}</sup>" if degree else ""
        return f"{index}√{_wrapped(radicand, atoms) if atoms > 1 else radicand}"
    if name in _FUNCTIONS:
        return f"{name}\u2009"
    symbol = _SYMBOLS.latex_to_text(f"\\{name}").strip()
    if symbol in _OPERATORS:
        return f" {escape(symbol)} "
    return escape(symbol or name)


def _atom(cursor: _Cursor) -> str:
    """Convert the next atom: a group, a macro or a character.

    Args:
        cursor: Cursor at the atom.

    Returns:
        HTML of the atom; empty at the end of the input or a closing brace.
    """
    token = cursor.peek()
    if token is None or token == ("special", "}"):
        return ""
    cursor.take()
    kind, value = token
    if kind == "macro":
        return _macro(value, cursor)
    if token == ("special", "{"):
        return _sequence(cursor, closing=True)[0]
    if kind == "space":
        return ""
    if value == "-":
        return f" {_MINUS} "
    if value in _OPERATORS:
        return f" {escape(value)} "
    if value.isalpha() and value.isascii():
        return f"<i>{value}</i>"
    return escape(value)


def _sequence(cursor: _Cursor, closing: bool) -> tuple[str, int]:
    """Convert atoms up to a closing brace or the end, attaching scripts.

    Args:
        cursor: Cursor at the first atom.
        closing: Whether a closing brace ends the sequence and is consumed.

    Returns:
        HTML of the sequence and the number of atoms it holds.
    """
    parts: list[str] = []
    while (token := cursor.peek()) is not None:
        if token == ("special", "}"):
            if closing:
                cursor.take()
                break
            cursor.take()
            continue
        if token in (("special", "^"), ("special", "_")):
            cursor.take()
            tag = "sup" if token[1] == "^" else "sub"
            script = f"<{tag}>{_argument(cursor)[0].strip()}</{tag}>"
            if parts:
                parts[-1] = parts[-1].rstrip(" \u2009") + script
            else:
                parts.append(script)
            continue
        atom = _atom(cursor)
        if atom:
            parts.append(atom if parts else atom.strip())
    return "".join(parts), len(parts)


def math_html(latex: str) -> str:
    """Convert one LaTeX math expression to HTML.

    Letters become italic, ``^`` and ``_`` become ``<sup>`` and ``<sub>``, symbol
    macros become Unicode characters and fractions become ``a/b``.

    Args:
        latex: Math source without the ``$`` delimiters.

    Returns:
        Escaped HTML wrapped in ``<span class="tex">``.
    """
    html, _ = _sequence(_Cursor(_tokens(latex)), closing=False)
    html = re.sub(r" {2,}", " ", html).strip()
    return f'<span class="tex">{html}</span>'


def text_html(text: str) -> str:
    """Escape a text and convert its ``$...$`` math segments to HTML.

    Args:
        text: Text possibly containing inline LaTeX math.

    Returns:
        HTML of the text.
    """
    parts: list[str] = []
    position = 0
    for match in MATH_SEGMENT.finditer(text):
        parts.append(escape(text[position : match.start()]))
        parts.append(math_html(match.group(1)))
        position = match.end()
    parts.append(escape(text[position:]))
    return "".join(parts)


def math_segments(texts: list[str]) -> dict[str, str]:
    """Return the HTML of every ``$...$`` math segment in some texts.

    Args:
        texts: Texts possibly containing inline LaTeX math.

    Returns:
        Map from each segment source, without the ``$`` delimiters, to its HTML.
    """
    return {
        match.group(1): math_html(match.group(1))
        for text in texts
        for match in MATH_SEGMENT.finditer(text)
    }
