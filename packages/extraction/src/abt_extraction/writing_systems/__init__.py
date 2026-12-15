"""Script-specific paragraph joining rules."""

import unicodedata

import regex

_UNSPACED = regex.compile(
    r"[\p{Han}\p{Hiragana}\p{Katakana}\p{Thai}\p{Lao}\p{Khmer}\p{Myanmar}"
    r"\u3000-\u303f\uff00-\uffef\u30fc]"
)
_SPACE = " "
_HYPHENS = str.maketrans({"\u2010": "-", "\u2011": "-"})
_RTL_LETTER = regex.compile(r"[\p{Arabic}\p{Hebrew}\p{Syriac}\p{Thaana}\p{Nko}]")
_LETTER = regex.compile(r"\p{L}")
_LEADING_PUNCTUATION = regex.compile(r"^(\s*)([.,:;!?\u060c\u061b\u061f\u06d4]+)")
_SPACE_BEFORE_MARK = regex.compile(r"\s+(?=\p{M})")
_PRESENTATION_FORM = regex.compile(r"[\ufb1d-\ufdff\ufe70-\ufefc]")
_VARIANT_IDEOGRAPH = regex.compile(r"[\u2f00-\u2fdf\uf900-\ufaff\U0002f800-\U0002fa1f]")


def normalize_ideographs(text: str) -> str:
    """Replace Kangxi radicals and CJK compatibility ideographs by unified ideographs.

    Args:
        text: Text from a PDF text layer.

    Returns:
        The text with each such character replaced by its NFKC form; other characters,
        such as fullwidth punctuation, are unchanged.
    """
    return _VARIANT_IDEOGRAPH.sub(lambda match: unicodedata.normalize("NFKC", match.group(0)), text)


def normalize_hyphens(text: str) -> str:
    """Replace the Unicode hyphen and non-breaking hyphen by the ASCII hyphen-minus.

    Args:
        text: Text from a PDF text layer.

    Returns:
        The text with U+2010 and U+2011 replaced by ``-``.
    """
    return text.translate(_HYPHENS)


def normalize_presentation_forms(text: str) -> str:
    """Replace Arabic and Hebrew presentation forms by their base letters.

    Args:
        text: Text from a PDF text layer.

    Returns:
        The text with each contextual glyph form or ligature replaced by its NFKC
        letters.
    """
    return _PRESENTATION_FORM.sub(lambda match: unicodedata.normalize("NFKC", match.group(0)), text)


def right_to_left(text: str) -> bool:
    """Return whether most letters of a text belong to a right-to-left script.

    Args:
        text: Text of a line or block.

    Returns:
        True when right-to-left letters outnumber the other letters.
    """
    letters = len(_LETTER.findall(text))
    return letters > 0 and 2 * len(_RTL_LETTER.findall(text)) > letters


def leading_punctuation(text: str) -> tuple[str, str]:
    """Split sentence punctuation from the start of a line.

    Args:
        text: Start of a line.

    Returns:
        The punctuation found before any letter, and the text without it.
    """
    match = _LEADING_PUNCTUATION.match(text)
    if match is None:
        return "", text
    return match.group(2), match.group(1) + text[match.end() :]


def attach_marks(text: str) -> str:
    """Remove whitespace in front of combining marks.

    Args:
        text: Text of a line.

    Returns:
        The text with each combining mark joined to the character before its spaces.
    """
    return _SPACE_BEFORE_MARK.sub("", text)


def unspaced(char: str) -> bool:
    """Return whether a character belongs to a script written without word spaces.

    Args:
        char: One character.

    Returns:
        True for Chinese, Japanese, Thai, Lao, Khmer and Burmese letters and for CJK
        and fullwidth punctuation.
    """
    return bool(_UNSPACED.match(char))


def separator(before: str, after: str) -> str:
    """Return the text put between two pieces of a paragraph joined at a line break.

    Args:
        before: Text ending at the break.
        after: Text starting after the break.

    Returns:
        An empty string when the character on either side of the break belongs to a
        script written without word spaces, otherwise a space.
    """
    head, tail = before.rstrip(), after.lstrip()
    if (head and unspaced(head[-1])) or (tail and unspaced(tail[0])):
        return ""
    return _SPACE


def join_pieces(pieces: list[str]) -> str:
    """Join pieces of a paragraph broken at line breaks.

    Args:
        pieces: Texts in reading order.

    Returns:
        The stripped pieces joined with ``separator``.
    """
    text = ""
    for piece in (piece.strip() for piece in pieces):
        if not piece:
            continue
        text = f"{text}{separator(text, piece)}{piece}" if text else piece
    return text
