"""Scenario contract: parses a declarative YAML file into runner-ready dataclasses."""

from __future__ import annotations

from dataclasses import dataclass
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

    return Scenario(
        scenario=scenario_name,
        authority=authority,
        judge=judge,
        cases=tuple(cases),
        source_path=path,
    )
