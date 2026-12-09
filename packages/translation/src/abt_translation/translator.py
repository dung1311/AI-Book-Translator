"""Translation of a source IR into a render IR."""

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import regex

from abt_contracts.ir.book import Block, BlockType, BookDocument
from abt_contracts.ir.translation import (
    RENDER_SCHEMA_VERSION,
    BlockTranslation,
    Genre,
    RenderBlock,
    RenderDocument,
    TranslationInfo,
    TranslationSettings,
    TranslationStatus,
)
from abt_translation.batching import Batch, Item, collect_items, make_batches
from abt_translation.cache import TranslationCache, cache_key
from abt_translation.errors import InvalidOutputError, OutputTruncatedError, SourceIrError
from abt_translation.prompts import system_prompt, user_prompt
from abt_translation.providers.openai_compatible import OpenAICompatibleProvider
from abt_translation.validation.placeholders import placeholder_error, restore_tag_case
from abt_translation.validation.reply import parse_reply

SUPPORTED_SOURCE_MAJOR = "1"
CACHE_FILE_NAME = "translation-cache.jsonl"

_TAG = regex.compile(r"</?[A-Za-z][A-Za-z0-9_]*/?>")
_LETTER = regex.compile(r"\p{L}")

_log = logging.getLogger(__name__)


@dataclass
class _Outcome:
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


class Translator:
    """Translate the blocks of a book with validation, retries and a resumable cache."""

    def __init__(
        self,
        settings: TranslationSettings,
        genre: Genre,
        provider: OpenAICompatibleProvider,
        cache: TranslationCache,
    ) -> None:
        """Create a translator.

        Args:
            settings: Translation settings.
            genre: Book genre.
            provider: Model provider.
            cache: Translation cache.
        """
        self._settings = settings
        self._genre = genre
        self._provider = provider
        self._cache = cache
        self._system = system_prompt(settings, genre)
        self.stats = RunStats()

    def _key(self, item: Item, context: list[str]) -> str:
        """Return the cache key of an item in its batch context."""
        return cache_key(
            item.text,
            self._system,
            self._settings.user_prompt,
            self._settings.provider.model,
            context,
        )

    def _request(self, items: list[Item], context: list[str]) -> dict[str, str]:
        """Send one request for items and parse the reply.

        Args:
            items: Items to translate.
            context: Context texts.

        Returns:
            Translation per item id.

        Raises:
            InvalidOutputError: If the reply is truncated or malformed, or the request
                reaches the context window.
            ProviderError: If the endpoint fails.
        """
        user = user_prompt(self._settings, items, context)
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

    def _translate(self, items: list[Item], context: list[str]) -> _Outcome:
        """Translate items, retrying the batch and then each failing item alone.

        Args:
            items: Items not found in the cache.
            context: Context texts.

        Returns:
            Validated translations and final errors per item id.
        """
        outcome = _Outcome()
        remaining = list(items)
        last_errors: dict[str, str] = {}
        for _attempt in range(self._settings.max_attempts):
            try:
                reply = self._request(remaining, context)
            except InvalidOutputError as exc:
                last_errors = {item.id: str(exc) for item in remaining}
                _log.warning("Invalid reply for %d item(s): %s", len(remaining), exc)
                continue
            still: list[Item] = []
            for item in remaining:
                text = restore_tag_case(item.text, reply[item.id])
                error = placeholder_error(item.text, text)
                if error is None:
                    outcome.texts[item.id] = text
                    self._cache.put(self._key(item, context), text)
                else:
                    last_errors[item.id] = error
                    still.append(item)
            remaining = still
            if not remaining or len(items) > 1:
                break
        if remaining and len(items) > 1:
            for item in remaining:
                single = self._translate([item], context)
                outcome.texts.update(single.texts)
                outcome.errors.update(single.errors)
        elif remaining:
            item = remaining[0]
            outcome.errors[item.id] = last_errors[item.id]
            _log.error("Giving up on %s: %s", item.id, last_errors[item.id])
        return outcome

    def translate_batch(self, batch: Batch) -> _Outcome:
        """Translate a batch, using cached translations where available.

        Args:
            batch: Batch to translate.

        Returns:
            Translations and final errors per item id.
        """
        outcome = _Outcome()
        pending: list[Item] = []
        for item in batch.items:
            cached = self._cache.get(self._key(item, batch.context))
            if cached is None:
                pending.append(item)
            else:
                outcome.texts[item.id] = cached
                self.stats.cached_items += 1
        if pending:
            fresh = self._translate(pending, batch.context)
            outcome.texts.update(fresh.texts)
            outcome.errors.update(fresh.errors)
        return outcome

    def _review(self, source: str, translation: str) -> list[str]:
        """Return review reasons for a translated text.

        Args:
            source: Source text.
            translation: Translated text.

        Returns:
            Reasons; empty when no threshold is crossed.
        """
        thresholds = self._settings.review
        reasons: list[str] = []
        plain_source = _TAG.sub("", source).strip()
        plain_translation = _TAG.sub("", translation).strip()
        if plain_source == plain_translation and _LETTER.search(plain_source):
            reasons.append("unchanged")
        if len(plain_source) >= thresholds.min_chars_for_ratio:
            ratio = len(plain_translation) / len(plain_source)
            if not thresholds.min_length_ratio <= ratio <= thresholds.max_length_ratio:
                reasons.append(f"length ratio {ratio:.2f}")
        return reasons

    def _block_translation(
        self, block: Block, outcome: _Outcome, items: dict[str, Item]
    ) -> BlockTranslation:
        """Build the translation record of a block from item outcomes.

        Args:
            block: Source block.
            outcome: Translations and errors of all items.
            items: Items per item id, used to restore masked table cell LaTeX.

        Returns:
            Translation of the block.
        """
        translate_types = set(self._settings.translate_types)
        skipped = BlockTranslation(status=TranslationStatus.SKIPPED, text=None)
        if block.type not in translate_types:
            return skipped
        if block.type == BlockType.TABLE:
            if block.table is None:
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
                        cell.text if translated is None else items[item_id].unmask(translated)
                    )
                cells.append(texts)
            if errors:
                return BlockTranslation(
                    status=TranslationStatus.FAILED, text=None, error="; ".join(errors)
                )
            return BlockTranslation(status=TranslationStatus.TRANSLATED, text=None, cells=cells)
        if not block.text.strip():
            return skipped
        if block.id in outcome.errors:
            return BlockTranslation(
                status=TranslationStatus.FAILED, text=None, error=outcome.errors[block.id]
            )
        text = outcome.texts[block.id]
        return BlockTranslation(
            status=TranslationStatus.TRANSLATED, text=text, review=self._review(block.text, text)
        )

    def translate(self, document: BookDocument) -> RenderDocument:
        """Translate every translatable block of a book.

        Args:
            document: Source book document.

        Returns:
            Render document with one translation record per block.

        Raises:
            ProviderError: If the model endpoint fails.
        """
        items = collect_items(document.blocks, set(self._settings.translate_types))
        by_id = {item.id: item for item in items}
        batches = make_batches(items, self._settings.batching)
        _log.info("%d items in %d batches", len(items), len(batches))
        outcome = _Outcome()
        started = time.monotonic()
        for index, batch in enumerate(batches, start=1):
            result = self.translate_batch(batch)
            outcome.texts.update(result.texts)
            outcome.errors.update(result.errors)
            _log.info(
                "batch %d/%d: %d item(s), %d failed so far, %.0fs elapsed, %d tokens out",
                index,
                len(batches),
                len(batch.items),
                len(outcome.errors),
                time.monotonic() - started,
                self.stats.tokens_out,
            )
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
