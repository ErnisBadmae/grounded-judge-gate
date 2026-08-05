"""Scenario contract: parses a declarative YAML file into runner-ready dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

SUPPORTED_VERSION = 1
SUPPORTED_ADAPTERS = {"recorded"}


class ContractError(Exception):
    pass


@dataclass(frozen=True)
class AuthorityConfig:
    canonical: str
    numeric_tolerance: float = 0.0


@dataclass(frozen=True)
class JudgeConfig:
    enabled: bool
    adapter: str = "recorded"
    fixture_path: Path | None = None


# Infrastructure failures of the judge are never an expected outcome, so they are forbidden
# unless a scenario explicitly raises the ceiling. Making this opt-in was a bug: a scenario
# that simply omitted expect_totals could run with a completely unreachable judge and report
# green — the very failure this module exists to catch, reintroduced as a default.
DEFAULT_REASON_MAX = {"judge_error": 0, "timeout": 0}


@dataclass(frozen=True)
class TotalsExpectation:
    """Aggregate expectations over the whole run, as opposed to per-case outcomes.

    Per-case contracts cannot express "the judge branch was actually exercised". A run in
    which the judge was never reachable degrades into a set of individually valid
    `needs_manual_review` rows — every case legal, the whole run meaningless. Floors on
    routes and ceilings on failure reasons are the only place that shows up.

    route_min:  route name -> minimum number of cases that must have taken it.
    reason_max: reason code -> maximum number of cases allowed to carry it.
    """

    route_min: dict[str, int] = field(default_factory=dict)
    reason_max: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_REASON_MAX))


@dataclass(frozen=True)
class ExpectedOutcome:
    verdict: str
    route: str
    grounded: str | None = None


@dataclass(frozen=True)
class Case:
    id: str
    answer: str
    expect: ExpectedOutcome


@dataclass(frozen=True)
class Scenario:
    scenario: str
    authority: AuthorityConfig
    judge: JudgeConfig
    cases: tuple[Case, ...]
    source_path: Path
    expect_totals: TotalsExpectation = field(default_factory=TotalsExpectation)


def _parse_totals(raw: object, valid_routes: set[str], valid_reasons: set[str]) -> TotalsExpectation:
    """Parse and validate the expect_totals block.

    Unknown route or reason names are a hard ContractError, not a warning. A typo in a
    coverage floor produces a constraint that can never fire — the exact silent-pass bug
    this block exists to prevent.
    """
    if raw is None:
        return TotalsExpectation()
    if not isinstance(raw, dict):
        raise ContractError("expect_totals must be a mapping")

    unknown_blocks = set(raw) - {"route_min", "reason_max"}
    if unknown_blocks:
        raise ContractError(f"unknown expect_totals keys: {sorted(unknown_blocks)}")

    def _counts(block_name: str, valid_names: set[str]) -> dict[str, int]:
        block = raw.get(block_name) or {}
        if not isinstance(block, dict):
            raise ContractError(f"expect_totals.{block_name} must be a mapping")
        parsed = {}
        for name, value in block.items():
            if name not in valid_names:
                raise ContractError(
                    f"unknown name '{name}' in expect_totals.{block_name} "
                    f"(known: {sorted(valid_names)})"
                )
            try:
                count = int(value)
            except (TypeError, ValueError) as exc:
                raise ContractError(
                    f"expect_totals.{block_name}.{name} must be an integer, got {value!r}"
                ) from exc
            if count < 0:
                raise ContractError(f"expect_totals.{block_name}.{name} must not be negative")
            parsed[name] = count
        return parsed

    # Explicit ceilings override the defaults per key; unmentioned defaults stay in force.
    reason_max = dict(DEFAULT_REASON_MAX)
    reason_max.update(_counts("reason_max", valid_reasons))

    return TotalsExpectation(
        route_min=_counts("route_min", valid_routes),
        reason_max=reason_max,
    )


def load_scenario(path: Path) -> Scenario:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ContractError(f"scenario file not found: {path}") from exc
    except yaml.YAMLError as exc:
        raise ContractError(f"scenario file is not valid YAML: {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ContractError(f"scenario file must contain a mapping at top level: {path}")

    version = raw.get("version")
    if version != SUPPORTED_VERSION:
        raise ContractError(f"unsupported scenario version {version!r} (expected {SUPPORTED_VERSION})")

    scenario_name = raw.get("scenario")
    if not scenario_name:
        raise ContractError("scenario field is required")

    authority_raw = raw.get("authority") or {}
    if "canonical" not in authority_raw:
        raise ContractError("authority.canonical is required")
    authority = AuthorityConfig(
        canonical=str(authority_raw["canonical"]),
        numeric_tolerance=float(authority_raw.get("numeric_tolerance", 0.0)),
    )

    judge_raw = raw.get("judge") or {}
    enabled = bool(judge_raw.get("enabled", False))
    adapter = judge_raw.get("adapter", "recorded")
    if enabled and adapter not in SUPPORTED_ADAPTERS:
        raise ContractError(f"unsupported judge adapter '{adapter}' in v0.1 (supported: {SUPPORTED_ADAPTERS})")
    fixture_path = None
    if enabled:
        fixture_raw = judge_raw.get("fixture")
        if not fixture_raw:
            raise ContractError("judge.fixture is required when judge.enabled is true")
        fixture_path = (path.parent / fixture_raw).resolve()
    judge = JudgeConfig(enabled=enabled, adapter=adapter, fixture_path=fixture_path)

    cases_raw = raw.get("cases")
    if not cases_raw:
        raise ContractError("scenario must declare at least one case")

    cases = []
    seen_ids = set()
    for entry in cases_raw:
        case_id = entry.get("id")
        answer = entry.get("answer")
        expect_raw = entry.get("expect") or {}
        if not case_id or answer is None or "verdict" not in expect_raw or "route" not in expect_raw:
            raise ContractError(f"malformed case entry (needs id, answer, expect.verdict, expect.route): {entry}")
        if case_id in seen_ids:
            raise ContractError(f"duplicate case id: {case_id}")
        seen_ids.add(case_id)
        cases.append(
            Case(
                id=case_id,
                answer=str(answer),
                expect=ExpectedOutcome(
                    verdict=expect_raw["verdict"],
                    route=expect_raw["route"],
                    grounded=expect_raw.get("grounded"),
                ),
            )
        )

    # Imported here, not at module top: runner imports contract, so a top-level import
    # of runner's vocabulary would close an import cycle.
    from judge_gate.runner import ALL_REASONS, ALL_ROUTES

    return Scenario(
        scenario=scenario_name,
        authority=authority,
        judge=judge,
        cases=tuple(cases),
        source_path=path,
        expect_totals=_parse_totals(raw.get("expect_totals"), set(ALL_ROUTES), set(ALL_REASONS)),
    )
