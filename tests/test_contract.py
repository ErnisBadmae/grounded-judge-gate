import pytest

from judge_gate.contract import ContractError, load_scenario

SCENARIO_PATH = "scenarios/short_answer.yaml"


def test_loads_gold_set_scenario():
    scenario = load_scenario(SCENARIO_PATH)
    assert scenario.scenario == "short_answer_probability"
    assert scenario.authority.canonical == "3/4"
    assert scenario.judge.enabled is True
    assert len(scenario.cases) >= 12


def test_rejects_unknown_version(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("version: 2\nscenario: x\nauthority: {canonical: '1/2'}\ncases: []\n", encoding="utf-8")
    with pytest.raises(ContractError):
        load_scenario(bad)
