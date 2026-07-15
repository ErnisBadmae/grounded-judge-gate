import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from calibrate import cohens_kappa  # noqa: E402


def test_kappa_is_defined_for_a_mixed_confusion_matrix():
    pairs = [("accept", "accept")] * 22 + [("accept", "reject")] * 10
    pairs += [("reject", "accept")] * 5 + [("reject", "reject")] * 3
    po, pe, kappa, _ = cohens_kappa(pairs)
    assert kappa is not None
    assert 0.0 < kappa < 0.2


def test_kappa_is_none_for_degenerate_marginals():
    # Every pair is ("accept", "accept"): both raters used a single label throughout,
    # so pe == 1.0 and (po - pe) / (1 - pe) is undefined, not 1.0.
    pairs = [("accept", "accept")] * 10
    po, pe, kappa, _ = cohens_kappa(pairs)
    assert pe == 1.0
    assert po == 1.0
    assert kappa is None
