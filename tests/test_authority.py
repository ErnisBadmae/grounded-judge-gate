from judge_gate.authority import AUTHORITY_ACCEPT, AUTHORITY_REJECT, AUTHORITY_UNPARSEABLE, check_authority


def test_accept_on_exact_match():
    assert check_authority("3/4", "3/4").status == AUTHORITY_ACCEPT


def test_accept_on_normalized_match():
    assert check_authority("75%", "3/4").status == AUTHORITY_ACCEPT


def test_reject_on_parsed_mismatch():
    assert check_authority("0.7", "3/4").status == AUTHORITY_REJECT


def test_unparseable_on_non_numeric_text():
    assert check_authority("три четверти", "3/4").status == AUTHORITY_UNPARSEABLE


def test_tolerance_allows_near_matches():
    result = check_authority("0.751", "0.75", numeric_tolerance=0.01)
    assert result.status == AUTHORITY_ACCEPT
