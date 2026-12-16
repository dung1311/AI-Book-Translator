"""Translation of a source IR into a render IR."""

import logging
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import regex

from abt_contracts.ir.book import Block, BlockType, BookDocument
from abt_contracts.ir.translation import (
    RENDER_SCHEMA_VERSION,
    BatchingSettings,
    BlockTranslation,
    BookNotes,
    Genre,
    GlossaryEntry,
    MemoryReference,
    RenderBlock,
    RenderDocument,
    TranslationInfo,
    TranslationSettings,
    TranslationStatus,
)
from abt_translation.batching import Batch, Item, collect_items, kept_blocks, make_batches
from abt_translation.cache import CacheStore, cache_key
from abt_translation.errors import (
    InvalidOutputError,
    OutputTruncatedError,
    SourceIrError,
    TranslationStopped,
)
from abt_translation.metrics import CACHE_LOOKUPS, MEMORY_REFERENCES, REPLIES
from abt_translation.prompts import (
    glossary_section,
    notes_section,
    plain_text,
    select_glossary,
    system_prompt,
    user_prompt,
)
from abt_translation.providers.openai_compatible import OpenAICompatibleProvider
from abt_translation.validation.placeholders import (
    drop_extra_pairs,
    missing_pairs,
    placeholder_error,
    restore_pair_name,
    restore_tag_case,
)
from abt_translation.validation.reply import parse_reply

SUPPORTED_SOURCE_MAJOR = "1"
CACHE_FILE_NAME = "translation-cache.jsonl"

_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")
_LETTER = regex.compile(r"\p{L}")
_WORD = regex.compile(r"\p{L}+")
_MAX_LISTED = 5

MemoryLookup = Callable[[list[str]], list[MemoryReference]]

LOST_FORMATTING = "lost formatting"
LEFTOVER_LETTERS = "leftover source letters: "
STRAY_LETTERS = "stray letters: "
_VALID = "valid"
_INVALID = "invalid"
_HIT = "hit"
_MISS = "miss"

_log = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int], None]
StopCheck = Callable[[], bool]


@dataclass
class BatchOutcome:
    """Translations and final errors per item id."""

    texts: dict[str, str] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


@dataclass
class RunStats:
    """Counters of a translation run.

    Attributes:
        requests: Model requests sent.
        tokens_in: Prompt tokens.
        tokens_out: Completion tokens.
        cached_items: Items served from the cache.
    """

    requests: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cached_items: int = 0


def load_source_ir(path: Path) -> BookDocument:
    """Read and validate a source IR file.

    Args:
        path: Path to ``source.ir.json``.

    Returns:
        The book document.

    Raises:
        SourceIrError: If the file cannot be read, is invalid, or has an unsupported
            major schema version.
    """
    try:
        document = BookDocument.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SourceIrError(f"Cannot read source IR {path}: {exc}") from exc
    major = document.schema_version.split(".")[0]
    if major != SUPPORTED_SOURCE_MAJOR:
        raise SourceIrError(
            f"Unsupported source IR schema {document.schema_version}; "
            f"expected major {SUPPORTED_SOURCE_MAJOR}"
        )
    return document


def _selected_batches(
    items: list[Item], wanted: set[str], settings: BatchingSettings
) -> list[Batch]:
    """Group the consecutive items of selected blocks into batches.

    Args:
        items: All items of the book in reading order.
        wanted: Ids of the selected blocks.
        settings: Batch limits.

    Returns:
        Batches of selected items, starting a new batch at each chapter heading; the
        context of a batch is the text of up to ``context_blocks`` non-cell items
        preceding its first item in ``items``.
    """
    batches: list[Batch] = []
    current: list[Item] = []
    chars = 0
    previous: list[str] = []
    context: list[str] = []
    for item in items:
        selected = item.block_id in wanted
        full = len(current) >= settings.max_items
        too_long = chars + len(item.text) > settings.max_source_chars
        if current and (not selected or full or too_long or item.chapter_start):
            batches.append(Batch(items=current, context=context, chapter=current[0].chapter))
            current, chars = [], 0
        if selected:
            if not current:
                context = previous[-settings.context_blocks :] if settings.context_blocks else []
            current.append(item)
            chars += len(item.text)
        if item.cell is None:
            previous.append(item.text)
    if current:
        batches.append(Batch(items=current, context=context, chapter=current[0].chapter))
    return batches


