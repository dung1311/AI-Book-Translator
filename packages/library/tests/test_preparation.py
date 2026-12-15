"""Glossary preparation helpers: ordering, ISBN, abbreviations and reply parsing."""

from abt_library.services.preparation import (
    _valid_isbn,
    book_isbn,
    defined_abbreviations,
    parse_brief,
    parse_terms,
    parse_translations,
    related_order,
)
from tests.builders import make_block, make_document

_SKIP = frozenset({"of", "and", "the", "for", "to", "in", "on", "a", "an", "with", "by"})


def test_related_terms_are_adjacent() -> None:
    sources = ["leader", "consumer", "leader-based replication", "consumer groups", "lag"]
    ordered = [sources[index] for index in related_order(sources, "(?:s|es)")]
    assert ordered == ["leader", "leader-based replication", "consumer", "consumer groups", "lag"]


def test_isbn_check_digits() -> None:
    assert _valid_isbn("9781484200773")
    assert not _valid_isbn("9781484200774")
    assert _valid_isbn("0306406152")
    assert _valid_isbn("080442957X")
    assert not _valid_isbn("1234567890123")


def test_book_isbn_prefers_isbn13_on_the_first_pages() -> None:
    document = make_document(
        [
            make_block(1, "ISBN 0-306-40615-2 (paperback)", page=2),
            make_block(2, "ISBN-13: 978-1-4842-0077-3", page=3),
            make_block(3, "Body text ISBN 978-0-00-000000-2", page=40),
            make_block(4, "End", page=80),
        ]
    )
    assert book_isbn(document, 8) == "9781484200773"
    assert book_isbn(make_document([make_block(1, "No identifier")]), 8) == ""


def test_defined_abbreviations_need_matching_initials() -> None:
    document = make_document(
        [
            make_block(
                1,
                "Use multi-version concurrency control (MVCC) with a write-ahead log (WAL). "
                "See (Figure 3) and the Domain Name System (DNS).",
            )
        ]
    )
    assert defined_abbreviations(document, set(), _SKIP) == [
        "multi-version concurrency control",
        "MVCC",
        "write-ahead log",
        "WAL",
        "Domain Name System",
        "DNS",
    ]


def test_reply_parsers() -> None:
    assert parse_terms("term | leader\nplace | London\nbogus line\nverb | run") == [
        ("leader", "term"),
        ("London", "place"),
    ]
    assert parse_translations("leader => leader\nfollower => follower\nno arrow") == {
        "leader": "leader",
        "follower": "follower",
    }
    summary, characters = parse_brief(
        "SUMMARY: Một câu chuyện.\nCHARACTER: Utterson | male | luật sư | adult\n"
        "CHARACTER: Hyde | unknown | kẻ bí ẩn",
        100,
    )
    assert summary == "Một câu chuyện."
    assert [(c.name, c.gender, c.age) for c in characters] == [
        ("Utterson", "male", "adult"),
        ("Hyde", "unknown", "unknown"),
    ]
