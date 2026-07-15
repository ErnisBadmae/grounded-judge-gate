"""Deterministic authority: the only component allowed to decide accept/reject on its own."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from judge_gate.normalize import normalize, values_match

AUTHORITY_ACCEPT = "accept"
AUTHORITY_REJECT = "reject"
AUTHORITY_UNPARSEABLE = "unparseable"


@dataclass(frozen=True)
class AuthorityResult:
    status: str  # accept | reject | unparseable
    value: Fraction | None


def check_authority(raw_answer: str, canonical: str, numeric_tolerance: float = 0.0) -> AuthorityResult:
    """Normalize `raw_answer` and compare it against `canonical`.

    This function never consults a judge. Its verdict is final in both directions:
    a match is accept, a parsed-but-different number is reject, and only text that
    fails to normalize at all is left open (status=unparseable) for the judge rescue path.
    """
    canon_value = normalize(canonical)
    if canon_value is None:
        raise ValueError(f"canonical answer {canonical!r} must itself be a parseable numeric value")

    value = normalize(raw_answer)
    if value is None:
        return AuthorityResult(status=AUTHORITY_UNPARSEABLE, value=None)

    if values_match(value, canon_value, numeric_tolerance):
        return AuthorityResult(status=AUTHORITY_ACCEPT, value=value)
    return AuthorityResult(status=AUTHORITY_REJECT, value=value)
