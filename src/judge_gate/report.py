"""Human-readable stdout summary and markdown report generation."""

from __future__ import annotations

from judge_gate.contract import Scenario
from judge_gate.runner import (
    CaseResult,
    ROUTE_AUTHORITY,
    ROUTE_JUDGE,
    VERDICT_MANUAL_REVIEW,
    check_totals,
)


def route_counts(results: list[CaseResult]) -> dict[str, int]:
    counts = {ROUTE_AUTHORITY: 0, ROUTE_JUDGE: 0, "manual_review": 0}
    for r in results:
        if r.verdict == VERDICT_MANUAL_REVIEW:
            counts["manual_review"] += 1
        elif r.route == ROUTE_AUTHORITY:
            counts[ROUTE_AUTHORITY] += 1
        elif r.route == ROUTE_JUDGE:
            counts[ROUTE_JUDGE] += 1
    return counts


def stdout_summary(scenario: Scenario, results: list[CaseResult]) -> str:
    counts = route_counts(results)
    passed = sum(1 for r in results if r.passed)
    total = len(results)
    violations = check_totals(results, scenario.expect_totals)
    lines = [
        f"scenario: {scenario.scenario}   cases: {total}",
        f"route=authority: {counts[ROUTE_AUTHORITY]}   route=judge: {counts[ROUTE_JUDGE]}   manual_review: {counts['manual_review']}",
    ]
    if passed == total:
        lines.append(f"PASS cases    {passed}/{total} (verdict+route+grounding matched contract)")
    else:
        lines.append(f"FAIL cases    {passed}/{total} (verdict+route+grounding matched contract)")
        for r in results:
            if not r.passed:
                lines.append(
                    f"  FAIL {r.case_id}: answer={r.answer!r} "
                    f"got(verdict={r.verdict}, route={r.route}, grounded={r.grounded}) "
                    f"expected(verdict={r.expect.verdict}, route={r.expect.route}, grounded={r.expect.grounded})"
                )

    # Reported as a separate line, never folded into the case count: a run can match every
    # per-case expectation and still have skipped the branch it exists to test.
    if violations:
        lines.append(f"FAIL coverage {len(violations)} aggregate violation(s)")
        lines += [f"  {v}" for v in violations]
    else:
        lines.append("PASS coverage (declared routes exercised, no failure-reason storms)")
    return "\n".join(lines)


def markdown_report(scenario: Scenario, results: list[CaseResult]) -> str:
    counts = route_counts(results)
    passed = sum(1 for r in results if r.passed)
    total = len(results)

    lines = [
        f"# judge-gate report: {scenario.scenario}",
        "",
        f"Cases: {total}  |  Passed: {passed}/{total}  |  "
        f"route=authority: {counts[ROUTE_AUTHORITY]}  route=judge: {counts[ROUTE_JUDGE]}  "
        f"manual_review: {counts['manual_review']}",
        "",
        "## Cases",
        "",
        "| id | answer | verdict | route | grounded | reason | contract |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        contract_mark = "OK" if r.passed else "FAIL"
        lines.append(
            f"| {r.case_id} | `{r.answer}` | {r.verdict} | {r.route} | "
            f"{r.grounded or ''} | {r.reason or ''} | {contract_mark} |"
        )

    violations = check_totals(results, scenario.expect_totals)
    lines += ["", "## Coverage", ""]
    if violations:
        lines += [f"- FAIL {v}" for v in violations]
    else:
        lines.append("All aggregate expectations met (routes exercised, no failure-reason storms).")

    review_queue = [r for r in results if r.verdict == VERDICT_MANUAL_REVIEW]
    lines += ["", "## Manual review queue", ""]
    if review_queue:
        lines += ["| id | answer | reason |", "|---|---|---|"]
        for r in review_queue:
            lines.append(f"| {r.case_id} | `{r.answer}` | {r.reason} |")
    else:
        lines.append("(empty)")

    return "\n".join(lines) + "\n"
