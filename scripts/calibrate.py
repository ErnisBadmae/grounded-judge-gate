#!/usr/bin/env python3
"""Calibration script (not a CLI subcommand, per spec section 7).

Computes agreement, a confusion matrix, and Cohen's kappa between a raw judge
verdict and a synthetic human label, using a small synthetic dataset shipped in
data/calibration_set.json. This measures raw-judge-vs-human agreement on a binary
accept/reject label; it does NOT measure the grounded three-route pipeline, which
is a different mechanism reported separately below (coverage / manual-review rate).

Clean-room note: Cohen's kappa is reimplemented here from its public mathematical
definition (observed vs. chance-expected agreement over a confusion matrix). No
code, structure, or naming is copied from any other kappa implementation.
"""

from __future__ import annotations

import json
from pathlib import Path

LABELS = ("accept", "reject")

REPO_ROOT = Path(__file__).resolve().parent.parent
CALIBRATION_SET_PATH = REPO_ROOT / "data" / "calibration_set.json"
GOLD_SCENARIO_PATH = REPO_ROOT / "scenarios" / "short_answer.yaml"


def cohens_kappa(pairs: list[tuple[str, str]]) -> tuple[float, float, float | None, dict[str, dict[str, int]]]:
    """pairs: list of (judge_label, human_label). Returns (po, pe, kappa, confusion).

    kappa is None when pe == 1.0: both raters agreed perfectly with themselves on every
    item (a single label used throughout), so chance-expected agreement consumes the
    entire scale and (po - pe) / (1 - pe) is mathematically undefined, not 1.0.
    """
    n = len(pairs)
    confusion = {a: {b: 0 for b in LABELS} for a in LABELS}
    for judge_label, human_label in pairs:
        confusion[judge_label][human_label] += 1

    po = sum(confusion[label][label] for label in LABELS) / n

    judge_totals = {label: sum(confusion[label].values()) for label in LABELS}
    human_totals = {label: sum(confusion[j][label] for j in LABELS) for label in LABELS}

    pe = sum((judge_totals[label] / n) * (human_totals[label] / n) for label in LABELS)

    kappa = (po - pe) / (1 - pe) if pe < 1.0 else None
    return po, pe, kappa, confusion


def print_confusion(confusion: dict[str, dict[str, int]]) -> None:
    print(f"{'judge \\ human':<16}" + "".join(f"{label:>10}" for label in LABELS))
    for judge_label in LABELS:
        row = "".join(f"{confusion[judge_label][h]:>10}" for h in LABELS)
        print(f"{judge_label:<16}{row}")


def run_calibration_section() -> None:
    rows = json.loads(CALIBRATION_SET_PATH.read_text(encoding="utf-8"))
    pairs = [(row["judge_verdict"], row["human_verdict"]) for row in rows]

    po, pe, kappa, confusion = cohens_kappa(pairs)

    print("=== raw judge vs. synthetic human label (binary accept/reject) ===")
    print(f"n = {len(pairs)}")
    print_confusion(confusion)
    print(f"observed agreement (po): {po:.3f}")
    print(f"chance agreement (pe):   {pe:.3f}")
    kappa_display = f"{kappa:.3f}" if kappa is not None else "N/A (undefined: pe == 1.0, degenerate marginals)"
    print(f"Cohen's kappa:           {kappa_display}")
    print()
    print("This number characterizes a raw binary judge against a synthetic human label.")
    print("It is a demonstration of the mechanic on synthetic data, not a benchmark result")
    print("and not evidence of any real model's judge quality.")


def run_grounded_pipeline_section() -> None:
    from judge_gate.contract import load_scenario
    from judge_gate.report import route_counts
    from judge_gate.runner import VERDICT_MANUAL_REVIEW, run_scenario

    scenario = load_scenario(GOLD_SCENARIO_PATH)
    results = run_scenario(scenario)
    counts = route_counts(results)
    total = len(results)
    manual = counts["manual_review"]
    # This checks the structural invariant the runner is supposed to enforce (section 6 of
    # the spec): a judge-routed accept must carry a grounded value. It does NOT mean the
    # extraction was faithful to the original answer -- see README "Threat model /
    # known limitations" for what grounding does and does not guarantee.
    invariant_violations = sum(
        1 for r in results if r.verdict == "accept" and r.route == "judge" and r.grounded is None
    )

    print()
    print("=== grounded three-route pipeline (separate metric, not a second kappa) ===")
    print(f"cases: {total}")
    print(f"coverage (accept via authority or grounded judge): {total - manual}/{total}")
    print(f"manual_review rate: {manual}/{total}")
    print(f"grounding invariant violations (judge-route accept without a grounded value): {invariant_violations}")
    print()
    print("The grounded pipeline's job is to route correctly and fail closed, not to")
    print("match a binary judge-vs-human label, so its result is reported on its own terms.")
    print("Grounding checks that the extracted value matches the canonical answer; it does")
    print("not verify that the extraction was a faithful reading of the original answer text.")


def main() -> int:
    run_calibration_section()
    run_grounded_pipeline_section()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