class Translator:
    """Translate the blocks of a book with validation, retries and a resumable cache."""

    def __init__(
        self,
        settings: TranslationSettings,
        genre: Genre,
        provider: OpenAICompatibleProvider,
        cache: CacheStore,
        glossary: list[GlossaryEntry],
        notes: BookNotes | None = None,
        memory: MemoryLookup | None = None,
    ) -> None:
        """Create a translator.

        Args:
            settings: Translation settings.
            genre: Book genre.
            provider: Model provider.
            cache: Translation cache.
            glossary: Required term translations; entries are sent with the batches
                whose items contain the term.
            notes: Book summary, style guide and forms of address, or ``None``.
            memory: Lookup of approved translations of passages similar to the given
                plain source texts, sent with the batches that are not cached, or ``None``.
        """
        self._settings = settings
        self._genre = genre
        self._provider = provider
        self._cache = cache
        self._glossary = glossary
        self._term_suffix = settings.term_suffixes.get(settings.source_lang, "")
        self._notes = notes
        self._memory = memory
        self._system = system_prompt(settings, genre)
        review = settings.review
        language = settings.source_lang
        self._leftover_words = {word.lower() for word in review.leftover_words.get(language, [])}
        pattern = review.leftover_letters.get(language)
        self._leftover_letters = regex.compile(pattern) if pattern else None
        self._stray_letters = regex.compile(review.stray_letters)
        self._kept_sections = regex.compile(settings.untranslated_sections, regex.IGNORECASE)
        self._length_ratio = review.length_ratios.get(
            language, [review.min_length_ratio, review.max_length_ratio]
        )
        self._min_chars_for_ratio = review.min_chars_for_ratio_by_language.get(
            language, review.min_chars_for_ratio
        )
        self._numbers = (
            regex.compile(review.number_pattern) if genre in review.number_genres else None
        )
        self._number_separators = regex.compile(review.number_separators)
        self.stats = RunStats()

    def _key(self, item: Item, context: list[str]) -> str:
        """Return the cache key of an item in its batch context."""
        entries = select_glossary(self._glossary, [item], self._term_suffix)
        notes = notes_section(self._settings, self._notes, [item.text, *context], item.chapter)
        extra = [glossary_section(self._settings, entries)] if entries else []
        if notes:
            extra.append(notes)
        return cache_key(
            item.text,
            self._system,
            self._settings.user_prompt,
            self._settings.provider.model,
            context,
            extra,
        )

    def _prompt(
        self, items: list[Item], context: list[str], references: list[MemoryReference]
    ) -> str:
        """Build the user message of a request.

        Args:
            items: Items to translate.
            context: Context texts.
            references: Approved translations of similar passages.

        Returns:
            User message with the glossary entries and notes that concern the items.
        """
        notes = notes_section(
            self._settings,
            self._notes,
            [*(item.text for item in items), *context],
            items[0].chapter,
            references,
        )
        return user_prompt(
            self._settings,
            items,
            context,
            select_glossary(self._glossary, items, self._term_suffix),
            notes,
        )

    def _over_budget(
        self, items: list[Item], context: list[str], references: list[MemoryReference]
    ) -> bool:
        """Return whether a request may not fit the context window.

        The prompt size in tokens is estimated from its length in characters with
        ``batching.min_chars_per_token``; the reply is budgeted at
        ``provider.max_output_tokens``.

        Args:
            items: Items to translate.
            context: Context texts.
            references: Approved translations of similar passages.

        Returns:
            Whether the estimated prompt plus the reply budget exceeds the window.
        """
        provider = self._settings.provider
        chars = len(self._system) + len(self._prompt(items, context, references))
        estimate = chars / self._settings.batching.min_chars_per_token
        return estimate + provider.max_output_tokens > provider.context_window

    def _request(
        self, items: list[Item], context: list[str], references: list[MemoryReference]
    ) -> dict[str, str]:
        """Send one request for items and parse the reply.

        The glossary entries whose terms occur in the items are included in the prompt.

        Args:
            items: Items to translate.
            context: Context texts.
            references: Approved translations of similar passages.

        Returns:
            Translation per item id.

        Raises:
            InvalidOutputError: If the reply is truncated or malformed, or the request
                reaches the context window.
            ProviderError: If the endpoint fails.
        """
        user = self._prompt(items, context, references)
        try:
            result = self._provider.complete(self._system, user)
        except OutputTruncatedError as exc:
            raise InvalidOutputError(str(exc)) from exc
        finally:
            self.stats.requests += 1
        self.stats.tokens_in += result.tokens_in
        self.stats.tokens_out += result.tokens_out
        window = self._settings.provider.context_window
        if result.tokens_in + result.tokens_out >= window:
            raise InvalidOutputError(
                f"prompt and reply use {result.tokens_in + result.tokens_out} tokens, "
                f"reaching the context window of {window}"
            )
        return parse_reply(result.text, self._settings.item_marker, [item.id for item in items])

    def _translate(
        self, items: list[Item], context: list[str], references: list[MemoryReference]
    ) -> BatchOutcome:
        """Translate items, retrying the batch and then each failing item alone.

        Several items whose request may not fit the context window are split in two
        halves before anything is sent.

        Args:
            items: Items not found in the cache.
            context: Context texts.
            references: Approved translations of similar passages.

        A translation holding letters of a script it must not contain (see
        ``_script_errors``) is retried like an invalid one. A single item still
        invalid after every attempt is accepted with those letters when its placeholders
        were valid, or without the formatting tags it dropped when those
        dropped ``<mN>`` pairs were its only placeholder problem.

        Returns:
            Validated translations and final errors per item id.
        """
        outcome = BatchOutcome()
        if len(items) > 1 and self._over_budget(items, context, references):
            half = len(items) // 2
            _log.info("Splitting %d items before sending: prompt may exceed the window", len(items))
            for part in (items[:half], items[half:]):
                result = self._translate(part, context, references)
                outcome.texts.update(result.texts)
                outcome.errors.update(result.errors)
            return outcome
        remaining = list(items)
        last_errors: dict[str, str] = {}
        unformatted: dict[str, str] = {}
        foreign: dict[str, tuple[str, str]] = {}
        for _attempt in range(self._settings.max_attempts):
            try:
                reply = self._request(remaining, context, references)
            except InvalidOutputError as exc:
                last_errors = {item.id: str(exc) for item in remaining}
                _log.warning("Invalid reply for %d item(s): %s", len(remaining), exc)
                REPLIES.add(len(remaining), {"outcome": _INVALID})
                continue
            still: list[Item] = []
            for item in remaining:
                text = drop_extra_pairs(
                    item.text,
                    restore_pair_name(item.text, restore_tag_case(item.text, reply[item.id])),
                )
                error = placeholder_error(item.text, text)
                scripts = (
                    self._script_errors(plain_text(item.text), plain_text(text))
                    if error is None
                    else []
                )
                if error is None and not scripts:
                    outcome.texts[item.id] = text
                    self._cache.put(self._key(item, context), text)
                elif error is None:
                    last_errors[item.id] = "; ".join(scripts)
                    foreign[item.id] = (text, last_errors[item.id])
                    still.append(item)
                else:
                    last_errors[item.id] = error
                    if missing_pairs(item.text, text):
                        unformatted[item.id] = text
                    still.append(item)
            REPLIES.add(len(remaining) - len(still), {"outcome": _VALID})
            REPLIES.add(len(still), {"outcome": _INVALID})
            remaining = still
            if not remaining or len(items) > 1:
                break
        if remaining and len(items) > 1:
            for item in remaining:
                single = self._translate([item], context, references)
                outcome.texts.update(single.texts)
                outcome.errors.update(single.errors)
        elif remaining and remaining[0].id in foreign:
            item = remaining[0]
            text, reason = foreign[item.id]
            outcome.texts[item.id] = text
            self._cache.put(self._key(item, context), text)
            _log.warning("Accepting %s with %s", item.id, reason)
        elif remaining and remaining[0].id in unformatted:
            item = remaining[0]
            outcome.texts[item.id] = unformatted[item.id]
            self._cache.put(self._key(item, context), unformatted[item.id])
            _log.warning(
                "Accepting %s without formatting tags %s",
                item.id,
                missing_pairs(item.text, unformatted[item.id]),
            )
        elif remaining:
            item = remaining[0]
            outcome.errors[item.id] = last_errors[item.id]
            _log.error("Giving up on %s: %s", item.id, last_errors[item.id])
        return outcome

    def translate_batch(self, batch: Batch, use_cache: bool) -> BatchOutcome:
        """Translate a batch, using cached translations where available.

        Args:
            batch: Batch to translate.
            use_cache: Whether cached translations are reused; new translations are
                stored either way.

        Returns:
            Translations and final errors per item id.
        """
        outcome = BatchOutcome()
        pending: list[Item] = []
        for item in batch.items:
            cached = self._cache.get(self._key(item, batch.context)) if use_cache else None
            if cached is None:
                pending.append(item)
            else:
                outcome.texts[item.id] = cached
                self.stats.cached_items += 1
        if use_cache:
            CACHE_LOOKUPS.add(len(batch.items) - len(pending), {"result": _HIT})
            CACHE_LOOKUPS.add(len(pending), {"result": _MISS})
        if pending:
            references = (
                self._memory([plain_text(item.text) for item in pending])
                if self._memory is not None
                else []
            )
            MEMORY_REFERENCES.add(len(references))
            fresh = self._translate(pending, batch.context, references)
            outcome.texts.update(fresh.texts)
            outcome.errors.update(fresh.errors)
        return outcome

    def _script_errors(self, source: str, translation: str) -> list[str]:
        """Return the letters of a translation written in a script it must not contain.

        Args:
            source: Source text without tags.
            translation: Translated text without tags.

        Returns:
            A ``LEFTOVER_LETTERS`` reason when the translation keeps at least
            ``review.min_leftover_letters`` letters of the source script, and a
            ``STRAY_LETTERS`` reason when it holds as many ``review.stray_letters``
            letters absent from the source; empty otherwise.
        """
        minimum = self._settings.review.min_leftover_letters
        errors: list[str] = []
        letters = (
            self._leftover_letters.findall(translation)
            if self._leftover_letters is not None
            else []
        )
        if len(letters) >= minimum:
            errors.append(LEFTOVER_LETTERS + "".join(letters[:_MAX_LISTED]))
        stray = [
            letter for letter in self._stray_letters.findall(translation) if letter not in source
        ]
        if len(stray) >= minimum:
            errors.append(STRAY_LETTERS + "".join(stray[:_MAX_LISTED]))
        return errors

    def _review(self, source: str, translation: str) -> list[str]:
        """Return review reasons for a translated text.

        Args:
            source: Source text.
            translation: Translated text.

        Returns:
            Reasons; empty when no threshold is crossed. An unchanged translation is
            reported only when the source holds one of the source language's
            ``leftover_words``, or when the language has none.
        """
        thresholds = self._settings.review
        reasons: list[str] = []
        plain_source = _TAG.sub("", source).strip()
        plain_translation = _TAG.sub("", translation).strip()
        if missing_pairs(source, translation):
            reasons.append(LOST_FORMATTING)
        if (
            plain_source == plain_translation
            and _LETTER.search(plain_source)
            and (
                not self._leftover_words
                or any(word.lower() in self._leftover_words for word in _WORD.findall(plain_source))
            )
        ):
            reasons.append("unchanged")
        else:
            leftovers = [
                word
                for word in _WORD.findall(plain_translation)
                if word.lower() in self._leftover_words
            ]
            if len(leftovers) >= thresholds.min_leftover_words:
                reasons.append("leftover source words: " + ", ".join(leftovers[:_MAX_LISTED]))
            reasons.extend(self._script_errors(plain_source, plain_translation))
        missing = self._missing_numbers(plain_source, plain_translation)
        if missing:
            reasons.append("missing numbers: " + ", ".join(missing[:_MAX_LISTED]))
        if len(plain_source) >= self._min_chars_for_ratio:
            ratio = len(plain_translation) / len(plain_source)
            low, high = self._length_ratio
            if not low <= ratio <= high:
                reasons.append(f"length ratio {ratio:.2f}")
        return reasons

    def _missing_numbers(self, source: str, translation: str) -> list[str]:
        """Return the numbers of a source text missing from its translation.

        Numbers are compared without group and decimal separators; nothing is checked
        for genres outside ``review.number_genres``.
        """
        pattern = self._numbers
        if pattern is None:
            return []

        def numbers(text: str) -> Counter[str]:
            return Counter(
                self._number_separators.sub("", match) for match in pattern.findall(text)
            )

        return sorted((numbers(source) - numbers(translation)).keys())

    def _items(self, document: BookDocument) -> list[Item]:
        """Return the items of a book, leaving out sections kept in the source language."""
        kept = kept_blocks(document.blocks, self._kept_sections)
        return collect_items(
            [block for block in document.blocks if block.id not in kept],
            set(self._settings.translate_types),
            self._settings.batching.min_capital_words,
        )

    def _block_translation(
        self, block: Block, outcome: BatchOutcome, items: dict[str, Item]
    ) -> BlockTranslation:
        """Build the translation record of a block from item outcomes.

        Args:
            block: Source block.
            outcome: Translations and errors of all items.
            items: Items per item id, used to restore capitals and masked LaTeX.

        Returns:
            Translation of the block; ``skipped`` for blocks without items, such as
            blocks of sections kept in the source language.
        """
        translate_types = set(self._settings.translate_types)
        skipped = BlockTranslation(status=TranslationStatus.SKIPPED, text=None)
        if block.type not in translate_types:
            return skipped
        if block.type == BlockType.TABLE:
            prefix = f"{block.id}."
            if block.table is None or not any(item_id.startswith(prefix) for item_id in items):
                return skipped
            cells: list[list[str]] = []
            errors: list[str] = []
            for row_index, row in enumerate(block.table.rows):
                texts: list[str] = []
                for cell_index, cell in enumerate(row):
                    item_id = f"{block.id}.r{row_index}c{cell_index}"
                    if item_id in outcome.errors:
                        errors.append(f"{item_id}: {outcome.errors[item_id]}")
                    translated = outcome.texts.get(item_id)
                    texts.append(
                        cell.text if translated is None else items[item_id].restore(translated)
                    )
                cells.append(texts)
            if errors:
                return BlockTranslation(
                    status=TranslationStatus.FAILED, text=None, error="; ".join(errors)
                )
            return BlockTranslation(status=TranslationStatus.TRANSLATED, text=None, cells=cells)
        if not block.text.strip() or block.id not in items:
            return skipped
        if block.id in outcome.errors:
            return BlockTranslation(
                status=TranslationStatus.FAILED, text=None, error=outcome.errors[block.id]
            )
        text = items[block.id].restore(outcome.texts[block.id])
        return BlockTranslation(
            status=TranslationStatus.TRANSLATED, text=text, review=self._review(block.text, text)
        )

    def plan(self, document: BookDocument, block_ids: list[str] | None) -> list[Batch]:
        """Group the items of a book, or of selected blocks, into batches.

        The result depends only on the document, the block selection and the batching
        settings, so every process computes the same batches.

        Args:
            document: Source book document.
            block_ids: Ids of the selected blocks, or ``None`` for every block.

        Returns:
            Batches in reading order.
        """
        items = self._items(document)
        if block_ids is None:
            return make_batches(items, self._settings.batching)
        return _selected_batches(items, set(block_ids), self._settings.batching)

    def cached_outcome(self, batch: Batch) -> BatchOutcome:
        """Return the cached translations of a batch without calling the model.

        Args:
            batch: Batch to look up.

        Returns:
            Cached translations; items without a cache entry are absent.
        """
        outcome = BatchOutcome()
        for item in batch.items:
            cached = self._cache.get(self._key(item, batch.context))
            if cached is not None:
                outcome.texts[item.id] = cached
        return outcome

    def render_document(self, document: BookDocument, outcome: BatchOutcome) -> RenderDocument:
        """Build the render IR of a book from item outcomes.

        Args:
            document: Source book document.
            outcome: Translations and errors of all items.

        Returns:
            Render document with one translation record per block.
        """
        items = self._items(document)
        by_id = {item.id: item for item in items}
        blocks = [
            RenderBlock(
                **block.model_dump(), translation=self._block_translation(block, outcome, by_id)
            )
            for block in document.blocks
        ]
        info = TranslationInfo(
            source_lang=self._settings.source_lang,
            target_lang=self._settings.target_lang,
            target_lang_code=self._settings.target_lang_code,
            genre=self._genre,
            model=self._settings.provider.model,
            prompt_version=self._settings.prompt_version,
        )
        return RenderDocument(
            schema_version=RENDER_SCHEMA_VERSION,
            source_schema_version=document.schema_version,
            source=document.source,
            page_count=document.page_count,
            extractor=document.extractor,
            translation=info,
            blocks=blocks,
        )

    def block_translations(
        self, document: BookDocument, block_ids: list[str], outcome: BatchOutcome
    ) -> dict[str, BlockTranslation]:
        """Build the translation records of selected blocks from item outcomes.

        Args:
            document: Source book document.
            block_ids: Ids of the selected blocks.
            outcome: Translations and errors of the selected blocks' items.

        Returns:
            Translation per selected block id.
        """
        wanted = set(block_ids)
        items = self._items(document)
        by_id = {item.id: item for item in items}
        return {
            block.id: self._block_translation(block, outcome, by_id)
            for block in document.blocks
            if block.id in wanted
        }

    def translate(
        self,
        document: BookDocument,
        progress: ProgressCallback | None = None,
        should_stop: StopCheck | None = None,
    ) -> RenderDocument:
        """Translate every translatable block of a book.

        Args:
            document: Source book document.
            progress: Called after each batch with the numbers of finished and total
                items.
            should_stop: Checked before each batch; returning ``True`` stops the run.

        Returns:
            Render document with one translation record per block.

        Raises:
            ProviderError: If the model endpoint fails.
            TranslationStopped: If ``should_stop`` returned ``True``.
        """
        batches = self.plan(document, None)
        total = sum(len(batch.items) for batch in batches)
        _log.info("%d items in %d batches", total, len(batches))
        outcome = BatchOutcome()
        started = time.monotonic()
        done = 0
        if progress is not None:
            progress(done, total)
        for index, batch in enumerate(batches, start=1):
            if should_stop is not None and should_stop():
                raise TranslationStopped(f"Stopped after {index - 1} of {len(batches)} batches")
            result = self.translate_batch(batch, use_cache=True)
            outcome.texts.update(result.texts)
            outcome.errors.update(result.errors)
            done += len(batch.items)
            if progress is not None:
                progress(done, total)
            _log.info(
                "batch %d/%d: %d item(s), %d failed so far, %.0fs elapsed, %d tokens out",
                index,
                len(batches),
                len(batch.items),
                len(outcome.errors),
                time.monotonic() - started,
                self.stats.tokens_out,
            )
        return self.render_document(document, outcome)

    def translate_blocks(
        self,
        document: BookDocument,
        block_ids: list[str],
        use_cache: bool,
        progress: ProgressCallback | None = None,
        should_stop: StopCheck | None = None,
    ) -> dict[str, BlockTranslation]:
        """Translate selected blocks of a book again.

        Each batch holds consecutive selected items and carries the source text of the
        items preceding its first item in the whole book as context.

        Args:
            document: Source book document.
            block_ids: Ids of the blocks to translate.
            use_cache: Whether cached translations are reused.
            progress: Called after each batch with the numbers of finished and total
                items.
            should_stop: Checked before each batch; returning ``True`` stops the run.

        Returns:
            Translation per selected block id.

        Raises:
            ProviderError: If the model endpoint fails.
            TranslationStopped: If ``should_stop`` returned ``True``.
        """
        batches = self.plan(document, block_ids)
        total = sum(len(batch.items) for batch in batches)
        outcome = BatchOutcome()
        done = 0
        if progress is not None:
            progress(done, total)
        for index, batch in enumerate(batches, start=1):
            if should_stop is not None and should_stop():
                raise TranslationStopped(f"Stopped after {index - 1} of {len(batches)} batches")
            result = self.translate_batch(batch, use_cache=use_cache)
            outcome.texts.update(result.texts)
            outcome.errors.update(result.errors)
            done += len(batch.items)
            if progress is not None:
                progress(done, total)
        return self.block_translations(document, block_ids, outcome)
