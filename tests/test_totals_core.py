"""The domain-free aggregate core: floors, ceilings, and its own typo-safety.

These tests use a vocabulary that has nothing to do with judges or answers - that is
the point. The rule "absence must not be indistinguishable from success" is not
specific to the judge pipeline, and this module is what a second, unrelated caller
depends on.
"""

import pytest

from judge_gate.totals import TotalsContract, TotalsContractError, check_run

# A deliberately foreign vocabulary: a triage pipeline, not a short-answer judge.
ROUTES = ("apply", "review", "drop")
REASONS = ("model_error", "incomplete_batch", "low_signal")


def _contract(**kwargs) -> TotalsContract:
    base = {"routes": ROUTES, "reasons": REASONS}
    base.update(kwargs)
    return TotalsContract(**base)


def test_floor_catches_a_branch_that_never_ran():
    observations = [("drop", "low_signal")] * 20
    violations = check_run(observations, _contract(route_min={"apply": 1}))
    assert len(violations) == 1
    assert "not exercised" in violations[0]


def test_floor_is_satisfied_once_the_branch_is_taken():
    observations = [("drop", "low_signal")] * 19 + [("apply", None)]
    assert check_run(observations, _contract(route_min={"apply": 1})) == []


def test_ceiling_catches_a_branch_that_ran_and_failed_on_everything():
    """Every row is individually legal; the run as a whole is dead. This is the
    case a floor alone cannot see."""
    observations = [("review", "model_error")] * 12
    violations = check_run(
        observations, _contract(route_min={"review": 2}, reason_max={"model_error": 0})
    )
    assert len(violations) == 1
    assert "allows at most 0" in violations[0]


def test_infrastructure_reasons_are_forbidden_without_being_declared():
    """The §5a rule: a protection you have to remember to switch on is not a
    protection. A contract that declares no expectations at all must still fail
    when the mechanism itself was broken."""
    observations = [("review", "model_error")] * 3
    violations = check_run(
        observations, _contract(infrastructure_reasons=("model_error",))
    )
    assert len(violations) == 1
    assert "allows at most 0" in violations[0]


def test_infrastructure_ceiling_can_be_raised_but_only_explicitly():
    observations = [("review", "model_error")] * 3
    contract = _contract(
        infrastructure_reasons=("model_error",), reason_max={"model_error": 5}
    )
    assert contract.reason_max["model_error"] == 5
    assert check_run(observations, contract) == []


def test_unknown_route_name_in_a_floor_is_rejected_at_construction():
    """A typo yields a constraint that can never fire - the same silent green,
    one storey up."""
    with pytest.raises(TotalsContractError, match="unknown name 'aply'"):
        _contract(route_min={"aply": 1})


def test_unknown_reason_name_in_a_ceiling_is_rejected_at_construction():
    with pytest.raises(TotalsContractError, match="unknown name"):
        _contract(reason_max={"modelerror": 0})


def test_negative_and_non_integer_bounds_are_rejected():
    with pytest.raises(TotalsContractError, match="must not be negative"):
        _contract(route_min={"apply": -1})
    with pytest.raises(TotalsContractError, match="must be an integer"):
        _contract(route_min={"apply": "two"})


def test_contract_without_routes_is_rejected():
    with pytest.raises(TotalsContractError, match="at least one route"):
        TotalsContract(routes=())


def test_observation_outside_the_vocabulary_is_a_hard_error():
    """An unrecognised branch means the caller and the contract disagree about what
    the pipeline does: a whole branch would go uncounted. That is a defect in the
    caller, not an outcome of the run, so it raises rather than being reported."""
    with pytest.raises(TotalsContractError, match="observed route 'teleport'"):
        check_run([("teleport", None)], _contract())


def test_observed_reason_outside_the_vocabulary_is_a_hard_error():
    with pytest.raises(TotalsContractError, match="observed reason 'weird'"):
        check_run([("apply", "weird")], _contract())


# ─── conservation: you cannot assess what never arrived ──────────────────────


def test_inputs_that_produced_no_outcome_are_reported():
    """12 inputs, 1 observation. Every floor and ceiling can be satisfied by the
    single survivor while eleven inputs were never classified at all."""
    violations = check_run(
        [("apply", None)], _contract(route_min={"apply": 1}), expected_count=12
    )
    assert len(violations) == 1
    assert "11 of 12 input(s) produced no outcome" in violations[0]


def test_conservation_holds_when_everything_is_accounted_for():
    observations = [("apply", None)] * 5 + [("drop", None)] * 7
    assert check_run(observations, _contract(), expected_count=12) == []


def test_declared_exclusions_close_the_gap_legitimately():
    """The only sanctioned hole in conservation: named, counted, never assumed."""
    contract = _contract(exclusion_reasons=("out_of_window",))
    violations = check_run(
        [("apply", None)] * 5,
        contract,
        expected_count=12,
        exclusions={"out_of_window": 7},
    )
    assert violations == []


def test_undeclared_exclusion_name_is_a_hard_error():
    with pytest.raises(TotalsContractError, match="unknown name 'made_up'"):
        check_run([], _contract(), expected_count=1, exclusions={"made_up": 1})


def test_more_outcomes_than_inputs_is_also_reported():
    violations = check_run([("apply", None)] * 3, _contract(), expected_count=2)
    assert len(violations) == 1
    assert "more outcomes than inputs" in violations[0]


def test_conservation_is_skipped_only_when_explicitly_unknown():
    assert check_run([("apply", None)], _contract(), expected_count=None) == []


def test_opt_out_of_an_infrastructure_ceiling_is_reportable():
    """Tolerating broken infrastructure is allowed, but must never be invisible."""
    contract = _contract(
        infrastructure_reasons=("model_error",), reason_max={"model_error": 4}
    )
    assert contract.opted_out_of() == {"model_error": 4}
    assert _contract(infrastructure_reasons=("model_error",)).opted_out_of() == {}


def test_empty_run_trips_every_declared_floor():
    """Nothing ran at all - the loudest possible version of the defect."""
    violations = check_run([], _contract(route_min={"apply": 1, "review": 1}))
    assert len(violations) == 2


def test_a_clean_run_reports_no_violations():
    observations = [("apply", None), ("review", "low_signal"), ("drop", "low_signal")]
    contract = _contract(
        infrastructure_reasons=("model_error",),
        route_min={"apply": 1, "review": 1},
    )
    assert check_run(observations, contract) == []
