"""Placeholder checks of a translated text against its source."""

from collections import Counter

import regex

_TAG = regex.compile(r"<(/?)([A-Za-z][A-Za-z0-9_]*)(/?)>")
_PAIRED_NAME = regex.compile(r"^m\d+$")


def tag_tokens(text: str) -> Counter[str]:
    """Count every tag-shaped token of a text.

    Args:
        text: Text with placeholders.

    Returns:
        Multiset of tag tokens such as ``<m1>``, ``</m1>`` and ``<x2/>``.
    """
    return Counter(match.group(0) for match in _TAG.finditer(text))


def restore_tag_case(source: str, translation: str) -> str:
    """Rewrite tag names of a translation to the letter case used in the source.

    Args:
        source: Source text.
        translation: Translated text.

    Returns:
        The translation with every tag whose name equals a source tag name ignoring
        case renamed to the source spelling; other text is unchanged.
    """
    names = {match.group(2).lower(): match.group(2) for match in _TAG.finditer(source)}

    def rename(match: regex.Match[str]) -> str:
        closing, name, self_closing = match.groups()
        original = names.get(name.lower(), name)
        return f"<{closing}{original}{self_closing}>"

    return _TAG.sub(rename, translation)


def restore_pair_name(source: str, translation: str) -> str:
    """Rename one misnamed tag pair of a translation to the missing source pair.

    Args:
        source: Source text.
        translation: Translated text.

    Returns:
        The translation with its only unexpected tag pair renamed to the source's only
        missing ``<mN>`` pair when each pair occurs once and the renamed translation
        passes ``placeholder_error``; otherwise the translation unchanged.
    """
    source_tokens = tag_tokens(source)
    translation_tokens = tag_tokens(translation)
    missing = source_tokens - translation_tokens
    unexpected = translation_tokens - source_tokens
    missing_name = _pair_name(missing)
    unexpected_name = _pair_name(unexpected)
    if missing_name is None or unexpected_name is None or not _PAIRED_NAME.match(missing_name):
        return translation

    def rename(match: regex.Match[str]) -> str:
        closing, name, self_closing = match.groups()
        if name != unexpected_name:
            return match.group(0)
        return f"<{closing}{missing_name}{self_closing}>"

    renamed = _TAG.sub(rename, translation)
    return renamed if placeholder_error(source, renamed) is None else translation


def drop_extra_pairs(source: str, translation: str) -> str:
    """Remove paired ``<mN>`` tags whose name does not occur in the source.

    Args:
        source: Source text.
        translation: Translated text.

    Returns:
        The translation without the opening and closing tags of every such name when
        each of them occurs as many times opening as closing; the enclosed text is kept.
        Otherwise the translation unchanged.
    """
    source_names = {match.group(2) for match in _TAG.finditer(source)}
    opened: Counter[str] = Counter()
    closed: Counter[str] = Counter()
    for match in _TAG.finditer(translation):
        closing, name, self_closing = match.groups()
        if self_closing or name in source_names or not _PAIRED_NAME.match(name):
            continue
        (closed if closing else opened)[name] += 1
    extra = {name for name in opened | closed if opened[name] == closed[name]}
    if not extra:
        return translation

    def strip(match: regex.Match[str]) -> str:
        return "" if match.group(2) in extra and not match.group(3) else match.group(0)

    return _TAG.sub(strip, translation)


def _pair_name(tokens: Counter[str]) -> str | None:
    """Return the name of a multiset holding exactly one opening and one closing tag.

    Args:
        tokens: Tag tokens.

    Returns:
        The shared tag name, or ``None`` for any other multiset.
    """
    if sorted(tokens.values()) != [1, 1]:
        return None
    names: set[str] = set()
    closings: set[str] = set()
    for token in tokens:
        match = _TAG.fullmatch(token)
        if match is None or match.group(3):
            return None
        names.add(match.group(2))
        closings.add(match.group(1))
    return names.pop() if len(names) == 1 and closings == {"", "/"} else None


def placeholder_error(source: str, translation: str) -> str | None:
    """Check that a translation keeps the placeholders of its source.

    The translation must contain exactly the tag tokens of the source, and its paired
    ``<mN>`` tags must be balanced and properly nested.

    Args:
        source: Source text.
        translation: Translated text.

    Returns:
        Description of the first problem found, or ``None`` when the placeholders match.
    """
    if source.strip() and not translation.strip():
        return "empty translation"
    expected = tag_tokens(source)
    found = tag_tokens(translation)
    if expected != found:
        missing = sorted((expected - found).elements())
        extra = sorted((found - expected).elements())
        return f"placeholder mismatch: missing {missing}, unexpected {extra}"
    stack: list[str] = []
    for match in _TAG.finditer(translation):
        closing, name, self_closing = match.groups()
        if self_closing or not _PAIRED_NAME.match(name):
            continue
        if not closing:
            stack.append(name)
        elif not stack or stack.pop() != name:
            return f"tag </{name}> closes out of order"
    if stack:
        return f"unclosed tags: {stack}"
    return None


def missing_pairs(source: str, translation: str) -> list[str]:
    """Return the paired tags of a source that a translation drops entirely.

    Args:
        source: Source text.
        translation: Translated text.

    Returns:
        Sorted names of ``<mN>`` pairs whose opening and closing tags are both absent
        from the translation, when that is its only placeholder problem; otherwise an
        empty list.
    """
    missing = tag_tokens(source) - tag_tokens(translation)
    if not missing or tag_tokens(translation) - tag_tokens(source):
        return []
    names: set[str] = set()
    for token in missing:
        match = _TAG.fullmatch(token)
        if match is None or match.group(3) or not _PAIRED_NAME.match(match.group(2)):
            return []
        names.add(match.group(2))
    for name in names:
        if missing[f"<{name}>"] != missing[f"</{name}>"]:
            return []
    reduced = _TAG.sub(lambda match: "" if match.group(2) in names else match.group(0), source)
    if placeholder_error(reduced, translation) is not None:
        return []
    return sorted(names)
