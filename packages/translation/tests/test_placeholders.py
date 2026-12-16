"""Tests of placeholder repair before validation."""

from abt_translation.validation.placeholders import drop_extra_pairs, placeholder_error


def test_invented_pair_is_removed_and_text_kept() -> None:
    source = "Mr Dursley sat frozen in his armchair."
    fixed = drop_extra_pairs(source, "Ông <m1>Dursley</m1> ngồi bất động.")
    assert fixed == "Ông Dursley ngồi bất động."
    assert placeholder_error(source, fixed) is None


def test_source_pairs_are_kept() -> None:
    source = "See <m1>this</m1> now."
    fixed = drop_extra_pairs(source, "Xem <m1>cái <m2>này</m2></m1> ngay.")
    assert fixed == "Xem <m1>cái này</m1> ngay."


def test_unbalanced_extra_tag_is_left_for_validation() -> None:
    source = "See <m1>this</m1> now."
    reply = "Xem <m2>cái này ngay."
    assert drop_extra_pairs(source, reply) == reply
    assert placeholder_error(source, reply) is not None
