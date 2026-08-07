"""Aggregate coverage expectations.

These tests exist because of a failure mode per-case contracts structurally cannot see:
a run where the component under test never executed. Every individual case can satisfy
its expectation while the branch that gives the run its meaning never ran once.
"""

import pytest

from judge_gate.contract import ContractError, ExpectedOutcome, TotalsExpectation, load_scenario
from judge_gate.runner import (
    REASON_JUDGE_ERROR,
    ROUTE_AUTHORITY,
    ROUTE_JUDGE,
    VERDICT_ACCEPT,
    VERDICT_MANUAL_REVIEW,
    CaseResult,
    check_totals,
)

SCENARIO_PATH = "scenarios/short_answer.yaml"
DUMMY_EXPECT = ExpectedOutcome(verdict="accept", route="authority")


def _result(case_id, route, verdict=VERDICT_ACCEPT, reason=None):
    return CaseResult(case_id, "answer", verdict, route, None, reason, DUMMY_EXPECT)


def test_route_floor_catches_branch_that_never_ran():
    """The regression this whole feature exists for.

    Ten cases, all decided by authority, all individually valid. The judge branch never
    executed, so the run proves nothing about the judge — and only a floor can say so.
    """
    results = [_result(f"c{i}", ROUTE_AUTHORITY) for i in range(10)]

    assert check_totals(results, TotalsExpectation(route_min={ROUTE_AUTHORITY: 2})) == []

    violations = check_totals(results, TotalsExpectation(route_min={ROUTE_JUDGE: 1}))
    assert len(violations) == 1
    assert "not exercised" in violations[0]
    assert "judge" in violations[0]


def test_reason_ceiling_catches_unreachable_judge():
    """An unreachable judge looks like a legal review queue, case by case.

    Every row is a valid needs_manual_review. Nothing in the per-case contract is violated.
    The only signal that the run is broken rather than merely cautious is the reason code
    appearing on every case at once.
    """
    results = [
        _result(f"c{i}", ROUTE_JUDGE, VERDICT_MANUAL_REVIEW, REASON_JUDGE_ERROR) for i in range(5)
    ]

    violations = check_totals(results, TotalsExpectation(reason_max={REASON_JUDGE_ERROR: 0}))
    assert len(violations) == 1
    assert "judge_error" in violations[0]

    # The route floor alone would NOT have caught this: the cases did take the judge
    # route. Since v0.3 the zero-ceiling holds however the expectation was built, so
    # isolating the floor now requires an EXPLICIT, visible opt-out.
    floor_only = TotalsExpectation(
        route_min={ROUTE_JUDGE: 1}, reason_max={REASON_JUDGE_ERROR: 5}
    )
    assert check_totals(results, floor_only) == []


def test_judge_failures_are_forbidden_by_default_without_any_expect_totals():
    """A scenario that declares nothing must still fail on an unreachable judge.

    Regression from the first cut of this feature: the protection was opt-in. A scenario
    that simply omitted expect_totals ran with a judge that raised on every single case
    and reported green — the exact silent pass this module exists to prevent, shipped as
    the default. Ceilings on infrastructure failures are now fail-closed.
    """
    from judge_gate.contract import _parse_totals

    silent = _parse_totals(None, {ROUTE_JUDGE}, {REASON_JUDGE_ERROR, "timeout"})
    results = [
        _result(f"c{i}", ROUTE_JUDGE, VERDICT_MANUAL_REVIEW, REASON_JUDGE_ERROR) for i in range(3)
    ]

    violations = check_totals(results, silent)
    assert len(violations) == 1
    assert "judge_error" in violations[0]


def test_explicit_ceiling_overrides_the_default():
    """Testing judge-error handling on purpose stays possible: raise the ceiling."""
    from judge_gate.contract import _parse_totals

    expectation = _parse_totals(
        {"reason_max": {REASON_JUDGE_ERROR: 3}}, {ROUTE_JUDGE}, {REASON_JUDGE_ERROR, "timeout"}
    )
    results = [
        _result(f"c{i}", ROUTE_JUDGE, VERDICT_MANUAL_REVIEW, REASON_JUDGE_ERROR) for i in range(3)
    ]

    assert check_totals(results, expectation) == []
    assert expectation.reason_max["timeout"] == 0, "untouched defaults must stay in force"


def test_route_floor_alone_does_not_prove_the_branch_worked():
    """A floor is satisfied by cases that took the branch only to crash on it.

    This is why floors and ceilings are both needed, and why the article must not sell
    floors as proof of a working branch. The opt-out below is deliberately explicit:
    tolerating a broken judge is a decision someone has to write down.
    """
    results = [
        _result(f"c{i}", ROUTE_JUDGE, VERDICT_MANUAL_REVIEW, REASON_JUDGE_ERROR) for i in range(3)
    ]
    tolerant = TotalsExpectation(
        route_min={ROUTE_JUDGE: 2}, reason_max={REASON_JUDGE_ERROR: 3}
    )
    assert check_totals(results, tolerant) == []


def test_zero_ceiling_holds_for_a_hand_built_expectation():
    """v0.3 corrective: until then the ceiling was applied only by _parse_totals, so
    a TotalsExpectation built by constructor ran with no protection at all. A safety
    invariant that depends on which constructor you used is not an invariant."""
    results = [
        _result(f"c{i}", ROUTE_JUDGE, VERDICT_MANUAL_REVIEW, REASON_JUDGE_ERROR) for i in range(3)
    ]
    violations = check_totals(results, TotalsExpectation(reason_max={}))
    assert len(violations) == 1
    assert "judge_error" in violations[0]


def test_conservation_catches_cases_that_never_produced_a_result():
    """The defect a floor cannot see: the run graded only the survivors.

    Twelve cases went in, one result came out. Every per-case contract on that one
    result can hold, every branch floor can be met - and eleven cases were never
    assessed at all."""
    results = [_result("c0", ROUTE_AUTHORITY, VERDICT_ACCEPT, None)]
    violations = check_totals(
        results, TotalsExpectation(route_min={ROUTE_AUTHORITY: 1}), expected_count=12
    )
    assert len(violations) == 1
    assert "11 of 12 input(s) produced no outcome" in violations[0]


def test_conservation_passes_when_every_case_is_accounted_for():
    results = [_result(f"c{i}", ROUTE_AUTHORITY, VERDICT_ACCEPT, None) for i in range(12)]
    assert check_totals(results, TotalsExpectation(), expected_count=12) == []


def test_unknown_names_in_totals_are_rejected_at_load():
    """A typo'd floor is a constraint that can never fire — the bug this block prevents."""
    from judge_gate.contract import _parse_totals

    with pytest.raises(ContractError, match="unknown name 'judge_route'"):
        _parse_totals({"route_min": {"judge_route": 1}}, {"judge"}, {"timeout"})

    with pytest.raises(ContractError, match="unknown name 'judge_timeout'"):
        _parse_totals({"reason_max": {"judge_timeout": 0}}, {"judge"}, {"timeout"})

    with pytest.raises(ContractError, match="unknown expect_totals keys"):
        _parse_totals({"rout_min": {"judge": 1}}, {"judge"}, {"timeout"})


def test_shipped_scenario_declares_coverage_and_meets_it():
    """The shipped gold set must both declare floors and satisfy them."""
    from judge_gate.runner import run_scenario

    scenario = load_scenario(SCENARIO_PATH)
    assert scenario.expect_totals.route_min, "gold set must declare route floors"
    assert scenario.expect_totals.reason_max, "gold set must declare failure-reason ceilings"

    violations = check_totals(run_scenario(scenario), scenario.expect_totals)
    assert violations == []
