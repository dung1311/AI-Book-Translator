"""Translation settings and render IR schemas."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from abt_contracts.ir.book import Block, BlockType, ExtractorInfo
from abt_contracts.ir.common import NonNegativeInt, PageNumber, SourceInfo, StrictModel

RENDER_SCHEMA_VERSION = "1.0"

PositiveInt = Annotated[int, Field(ge=1)]
PositiveFloat = Annotated[float, Field(gt=0.0)]


class Genre(StrEnum):
    """Book genre selecting the translation prompt."""

    TECHNICAL = "technical"
    LITERARY = "literary"


class ProviderSettings(StrictModel):
    """OpenAI-compatible chat completions endpoint and sampling settings.

    Attributes:
        base_url: API base URL ending before ``/chat/completions``.
        model: Model identifier.
        temperature: Sampling temperature.
        reasoning_effort: Reasoning effort sent to the server, or ``None`` to omit the
            parameter.
        timeout_s: HTTP timeout per request in seconds.
        max_output_tokens: Maximum completion tokens per request.
        context_window: Context length of the served model in tokens; a request whose
            prompt plus completion reaches it is rejected as possibly truncated.
        rate_limit_max_wait_s: Total seconds a request keeps waiting and retrying
            while the endpoint answers HTTP 429.
        rate_limit_backoff_s: First wait after an HTTP 429 without a ``Retry-After``
            header; each further wait doubles.
    """

    base_url: str
    model: str
    temperature: Annotated[float, Field(ge=0.0, le=2.0)]
    reasoning_effort: Literal["none", "low", "medium", "high"] | None
    timeout_s: PositiveFloat
    max_output_tokens: PositiveInt
    context_window: PositiveInt
    rate_limit_max_wait_s: Annotated[float, Field(ge=0.0)]
    rate_limit_backoff_s: PositiveFloat


class BatchingSettings(StrictModel):
    """Limits for grouping consecutive blocks into one request.

    Attributes:
        max_source_chars: Maximum total source characters per batch.
        max_items: Maximum items per batch.
        context_blocks: Number of preceding source blocks sent as reference context.
        min_capital_words: Fewest words of an all-capital run that is sent with only
            initial capitals and restored to capitals in the translation.
        min_chars_per_token: Fewest characters per prompt token assumed when a batch
            of several items is split before sending because its estimated prompt and
            reply budget exceed the context window.
    """

    max_source_chars: PositiveInt
    max_items: PositiveInt
    context_blocks: NonNegativeInt
    min_capital_words: PositiveInt
    min_chars_per_token: PositiveFloat


class ReviewThresholds(StrictModel):
    """Thresholds that flag a translation for review.

    Attributes:
        min_length_ratio: Minimum translated/source character length ratio.
        max_length_ratio: Maximum translated/source character length ratio.
        min_chars_for_ratio: Minimum source length for the ratio check to apply.
        leftover_words: Function words per source language name whose presence in a
            translation shows untranslated source text; languages without an entry
            are not checked.
        min_leftover_words: Number of such words, case-insensitive, from which a
            translation is flagged.
        length_ratios: ``[minimum, maximum]`` length ratio per source language name,
            replacing ``min_length_ratio`` and ``max_length_ratio``.
        min_chars_for_ratio_by_language: Minimum source length for the ratio check per
            source language name, replacing ``min_chars_for_ratio``.
        leftover_letters: Regular expression per source language name matching the
            letters of its script; such letters in a translation are untranslated text.
        min_leftover_letters: Number of leftover or stray letters from which a
            translation is flagged.
        stray_letters: Regular expression of letters that never belong to a
            translation; such letters absent from the source are flagged as stray.
        number_genres: Genres whose translations are flagged when a number of the
            source is missing from them.
        number_pattern: Regular expression matching a number of the source or the
            translation.
        number_separators: Regular expression of the group and decimal separators
            removed from a matched number before comparing.
    """

    min_length_ratio: PositiveFloat
    max_length_ratio: PositiveFloat
    min_chars_for_ratio: PositiveInt
    leftover_words: dict[str, list[str]]
    min_leftover_words: PositiveInt
    length_ratios: dict[str, Annotated[list[PositiveFloat], Field(min_length=2, max_length=2)]]
    min_chars_for_ratio_by_language: dict[str, PositiveInt]
    leftover_letters: dict[str, str]
    min_leftover_letters: PositiveInt
    stray_letters: str
    number_genres: list[Annotated[Genre, Field(strict=False)]]
    number_pattern: str
    number_separators: str


class GenrePrompt(StrictModel):
    """Prompt set of one genre.

    Attributes:
        system_prompt: System message; ``{source_lang}``, ``{target_lang}`` and
            ``{item_marker}`` are substituted.
    """

    system_prompt: str


class NotesPrompt(StrictModel):
    """Templates of the book notes section of a user message.

    Attributes:
        section: Notes section template; ``{parts}`` is substituted. The section
            replaces ``{notes}`` when a batch has notes, otherwise ``{notes}`` is
            replaced by an empty string.
        summary: Book summary part; ``{text}`` is substituted.
        style: Style guide part; ``{text}`` is substituted.
        address: Forms of address part; ``{entries}`` is substituted.
        address_entry: One form of address line; ``{speaker}``, ``{listener}``,
            ``{self_term}`` and ``{other_term}`` are substituted.
        max_address_entries: Most forms of address sent with one batch.
        memory: Translation memory part; ``{entries}`` is substituted.
        memory_entry: One translation memory line; ``{source}`` and ``{target}`` are
            substituted.
    """

    section: str
    summary: str
    style: str
    address: str
    address_entry: str
    max_address_entries: PositiveInt
    memory: str
    memory_entry: str


class TranslationSettings(StrictModel):
    """Settings of the translation step.

    Attributes:
        source_lang: Source language name used in prompts.
        target_lang: Target language name used in prompts.
        target_lang_code: BCP 47 code of the target language.
        prompt_version: Version label included in cache keys.
        item_marker: Marker starting the id line of each item in prompts and replies.
        translate_types: Block types whose text is translated.
        untranslated_sections: Regex matched against whole heading texts,
            case-insensitively; blocks after a matching heading up to the next heading
            are kept in the source language.
        max_attempts: Attempts per batch and per single item before giving up.
        provider: Model endpoint settings.
        batching: Batch limits.
        review: Review thresholds.
        user_prompt: User message template; ``{context}``, ``{notes}``, ``{glossary}``
            and ``{items}`` are substituted.
        glossary_prompt: Glossary section template; ``{entries}`` is substituted. The
            section replaces ``{glossary}`` when a batch contains glossary terms,
            otherwise ``{glossary}`` is replaced by an empty string.
        glossary_entry: Template of one glossary line; ``{source}`` and ``{target}``
            are substituted.
        notes: Templates of the book notes section.
        genres: Prompt set per genre.
        language_rules: Instructions per source language name appended to the system
            message.
        term_suffixes: Regex of word endings, such as plural endings, that a glossary
            term may carry in the text, per source language name.
    """

    source_lang: str
    target_lang: str
    target_lang_code: str
    prompt_version: str
    item_marker: Annotated[str, Field(min_length=1, pattern=r"^\S+$")]
    translate_types: Annotated[list[Annotated[BlockType, Field(strict=False)]], Field(min_length=1)]
    untranslated_sections: str
    max_attempts: PositiveInt
    provider: ProviderSettings
    batching: BatchingSettings
    review: ReviewThresholds
    user_prompt: str
    glossary_prompt: str
    glossary_entry: str
    notes: NotesPrompt
    genres: dict[Annotated[Genre, Field(strict=False)], GenrePrompt]
    language_rules: dict[str, str]
    term_suffixes: dict[str, str]


class GlossaryEntry(StrictModel):
    """Required translation of a source term.

    Attributes:
        source: Term as written in the source language.
        target: Translation to use for the term.
    """

    source: Annotated[str, Field(min_length=1)]
    target: Annotated[str, Field(min_length=1)]


class AddressEntry(StrictModel):
    """How one character refers to themself and to another in dialogue.

    Attributes:
        speaker: Name of the speaking character.
        listener: Name of the character spoken to.
        self_term: Word the speaker uses for themself.
        other_term: Word the speaker uses for the listener.
        from_chapter: First chapter the entry applies to; 0 for the whole book. A later
            entry of the same speaker and listener replaces it from its own chapter.
    """

    speaker: Annotated[str, Field(min_length=1)]
    listener: Annotated[str, Field(min_length=1)]
    self_term: Annotated[str, Field(min_length=1)]
    other_term: Annotated[str, Field(min_length=1)]
    from_chapter: NonNegativeInt = 0


class MemoryReference(StrictModel):
    """A translation approved by the user for a passage similar to one being translated.

    Attributes:
        source: Source text without placeholders.
        target: Approved translation without placeholders.
    """

    source: str
    target: str


class BookNotes(StrictModel):
    """Book-level guidance sent with translation batches.

    Attributes:
        summary: Short summary of the book; empty when unknown.
        style: Style guide of the translation; empty when unset.
        address: Forms of address between characters.
    """

    summary: str
    style: str
    address: list[AddressEntry]


class TranslationStatus(StrEnum):
    """Outcome of translating one block."""

    TRANSLATED = "translated"
    FAILED = "failed"
    SKIPPED = "skipped"


class BlockTranslation(StrictModel):
    """Translation of one block.

    Attributes:
        status: Outcome; ``skipped`` for block types that are not translated.
        text: Translated text with the source placeholders, or ``None`` when not
            translated.
        cells: Translated table cell texts in source row/cell order, for tables.
        review: Reasons the translation needs human review.
        error: Last validation error for failed blocks.
    """

    status: TranslationStatus
    text: str | None
    cells: list[list[str]] | None = None
    review: list[str] = Field(default_factory=list)
    error: str | None = None


class RenderBlock(Block):
    """Source block with its translation.

    Attributes:
        translation: Translation of the block.
    """

    translation: BlockTranslation


class TranslationInfo(StrictModel):
    """Parameters of the translation run.

    Attributes:
        source_lang: Source language name.
        target_lang: Target language name.
        target_lang_code: BCP 47 code of the target language.
        genre: Book genre.
        model: Model identifier.
        prompt_version: Prompt version label.
    """

    source_lang: str
    target_lang: str
    target_lang_code: str
    genre: Genre
    model: str
    prompt_version: str


class RenderDocument(StrictModel):
    """Source structure plus the chosen translation of every block.

    Attributes:
        schema_version: Render IR schema version.
        source_schema_version: Schema version of the source IR.
        source: Identity of the source PDF.
        page_count: Number of pages in the source PDF.
        extractor: Extraction backend that produced the source IR.
        translation: Translation run parameters.
        blocks: Blocks in reading order with translations.
    """

    schema_version: str
    source_schema_version: str
    source: SourceInfo
    page_count: PageNumber
    extractor: ExtractorInfo
    translation: TranslationInfo
    blocks: list[RenderBlock]
