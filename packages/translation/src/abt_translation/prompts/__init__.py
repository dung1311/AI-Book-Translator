"""Prompt construction from configured templates."""

import json

from abt_contracts.ir.translation import Genre, TranslationSettings
from abt_translation.batching import Item

_CONTEXT_SEPARATOR = "\n\n"


def system_prompt(settings: TranslationSettings, genre: Genre) -> str:
    """Build the system message of a genre.

    Args:
        settings: Translation settings.
        genre: Book genre.

    Returns:
        System message with languages substituted.
    """
    template = settings.genres[genre].system_prompt
    return template.format(source_lang=settings.source_lang, target_lang=settings.target_lang)


def user_prompt(settings: TranslationSettings, items: list[Item], context: list[str]) -> str:
    """Build the user message of a batch.

    Args:
        settings: Translation settings.
        items: Items to translate.
        context: Preceding source texts.

    Returns:
        User message listing the items as ``{"id", "text"}`` JSON objects.
    """
    payload = json.dumps(
        [{"id": item.id, "text": item.text} for item in items], ensure_ascii=False, indent=1
    )
    return settings.user_prompt.format(context=_CONTEXT_SEPARATOR.join(context), items=payload)
