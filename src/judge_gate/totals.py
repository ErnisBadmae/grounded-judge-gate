"""Aggregate contract over a whole run: floors on branches, ceilings on failures.

Per-case checks cannot express "the branch was actually exercised". A run in which
a component was never reachable degrades into a set of individually valid rows -
every case legal, the whole run meaningless. Floors and ceilings are the only place
that shows up.

This module is deliberately domain-free. It knows nothing about judges, answers, or
canonical values: it counts ``(route, reason)`` observations and compares them
against a declared contract. :mod:`judge_gate.runner` is one caller; anything that
routes work into named branches and records named failure reasons is another.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Optional, Sequence


class TotalsContractError(Exception):
    """The contract itself is malformed - raised at construction, never at check time.

    A typo in a floor produces a constraint that can never fire, which is the exact
    silent-pass defect this module exists to prevent. So an unknown name is a hard
    error rather than a warning.
    """


Observation = tuple[str, Optional[str]]


@dataclass(frozen=True)
class TotalsContract:
    """Declared vocabulary plus the floors and ceilings to enforce over a run.

    ``infrastructure_reasons`` are failures of the mechanism itself rather than
    outcomes of the work: they carry an implicit ceiling of zero that a caller must
    raise EXPLICITLY to opt out of. Making that opt-in was a bug - a run that simply
    forgot to declare anything could then execute with a completely broken component
    and report green, reintroducing the very failure this module catches.
    """

    routes: Sequence[str]
    reasons: Sequence[str] = ()
    infrastructure_reasons: Sequence[str] = ()
    route_min: Mapping[str, int] = field(default_factory=dict)
    reason_max: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.routes:
            raise TotalsContractError("contract must declare at least one route")

        known_reasons = set(self.reasons) | set(self.infrastructure_reasons)
        unknown_infra = set(self.infrastructure_reasons) - set(self.reasons)
        if unknown_infra:
            # Keeping the vocabularies consistent is what makes the typo check
            # meaningful; silently widening it here would defeat the point.
            object.__setattr__(
                self, "reasons", tuple(self.reasons) + tuple(sorted(unknown_infra))
            )

        _validate_names("route_min", self.route_min, set(self.routes))
        _validate_names("reason_max", self.reason_max, known_reasons)

        # Implicit zero-ceilings first, explicit declarations second: an explicit
        # value is an intentional opt-out and must win.
        effective = {reason: 0 for reason in self.infrastructure_reasons}
        effective.update(self.reason_max)
        object.__setattr__(self, "reason_max", effective)


def _validate_names(block: str, values: Mapping[str, int], known: set[str]) -> None:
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
    observations: Iterable[Observation], contract: TotalsContract
) -> list[str]:
    """Return aggregate violations; an empty list means the run is well-covered.

    Each observation is ``(route, reason)`` where ``reason`` is ``None`` when the
    case carried no failure code. Routes outside the declared vocabulary are a
    violation rather than a silent skip - an unrecognised branch is exactly the
    kind of thing a coverage check must not shrug off.
    """
    route_counts: dict[str, int] = {}
    reason_counts: dict[str, int] = {}
    unknown_routes: set[str] = set()
    unknown_reasons: set[str] = set()
    known_routes = set(contract.routes)
    known_reasons = set(contract.reasons)

    for route, reason in observations:
        route_counts[route] = route_counts.get(route, 0) + 1
        if route not in known_routes:
            unknown_routes.add(route)
        if reason is not None:
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
            if reason not in known_reasons:
                unknown_reasons.add(reason)

    violations = []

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

    for route in sorted(unknown_routes):
        violations.append(f"route '{route}' is outside the declared vocabulary")
    for reason in sorted(unknown_reasons):
        violations.append(f"reason '{reason}' is outside the declared vocabulary")

    return violations
