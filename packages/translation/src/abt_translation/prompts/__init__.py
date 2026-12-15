"""Prompt construction from configured templates."""

import regex

from abt_contracts.ir.translation import (
    AddressEntry,
    BookNotes,
    Genre,
    GlossaryEntry,
    MemoryReference,
    TranslationSettings,
)
from abt_translation.batching import Item

_CONTEXT_SEPARATOR = "\n\n"
_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")


def term_pattern(term: str, suffix: str = "") -> regex.Pattern[str]:
    """Compile a case-insensitive whole-word pattern of a term.

    Args:
        term: Term text.
        suffix: Regex of an optional word ending the term may carry, or ``""``.

    Returns:
        Pattern matching the term, with an optional ending, not surrounded by letters
        or digits.
    """
    ending = f"(?:{suffix})?" if suffix else ""
    return regex.compile(
        rf"(?<![\p{{L}}\p{{N}}]){regex.escape(term)}{ending}(?![\p{{L}}\p{{N}}])",
        regex.IGNORECASE,
    )


def plain_text(text: str) -> str:
    """Return a text without placeholder tags."""
    return _TAG.sub("", text)


def select_glossary(
    entries: list[GlossaryEntry], items: list[Item], suffix: str = ""
) -> list[GlossaryEntry]:
    """Return the glossary entries whose source term occurs in the items.

    Args:
        entries: Glossary of the book.
        items: Items of a batch.
        suffix: Regex of an optional word ending a term may carry, or ``""``.

    Returns:
        Entries found in at least one item text, in glossary order.
    """
    texts = [plain_text(item.text) for item in items]
    folded = [text.casefold() for text in texts]
    return [
        entry
        for entry in entries
        if any(
            term_pattern(entry.source, suffix).search(text)
            for text, lowered in zip(texts, folded, strict=True)
            if entry.source.casefold() in lowered
        )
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


def address_in_chapter(entries: list[AddressEntry], chapter: int) -> list[AddressEntry]:
    """Return the forms of address in force in a chapter.

    Args:
        entries: Forms of address of the book.
        chapter: Chapter number; 0 for text before the first chapter.

    Returns:
        For each speaker and listener, the entry with the highest ``from_chapter`` not
        above ``chapter``, in the order of ``entries``.
    """
    current: dict[tuple[str, str], AddressEntry] = {}
    for entry in entries:
        key = (entry.speaker, entry.listener)
        if entry.from_chapter <= chapter and (
            key not in current or entry.from_chapter > current[key].from_chapter
        ):
            current[key] = entry
    return [entry for entry in entries if current.get((entry.speaker, entry.listener)) is entry]


def select_address(
    entries: list[AddressEntry], texts: list[str], limit: int, chapter: int
) -> list[AddressEntry]:
    """Return the forms of address in force whose speaker or listener is named in the texts.

    Entries naming both characters come first.

    Args:
        entries: Forms of address of the book.
        texts: Item and context texts of a batch.
        limit: Most entries returned.
        chapter: Chapter number of the batch.

    Returns:
        Selected entries.
    """
    entries = address_in_chapter(entries, chapter)
    plain = [plain_text(text) for text in texts]

    def named(name: str) -> bool:
        pattern = term_pattern(name)
        return any(pattern.search(text) for text in plain)

    scored = []
    for index, entry in enumerate(entries):
        hits = named(entry.speaker) + named(entry.listener)
        if hits:
            scored.append((-hits, index, entry))
    return [entry for _hits, _index, entry in sorted(scored, key=lambda row: row[:2])[:limit]]


def notes_section(
    settings: TranslationSettings,
    notes: BookNotes | None,
    texts: list[str],
    chapter: int,
    references: list[MemoryReference] | None = None,
) -> str:
    """Build the book notes section of a user message.

    Args:
        settings: Translation settings.
        notes: Book notes, or ``None`` when the book has none.
        texts: Item and context texts of the batch, used to select forms of address.
        chapter: Chapter number of the batch, used to select forms of address.
        references: Approved translations of similar passages, or ``None``.

    Returns:
        Notes section, or an empty string when there is nothing to send.
    """
    templates = settings.notes
    parts: list[str] = []
    if references:
        lines = "\n".join(
            templates.memory_entry.format(source=reference.source, target=reference.target)
            for reference in references
        )
        parts.append(templates.memory.format(entries=lines))
    if notes is None:
        return templates.section.format(parts="\n".join(parts)) if parts else ""
    if notes.summary.strip():
        parts.append(templates.summary.format(text=notes.summary.strip()))
    if notes.style.strip():
        parts.append(templates.style.format(text=notes.style.strip()))
    address = select_address(notes.address, texts, templates.max_address_entries, chapter)
    if address:
        lines = "\n".join(
            templates.address_entry.format(
                speaker=entry.speaker,
                listener=entry.listener,
                self_term=entry.self_term,
                other_term=entry.other_term,
            )
            for entry in address
        )
        parts.append(templates.address.format(entries=lines, target_lang=settings.target_lang))
    if not parts:
        return ""
    return templates.section.format(parts="\n".join(parts))


def system_prompt(settings: TranslationSettings, genre: Genre) -> str:
    """Build the system message of a genre.

    Args:
        settings: Translation settings.
        genre: Book genre.

    Returns:
        System message with languages and the item marker substituted, followed by the
        rule of the source language when one is configured.
    """
    template = settings.genres[genre].system_prompt
    message = template.format(
        source_lang=settings.source_lang,
        target_lang=settings.target_lang,
        item_marker=settings.item_marker,
    )
    rule = settings.language_rules.get(settings.source_lang)
    return f"{message.rstrip()}\n- {rule}" if rule else message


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
    notes: str,
) -> str:
    """Build the user message of a batch.

    Args:
        settings: Translation settings.
        items: Items to translate.
        context: Preceding source texts.
        glossary: Glossary entries used by the batch.
        notes: Book notes section of the batch.

    Returns:
        User message with the notes, context, glossary and items substituted.
    """
    return settings.user_prompt.format(
        notes=notes,
        context=_CONTEXT_SEPARATOR.join(context),
        glossary=glossary_section(settings, glossary),
        items=format_items(settings.item_marker, items),
    )
