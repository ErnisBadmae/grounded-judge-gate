"""Deterministic normalization of short numeric answers into comparable Fractions."""

from __future__ import annotations

import re
from fractions import Fraction

_WHITESPACE_RE = re.compile(r"\s+")


def normalize(raw: str | None) -> Fraction | None:
    """Normalize a short answer into a Fraction, or None if it carries no parseable numeric value.

    Handles: leading/trailing whitespace, internal whitespace around fraction slashes,
    decimal comma as a decimal separator, and trailing percent sign.
    Anything not reducible to a plain fraction/decimal literal (words, hedges, prose) returns None.
    """
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    text = text.replace(",", ".")
    text = _WHITESPACE_RE.sub("", text)

    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1]
        if not text:
            return None

    try:
        value = Fraction(text)
    except (ValueError, ZeroDivisionError):
        return None

    if is_percent:
        value = value / 100

    return value


def values_match(a: Fraction, b: Fraction, tolerance: float = 0.0) -> bool:
    """Compare two normalized values. tolerance == 0.0 means exact Fraction equality."""
    if tolerance <= 0.0:
        return a == b
    return abs(float(a) - float(b)) <= tolerance
