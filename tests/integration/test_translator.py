"""Translation of a small book through the fake provider."""

from typing import Any, cast

from abt_contracts.ir.book import BlockType, FootnoteRefMark, StyleMark
from abt_contracts.ir.translation import Genre, TranslationStatus
from abt_translation.settings import load_translation_settings
from abt_translation.translator import Translator
from tests.builders import make_block, make_document
from tests.fakes import FakeProvider, MemoryCache


def _translator(provider: FakeProvider, cache: MemoryCache, genre: Genre) -> Translator:
    return Translator(
        load_translation_settings(None), genre, cast(Any, provider), cache, glossary=[]
    )


def _book():
    return make_document(
        [
            make_block(1, "Getting Started", BlockType.CHAPTER),
            make_block(
                2, "Run <m1>git commit</m1> to save 3 files.", marks={"m1": StyleMark(kind="code")}
            ),
            make_block(3, "<m1>$ git status</m1>", marks={"m1": StyleMark(kind="code")}),
            make_block(
                4,
                "A note<fn1/> here.",
                marks={"fn1": FootnoteRefMark(kind="footnote_ref", label="1")},
            ),
        ]
    )


def _statuses(document) -> dict[str, TranslationStatus]:
    return {block.id: block.translation.status for block in document.blocks}


def test_translates_restores_code_and_skips_code_only_blocks() -> None:
    def rewrite(item_id: str, text: str) -> str:
        return "VI: " + text.replace("git commit", "git cam kết")

    provider = FakeProvider(rewrite)
    result = _translator(provider, MemoryCache(), Genre.TECHNICAL).translate(_book())
    texts = {block.id: block.translation.text for block in result.blocks}
    assert texts["b_000002"] == "VI: Run <m1>git commit</m1> to save 3 files."
    assert _statuses(result)["b_000003"] == TranslationStatus.SKIPPED
    assert all(status != TranslationStatus.FAILED for status in _statuses(result).values())


def test_malformed_reply_is_retried() -> None:
    provider = FakeProvider(failures=["not the expected format"])
    translator = _translator(provider, MemoryCache(), Genre.TECHNICAL)
    result = translator.translate(_book())
    assert _statuses(result)["b_000004"] == TranslationStatus.TRANSLATED
    assert len(provider.requests) == 2


def test_dropped_footnote_marker_fails_the_item() -> None:
    def rewrite(item_id: str, text: str) -> str:
        return "VI: " + text.replace("<fn1/>", "")

    result = _translator(FakeProvider(rewrite), MemoryCache(), Genre.TECHNICAL).translate(_book())
    failed = [
        block for block in result.blocks if block.translation.status == TranslationStatus.FAILED
    ]
    assert [block.id for block in failed] == ["b_000004"]
    assert failed[0].translation.error


def test_missing_numbers_are_flagged_only_for_technical_books() -> None:
    def rewrite(item_id: str, text: str) -> str:
        return "VI: " + text.replace(" 3 ", " ba ")

    for genre, expected in ((Genre.TECHNICAL, True), (Genre.LITERARY, False)):
        result = _translator(FakeProvider(rewrite), MemoryCache(), genre).translate(_book())
        review = next(b for b in result.blocks if b.id == "b_000002").translation.review
        assert any(reason.startswith("missing numbers: 3") for reason in review) is expected


def test_second_run_is_served_from_the_cache() -> None:
    cache = MemoryCache()
    _translator(FakeProvider(), cache, Genre.TECHNICAL).translate(_book())
    provider = FakeProvider()
    result = _translator(provider, cache, Genre.TECHNICAL).translate(_book())
    assert provider.requests == []
    assert _statuses(result)["b_000002"] == TranslationStatus.TRANSLATED
