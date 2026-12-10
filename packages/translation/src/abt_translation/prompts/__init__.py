"""Prompt construction from configured templates."""

import regex

from abt_contracts.ir.translation import Genre, GlossaryEntry, TranslationSettings
from abt_translation.batching import Item

_CONTEXT_SEPARATOR = "\n\n"
_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")


def term_pattern(term: str) -> regex.Pattern[str]:
    """Compile a case-insensitive whole-word pattern of a term.

    Args:
        term: Term text.

    Returns:
        Pattern matching the term not surrounded by letters or digits.
    """
    return regex.compile(
        rf"(?<![\p{{L}}\p{{N}}]){regex.escape(term)}(?![\p{{L}}\p{{N}}])", regex.IGNORECASE
    )


def plain_text(text: str) -> str:
    """Return a text without placeholder tags."""
    return _TAG.sub("", text)


def select_glossary(entries: list[GlossaryEntry], items: list[Item]) -> list[GlossaryEntry]:
    """Return the glossary entries whose source term occurs in the items.

    Args:
        entries: Glossary of the book.
        items: Items of a batch.

    Returns:
        Entries found in at least one item text, in glossary order.
    """
    texts = [plain_text(item.text) for item in items]
    return [
        entry for entry in entries if any(term_pattern(entry.source).search(text) for text in texts)
    ]


def glossary_section(settings: TranslationSettings, entries: list[GlossaryEntry]) -> str:
    """Build the glossary section of a user message.

    Args:
        settings: Translation settings.
        entries: Entries used by the batch.

    Returns:
        Glossary section, or an empty string when there are no entries.
    """
    if not entries:
        return ""
    lines = "\n".join(
        settings.glossary_entry.format(source=entry.source, target=entry.target)
        for entry in entries
    )
    return settings.glossary_prompt.format(entries=lines)


def system_prompt(settings: TranslationSettings, genre: Genre) -> str:
    """Build the system message of a genre.

    Args:
        settings: Translation settings.
        genre: Book genre.

    Returns:
        System message with languages and the item marker substituted.
    """
    template = settings.genres[genre].system_prompt
    return template.format(
        source_lang=settings.source_lang,
        target_lang=settings.target_lang,
        item_marker=settings.item_marker,
    )


def format_items(marker: str, items: list[Item]) -> str:
    """Write items as ``<marker> <id>`` lines each followed by the item text.

    Args:
        marker: Item marker.
        items: Items to write.

    Returns:
        Items block.
    """
    return "\n".join(f"{marker} {item.id}\n{item.text}" for item in items)


def user_prompt(
    settings: TranslationSettings,
    items: list[Item],
    context: list[str],
    glossary: list[GlossaryEntry],
) -> str:
    """Build the user message of a batch.

    Args:
        settings: Translation settings.
        items: Items to translate.
        context: Preceding source texts.
        glossary: Glossary entries used by the batch.

    Returns:
        User message with the context, glossary and items substituted.
    """
    return settings.user_prompt.format(
        context=_CONTEXT_SEPARATOR.join(context),
        glossary=glossary_section(settings, glossary),
        items=format_items(settings.item_marker, items),
    )
