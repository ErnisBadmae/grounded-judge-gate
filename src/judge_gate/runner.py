"""Runs a scenario's cases through authority -> judge-rescue -> fail-closed and checks the contract."""

from __future__ import annotations

from dataclasses import dataclass

from judge_gate.authority import AUTHORITY_ACCEPT, AUTHORITY_REJECT, check_authority
from judge_gate.contract import AuthorityConfig, Case, ExpectedOutcome, Scenario
from judge_gate.judge import JudgeError, JudgeResponse, RecordedJudgeAdapter

VERDICT_ACCEPT = "accept"
VERDICT_REJECT = "reject"
VERDICT_MANUAL_REVIEW = "needs_manual_review"

ROUTE_AUTHORITY = "authority"
ROUTE_JUDGE = "judge"
ROUTE_NONE = "none"

REASON_JUDGE_DISABLED = "judge_disabled"
REASON_UNGROUNDED_RESCUE = "ungrounded_rescue"
REASON_UNPARSEABLE = "unparseable"
REASON_JUDGE_ERROR = "judge_error"
REASON_TIMEOUT = "timeout"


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
        if self.expect.grounded is not None and self.grounded != self.expect.grounded:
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
        return CaseResult(case.id, case.answer, VERDICT_MANUAL_REVIEW, ROUTE_JUDGE, None, REASON_UNPARSEABLE, case.expect)

    # Judge claims equivalence: never trust it directly. Ground it back through authority.
    grounding = check_authority(response.extracted or "", authority_cfg.canonical, authority_cfg.numeric_tolerance)
    if grounding.status == AUTHORITY_ACCEPT:
        return CaseResult(case.id, case.answer, VERDICT_ACCEPT, ROUTE_JUDGE, response.extracted, None, case.expect)

    return CaseResult(case.id, case.answer, VERDICT_MANUAL_REVIEW, ROUTE_JUDGE, response.extracted, REASON_UNGROUNDED_RESCUE, case.expect)


def run_scenario(scenario: Scenario) -> list[CaseResult]:
    judge_adapter = None
    if scenario.judge.enabled:
        judge_adapter = RecordedJudgeAdapter(scenario.judge.fixture_path)

    return [
        run_case(case, scenario.authority, scenario.judge.enabled, judge_adapter)
        for case in scenario.cases
    ]
