"""Parsing of a model reply into translations per item id."""

import regex

from abt_translation.errors import InvalidOutputError

_FENCE = "```"
_WHITESPACE_RUN = regex.compile(r"\s+")


def parse_reply(reply: str, marker: str, expected_ids: list[str]) -> dict[str, str]:
    """Parse a reply made of ``<marker> <id>`` lines each followed by a translation.

    One Markdown code fence around the whole reply is accepted. Whitespace inside a
    translation, including line breaks, is collapsed to single spaces.

    Args:
        reply: Reply text of the model.
        marker: Item marker.
        expected_ids: Item ids sent in the request.

    Returns:
        Translated text per item id.

    Raises:
        InvalidOutputError: If text precedes the first id line, an id is missing,
            duplicated or unexpected, or a translation is empty.
    """
    lines = reply.strip().splitlines()
    if len(lines) >= 2 and lines[0].startswith(_FENCE) and lines[-1].strip() == _FENCE:
        lines = lines[1:-1]
    id_line = regex.compile(rf"^{regex.escape(marker)}\s+(\S+)\s*$")
    parts: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in lines:
        match = id_line.match(line.strip())
        if match:
            item_id = match.group(1)
            if item_id in parts:
                raise InvalidOutputError(f"duplicate id {item_id!r}")
            current = parts[item_id] = []
        elif current is not None:
            current.append(line)
        elif line.strip():
            raise InvalidOutputError(f"text before the first id line: {line[:80]!r}")
    expected = set(expected_ids)
    if set(parts) != expected:
        missing = sorted(expected - set(parts))
        extra = sorted(set(parts) - expected)
        raise InvalidOutputError(f"id mismatch: missing {missing}, unexpected {extra}")
    result: dict[str, str] = {}
    for item_id, text_lines in parts.items():
        text = _WHITESPACE_RUN.sub(" ", " ".join(text_lines)).strip()
        if not text:
            raise InvalidOutputError(f"empty translation for {item_id!r}")
        result[item_id] = text
    return result
