"""Comparison of recognised table text with the PDF text layer."""

import unicodedata
from collections import Counter
from dataclasses import dataclass

import regex
from pylatexenc.latex2text import LatexNodes2Text, MacroTextSpec, get_default_latex_context_db
from pylatexenc.latexwalker import LatexMacroNode

from abt_contracts.ir.book import TableCell

_TEXT_CHAR = regex.compile(r"[\p{L}\p{N}]")


def _unknown_macro_text(node: LatexMacroNode, l2tobj: LatexNodes2Text | None = None) -> str:
    """Render a LaTeX macro unknown to ``pylatexenc`` as its name.

    Args:
        node: Macro node.
        l2tobj: Converter instance, unused.

    Returns:
        The macro name surrounded by spaces.
    """
    return f" {node.macroname} "


def _build_converter() -> LatexNodes2Text:
    """Create a LaTeX-to-text converter that keeps the names of unknown macros.

    Returns:
        Converter rendering math as text.
    """
    context = get_default_latex_context_db().filter_context()
    context.set_unknown_macro_spec(MacroTextSpec("", simplify_repl=_unknown_macro_text))
    return LatexNodes2Text(latex_context=context, math_mode="text")


_CONVERTER = _build_converter()


@dataclass(frozen=True)
class TextAgreement:
    """Character-level agreement between recognised text and the PDF text layer.

    Attributes:
        precision: Share of recognised characters found in the PDF characters.
        recall: Share of PDF characters found in the recognised characters.
    """

    precision: float
    recall: float


def latex_to_text(text: str) -> str:
    """Convert LaTeX in a text to plain Unicode text.

    Symbols become Unicode characters, structures become text (``\\frac{a}{b}`` →
    ``a/b``), and macros unknown to ``pylatexenc`` keep their name.

    Args:
        text: Text possibly containing LaTeX.

    Returns:
        The plain-text rendering.
    """
    return _CONVERTER.latex_to_text(text)


def _characters(text: str) -> Counter[str]:
    """Count normalised letters and digits of a text.

    Args:
        text: Input text.

    Returns:
        Multiset of lower-case NFKC-normalised letter and digit characters.
    """
    normalised = unicodedata.normalize("NFKC", text).lower()
    return Counter(_TEXT_CHAR.findall(normalised))


def measure_agreement(rows: list[list[TableCell]], pdf_words: list[str]) -> TextAgreement:
    """Measure how well recognised table text matches the PDF words inside the table.

    Args:
        rows: Recognised table rows.
        pdf_words: Texts of PDF word cells inside the table region.

    Returns:
        Precision and recall over character multisets; both 0.0 when either side has
        no letters or digits.
    """
    recognised = _characters(" ".join(latex_to_text(cell.text) for row in rows for cell in row))
    reference = _characters(" ".join(pdf_words))
    common = sum((recognised & reference).values())
    recognised_total = sum(recognised.values())
    reference_total = sum(reference.values())
    if not recognised_total or not reference_total:
        return TextAgreement(precision=0.0, recall=0.0)
    return TextAgreement(precision=common / recognised_total, recall=common / reference_total)
