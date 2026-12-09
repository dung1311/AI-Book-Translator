"""Parsing of a model reply into translations per item id."""

import json

import regex

from abt_translation.errors import InvalidOutputError

_FENCED_JSON = regex.compile(r"^```(?:json)?\s*\n(.*)\n```$", regex.DOTALL)


def parse_reply(reply: str, expected_ids: list[str]) -> dict[str, str]:
    """Parse a ``{"translations": [{"id", "text"}]}`` reply.

    The reply must be the JSON object alone, optionally wrapped in one Markdown code
    fence.

    Args:
        reply: Reply text of the model.
        expected_ids: Item ids sent in the request.

    Returns:
        Translated text per item id.

    Raises:
        InvalidOutputError: If the reply is not valid JSON of the expected shape, or its
            ids are missing, duplicated or unexpected.
    """
    body = reply.strip()
    fenced = _FENCED_JSON.match(body)
    if fenced:
        body = fenced.group(1)
    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise InvalidOutputError(f"reply is not valid JSON: {exc}") from exc
    items = data.get("translations") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise InvalidOutputError("reply lacks a 'translations' list")
    result: dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict):
            raise InvalidOutputError("translation entry is not an object")
        item_id, text = item.get("id"), item.get("text")
        if not isinstance(item_id, str) or not isinstance(text, str):
            raise InvalidOutputError("translation entry lacks string 'id' or 'text'")
        if item_id in result:
            raise InvalidOutputError(f"duplicate id {item_id!r}")
        result[item_id] = text
    expected = set(expected_ids)
    if set(result) != expected:
        missing = sorted(expected - set(result))
        extra = sorted(set(result) - expected)
        raise InvalidOutputError(f"id mismatch: missing {missing}, unexpected {extra}")
    return result
