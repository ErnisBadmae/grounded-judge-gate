from fractions import Fraction

from judge_gate.normalize import normalize


def test_normalizes_fraction():
    assert normalize("3/4") == Fraction(3, 4)


def test_normalizes_decimal_point():
    assert normalize("0.75") == Fraction(3, 4)


def test_normalizes_decimal_comma():
    assert normalize("0,75") == Fraction(3, 4)


def test_normalizes_percent():
    assert normalize("75%") == Fraction(3, 4)


def test_normalizes_spaced_fraction():
    assert normalize("3 / 4") == Fraction(3, 4)


def test_reduces_equivalent_fraction():
    assert normalize("6/8") == Fraction(3, 4)


def test_unparseable_returns_none():
    assert normalize("три четверти") is None
    assert normalize("не знаю") is None
    assert normalize("") is None
    assert normalize(None) is None
