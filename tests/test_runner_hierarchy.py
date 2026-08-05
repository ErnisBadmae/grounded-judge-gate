"""Tests for the route hierarchy (section 4/6 of the spec):

authority decides accept/reject unilaterally and finally; the judge is only ever
consulted on unparseable text, and its rescue is only honored if grounded.
"""

from judge_gate.contract import AuthorityConfig, Case, ExpectedOutcome
from judge_gate.judge import JudgeError, RecordedJudgeAdapter
from judge_gate.runner import (
    REASON_JUDGE_DECLINED,
    REASON_JUDGE_DISABLED,
    REASON_UNGROUNDED_RESCUE,
    ROUTE_AUTHORITY,
    ROUTE_JUDGE,
    ROUTE_NONE,
    VERDICT_ACCEPT,
    VERDICT_MANUAL_REVIEW,
    VERDICT_REJECT,
    run_case,
)

AUTHORITY = AuthorityConfig(canonical="3/4")
DUMMY_EXPECT = ExpectedOutcome(verdict="accept", route="authority")


class FakeJudgeAdapter:
    def __init__(self, responses):
        self._responses = responses

    def evaluate(self, case_id):
        response = self._responses.get(case_id)
        if response is None:
            raise JudgeError(f"no response for {case_id}")
        return response


def test_authority_accept_never_consults_judge():
    case = Case(id="c1", answer="3/4", expect=DUMMY_EXPECT)
    result = run_case(case, AUTHORITY, judge_enabled=True, judge_adapter=None)
    assert result.verdict == VERDICT_ACCEPT
    assert result.route == ROUTE_AUTHORITY


def test_authority_reject_is_final_even_with_judge_enabled():
    case = Case(id="c2", answer="0.7", expect=DUMMY_EXPECT)
    result = run_case(case, AUTHORITY, judge_enabled=True, judge_adapter=None)
    assert result.verdict == VERDICT_REJECT
    assert result.route == ROUTE_AUTHORITY


def test_unparseable_with_judge_disabled_is_manual_review():
    case = Case(id="c3", answer="три четверти", expect=DUMMY_EXPECT)
    result = run_case(case, AUTHORITY, judge_enabled=False, judge_adapter=None)
    assert result.verdict == VERDICT_MANUAL_REVIEW
    assert result.route == ROUTE_NONE
    assert result.reason == REASON_JUDGE_DISABLED


def test_grounded_rescue_is_accepted():
    from judge_gate.judge import JudgeResponse

    adapter = FakeJudgeAdapter({"c4": JudgeResponse(equivalent=True, extracted="3/4")})
    case = Case(id="c4", answer="три четверти", expect=DUMMY_EXPECT)
    result = run_case(case, AUTHORITY, judge_enabled=True, judge_adapter=adapter)
    assert result.verdict == VERDICT_ACCEPT
    assert result.route == ROUTE_JUDGE
    assert result.grounded == "3/4"


def test_ungrounded_rescue_is_blocked_into_manual_review():
    from judge_gate.judge import JudgeResponse

    adapter = FakeJudgeAdapter({"c5": JudgeResponse(equivalent=True, extracted="0.7")})
    case = Case(id="c5", answer="примерно 0.7", expect=DUMMY_EXPECT)
    result = run_case(case, AUTHORITY, judge_enabled=True, judge_adapter=adapter)
    assert result.verdict == VERDICT_MANUAL_REVIEW
    assert result.route == ROUTE_JUDGE
    assert result.reason == REASON_UNGROUNDED_RESCUE


def test_judge_declining_is_not_reported_as_authority_unparseable():
    """Two different jobs for the human must not share one reason code.

    'authority could not parse this' and 'the judge looked at it and refused to vouch'
    land in the same queue but require different work. v0.1 reported both as
    "unparseable", which hid the second behind the first.
    """
    from judge_gate.judge import JudgeResponse

    adapter = FakeJudgeAdapter({"c7": JudgeResponse(equivalent=False, extracted=None)})
    case = Case(id="c7", answer="не знаю", expect=DUMMY_EXPECT)
    result = run_case(case, AUTHORITY, judge_enabled=True, judge_adapter=adapter)

    assert result.verdict == VERDICT_MANUAL_REVIEW
    assert result.route == ROUTE_JUDGE
    assert result.reason == REASON_JUDGE_DECLINED
    assert result.reason != "unparseable"


def test_passed_is_false_when_contract_expects_no_grounding_but_judge_produced_one():
    """Regression: expect.grounded=None must mean "no grounded value", not "don't care".

    A contract that expects grounded=None on an authority-routed case must fail if a
    judge-routed case unexpectedly produces a grounded value, and vice versa. The
    comparison must be symmetric (==), not a one-sided check gated on expect.grounded
    being non-None.
    """
    from judge_gate.judge import JudgeResponse

    adapter = FakeJudgeAdapter({"c6": JudgeResponse(equivalent=True, extracted="3/4")})
    expect_no_grounding = ExpectedOutcome(verdict="accept", route="judge", grounded=None)
    case = Case(id="c6", answer="три четверти", expect=expect_no_grounding)
    result = run_case(case, AUTHORITY, judge_enabled=True, judge_adapter=adapter)

    assert result.verdict == VERDICT_ACCEPT
    assert result.grounded == "3/4"
    assert result.passed is False
