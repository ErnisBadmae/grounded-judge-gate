"""The gate's core self-check invariant (spec section 6): no case can be accepted
without passing deterministic authority, either directly or via a grounded rescue.
"""

from judge_gate.contract import load_scenario
from judge_gate.runner import VERDICT_ACCEPT, run_scenario

SCENARIO_PATH = "scenarios/short_answer.yaml"


def test_every_accept_passed_authority_directly_or_via_grounding():
    scenario = load_scenario(SCENARIO_PATH)
    results = run_scenario(scenario)
    accepted = [r for r in results if r.verdict == VERDICT_ACCEPT]
    assert accepted, "gold set should contain at least one accept"
    for r in accepted:
        assert r.route in ("authority", "judge")
        if r.route == "judge":
            assert r.grounded is not None


def test_gold_set_matches_its_own_contract():
    scenario = load_scenario(SCENARIO_PATH)
    results = run_scenario(scenario)
    failures = [r for r in results if not r.passed]
    assert not failures, f"contract mismatches: {[(r.case_id, r.verdict, r.route) for r in failures]}"
