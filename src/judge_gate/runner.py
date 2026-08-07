"""Runs a scenario's cases through authority -> judge-rescue -> fail-closed and checks the contract."""

from __future__ import annotations

from dataclasses import dataclass

from judge_gate.authority import AUTHORITY_ACCEPT, AUTHORITY_REJECT, check_authority
from judge_gate.contract import (
    AuthorityConfig,
    Case,
    ExpectedOutcome,
    Scenario,
    TotalsExpectation,
)
from judge_gate.judge import JudgeError, JudgeResponse, RecordedJudgeAdapter
from judge_gate.totals import TotalsContract, check_run

VERDICT_ACCEPT = "accept"
VERDICT_REJECT = "reject"
VERDICT_MANUAL_REVIEW = "needs_manual_review"

ROUTE_AUTHORITY = "authority"
ROUTE_JUDGE = "judge"
ROUTE_NONE = "none"

REASON_JUDGE_DISABLED = "judge_disabled"
REASON_UNGROUNDED_RESCUE = "ungrounded_rescue"
# The judge answered and declined to claim equivalence. This is NOT the same as the
# authority stage failing to parse the text: there the judge was never consulted, here it
# was and it said no. Both land a human in the review queue, but with different work to do,
# so they must not share a reason code. (v0.1 reported both as "unparseable".)
REASON_JUDGE_DECLINED = "judge_declined"
REASON_JUDGE_ERROR = "judge_error"
REASON_TIMEOUT = "timeout"

ALL_REASONS = (
    REASON_JUDGE_DISABLED,
    REASON_UNGROUNDED_RESCUE,
    REASON_JUDGE_DECLINED,
    REASON_JUDGE_ERROR,
    REASON_TIMEOUT,
)
ALL_ROUTES = (ROUTE_AUTHORITY, ROUTE_JUDGE, ROUTE_NONE)


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    answer: str
    verdict: str
    route: str
    grounded: str | None
    reason: str | None
    expect: ExpectedOutcome

    @property
    def passed(self) -> bool:
        if self.verdict != self.expect.verdict:
            return False
        if self.route != self.expect.route:
            return False
        if self.grounded != self.expect.grounded:
            return False
        return True


def run_case(case: Case, authority_cfg: AuthorityConfig, judge_enabled: bool, judge_adapter: RecordedJudgeAdapter | None) -> CaseResult:
    auth = check_authority(case.answer, authority_cfg.canonical, authority_cfg.numeric_tolerance)

    if auth.status == AUTHORITY_ACCEPT:
        return CaseResult(case.id, case.answer, VERDICT_ACCEPT, ROUTE_AUTHORITY, None, None, case.expect)
    if auth.status == AUTHORITY_REJECT:
        return CaseResult(case.id, case.answer, VERDICT_REJECT, ROUTE_AUTHORITY, None, None, case.expect)

    # auth.status == unparseable: only zone the judge is allowed into.
    if not judge_enabled or judge_adapter is None:
        return CaseResult(case.id, case.answer, VERDICT_MANUAL_REVIEW, ROUTE_NONE, None, REASON_JUDGE_DISABLED, case.expect)

    try:
        response: JudgeResponse = judge_adapter.evaluate(case.id)
    except JudgeError:
        return CaseResult(case.id, case.answer, VERDICT_MANUAL_REVIEW, ROUTE_JUDGE, None, REASON_JUDGE_ERROR, case.expect)

    if response.timeout:
        return CaseResult(case.id, case.answer, VERDICT_MANUAL_REVIEW, ROUTE_JUDGE, None, REASON_TIMEOUT, case.expect)

    if not response.equivalent:
        return CaseResult(case.id, case.answer, VERDICT_MANUAL_REVIEW, ROUTE_JUDGE, None, REASON_JUDGE_DECLINED, case.expect)

    # Judge claims equivalence: never trust it directly. Ground it back through authority.
    grounding = check_authority(response.extracted or "", authority_cfg.canonical, authority_cfg.numeric_tolerance)
    if grounding.status == AUTHORITY_ACCEPT:
        return CaseResult(case.id, case.answer, VERDICT_ACCEPT, ROUTE_JUDGE, response.extracted, None, case.expect)

    return CaseResult(case.id, case.answer, VERDICT_MANUAL_REVIEW, ROUTE_JUDGE, response.extracted, REASON_UNGROUNDED_RESCUE, case.expect)


INFRASTRUCTURE_REASONS = (REASON_JUDGE_ERROR, REASON_TIMEOUT)


def totals_contract(expectation: TotalsExpectation) -> TotalsContract:
    """The contract this pipeline runs under, however the expectation was built.

    Passing ``infrastructure_reasons`` here rather than relying on
    :func:`contract._parse_totals` is the point: until v0.3 the zero-ceiling on
    judge_error/timeout was applied only on the YAML path, so a ``TotalsExpectation``
    constructed directly ran with no protection at all. A safety invariant that
    depends on which constructor you used is not an invariant.
    """
    return TotalsContract(
        routes=ALL_ROUTES,
        reasons=ALL_REASONS,
        infrastructure_reasons=INFRASTRUCTURE_REASONS,
        route_min=expectation.route_min,
        reason_max=expectation.reason_max,
    )


def check_totals(
    results: list[CaseResult],
    expectation: TotalsExpectation,
    *,
    expected_count: int | None = None,
) -> list[str]:
    """Return aggregate contract violations; empty list means the run is well-covered.

    `route_min` counts the branch each case actually took, not the display grouping in the
    report (where manual_review is shown as its own column). "How many cases went through
    the judge" is the question that catches an absent judge; "how many were accepted via
    the judge" is not.

    ``expected_count`` is the number of cases the run was supposed to produce an
    outcome for. Supplying it turns on conservation: a runner that silently dropped
    cases can no longer report a clean pass on the survivors.

    The counting itself lives in :mod:`judge_gate.totals`, which knows nothing about
    judges: the rule is not specific to this pipeline, and keeping one implementation
    means a second caller cannot drift away from it.
    """
    return check_run(
        ((r.route, r.reason) for r in results),
        totals_contract(expectation),
        expected_count=expected_count,
    )


def run_scenario(scenario: Scenario) -> list[CaseResult]:
    judge_adapter = None
    if scenario.judge.enabled:
        judge_adapter = RecordedJudgeAdapter(scenario.judge.fixture_path)

    return [
        run_case(case, scenario.authority, scenario.judge.enabled, judge_adapter)
        for case in scenario.cases
    ]
