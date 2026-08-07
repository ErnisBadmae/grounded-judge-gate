"""Aggregate contract over a whole run: conservation of inputs, floors on branches,
ceilings on failures.

Per-case checks cannot express "the branch was actually exercised", and neither
per-case checks nor branch floors can express "nothing vanished on the way in". A
run in which a component was never reachable degrades into a set of individually
valid rows; a run in which inputs disappeared before classification degrades into a
*shorter* set of individually valid rows. Both look like a clean pass from the
inside, and the second is worse: you cannot assess what you never saw.

Hence three separate questions, in order of how quietly they fail:

1. **Conservation** - did every input produce an outcome, or did some evaporate?
2. **Floors** - was a branch exercised at all, or is "zero" being read as success?
3. **Ceilings** - did a branch run and fail on everything, leaving legal rows behind?

This module is deliberately domain-free. It knows nothing about judges, answers, or
canonical values: it counts ``(route, reason)`` observations against a declared
vocabulary. :mod:`judge_gate.runner` is one caller; anything that routes work into
named branches and records named failure reasons is another.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Optional, Sequence


class TotalsContractError(Exception):
    """The contract or the run disagrees with its own declared vocabulary.

    Raised rather than reported as a violation, because this is a defect in the
    caller, not an outcome of the work: a typo in a floor produces a constraint that
    can never fire, and an observation outside the vocabulary means a whole branch is
    going uncounted. Both are the silent-pass defect this module exists to prevent,
    so both must be impossible to ignore.
    """


Observation = tuple[str, Optional[str]]


@dataclass(frozen=True)
class TotalsContract:
    """Declared vocabulary plus the conservation, floors and ceilings to enforce.

    ``infrastructure_reasons`` are failures of the mechanism itself rather than
    outcomes of the work: they carry an implicit ceiling of zero that a caller must
    raise EXPLICITLY to opt out of. This defaulting lives here, in the contract
    object, so that every way of building a contract behaves identically - applying
    it only on one construction path (e.g. only when parsing YAML) means the
    protection depends on which door you came through, which is the same defect one
    storey up.

    ``exclusion_reasons`` name the ways an input may legitimately produce no
    observation at all. They are the only sanctioned hole in conservation, and they
    have to be declared and counted, never assumed.
    """

    routes: Sequence[str]
    reasons: Sequence[str] = ()
    infrastructure_reasons: Sequence[str] = ()
    exclusion_reasons: Sequence[str] = ()
    route_min: Mapping[str, int] = field(default_factory=dict)
    reason_max: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.routes:
            raise TotalsContractError("contract must declare at least one route")

        missing = set(self.infrastructure_reasons) - set(self.reasons)
        if missing:
            object.__setattr__(
                self, "reasons", tuple(self.reasons) + tuple(sorted(missing))
            )

        _validate_bounds("route_min", self.route_min, set(self.routes))
        _validate_bounds("reason_max", self.reason_max, set(self.reasons))

        # Implicit zero-ceilings first, explicit declarations second: an explicit
        # value is an intentional opt-out and must win - but it must also be
        # written down, which is what makes the opt-out visible in review.
        effective = {reason: 0 for reason in self.infrastructure_reasons}
        effective.update(self.reason_max)
        object.__setattr__(self, "reason_max", effective)

    def opted_out_of(self) -> dict[str, int]:
        """Infrastructure ceilings the caller raised above zero, for reporting.

        An opt-out is legitimate but must never be invisible: a run that tolerates
        broken infrastructure should say so out loud.
        """
        return {
            reason: self.reason_max[reason]
            for reason in self.infrastructure_reasons
            if self.reason_max.get(reason, 0) > 0
        }


def _validate_bounds(block: str, values: Mapping[str, int], known: set[str]) -> None:
    for name, count in values.items():
        if name not in known:
            raise TotalsContractError(
                f"unknown name '{name}' in {block} (known: {sorted(known)})"
            )
        if not isinstance(count, int) or isinstance(count, bool):
            raise TotalsContractError(f"{block}.{name} must be an integer, got {count!r}")
        if count < 0:
            raise TotalsContractError(f"{block}.{name} must not be negative")


def check_run(
    observations: Iterable[Observation],
    contract: TotalsContract,
    *,
    expected_count: Optional[int] = None,
    exclusions: Optional[Mapping[str, int]] = None,
) -> list[str]:
    """Return aggregate violations; an empty list means the run is well-covered.

    Each observation is ``(route, reason)``, with ``reason`` ``None`` when the case
    carried no failure code.

    When ``expected_count`` is given, conservation is enforced::

        expected_count == len(observations) + sum(exclusions.values())

    Anything unaccounted for is reported as inputs that vanished before
    classification. Passing ``expected_count=None`` skips that check entirely and is
    only appropriate when the caller genuinely has no notion of an input count.
    """
    exclusions = dict(exclusions or {})
    _validate_bounds("exclusions", exclusions, set(contract.exclusion_reasons))

    route_counts: dict[str, int] = {}
    reason_counts: dict[str, int] = {}
    known_routes = set(contract.routes)
    known_reasons = set(contract.reasons)
    observed = 0

    for route, reason in observations:
        observed += 1
        if route not in known_routes:
            raise TotalsContractError(
                f"observed route '{route}' is outside the declared vocabulary "
                f"(known: {sorted(known_routes)})"
            )
        route_counts[route] = route_counts.get(route, 0) + 1
        if reason is not None:
            if reason not in known_reasons:
                raise TotalsContractError(
                    f"observed reason '{reason}' is outside the declared vocabulary "
                    f"(known: {sorted(known_reasons)})"
                )
            reason_counts[reason] = reason_counts.get(reason, 0) + 1

    violations = []

    if expected_count is not None:
        accounted = observed + sum(exclusions.values())
        if accounted != expected_count:
            missing = expected_count - accounted
            if missing > 0:
                violations.append(
                    f"{missing} of {expected_count} input(s) produced no outcome at all: "
                    f"they vanished before classification and cannot be assessed"
                )
            else:
                violations.append(
                    f"run accounted for {accounted} outcome(s) from {expected_count} "
                    f"input(s): more outcomes than inputs"
                )

    for route, minimum in sorted(contract.route_min.items()):
        actual = route_counts.get(route, 0)
        if actual < minimum:
            violations.append(
                f"route '{route}' taken by {actual} case(s), contract requires at least "
                f"{minimum}: that branch was not exercised"
            )

    for reason, maximum in sorted(contract.reason_max.items()):
        actual = reason_counts.get(reason, 0)
        if actual > maximum:
            violations.append(
                f"reason '{reason}' on {actual} case(s), contract allows at most {maximum}"
            )

    return violations
