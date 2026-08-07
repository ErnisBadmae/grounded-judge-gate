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


def test_observation_outside_the_vocabulary_is_a_violation_not_a_shrug():
    """An unrecognised branch means the caller and the contract disagree about
    what the pipeline does; counting it silently would hide exactly that."""
    violations = check_run([("teleport", None)], _contract())
    assert any("outside the declared vocabulary" in v for v in violations)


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
