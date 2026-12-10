"""Prompt construction from configured templates."""

from abt_contracts.ir.translation import Genre, TranslationSettings
from abt_translation.batching import Item

_CONTEXT_SEPARATOR = "\n\n"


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


def user_prompt(settings: TranslationSettings, items: list[Item], context: list[str]) -> str:
    """Build the user message of a batch.

    Args:
        settings: Translation settings.
        items: Items to translate.
        context: Preceding source texts.

    Returns:
        User message with the context and the items substituted.
    """
    return settings.user_prompt.format(
        context=_CONTEXT_SEPARATOR.join(context),
        items=format_items(settings.item_marker, items),
    )
