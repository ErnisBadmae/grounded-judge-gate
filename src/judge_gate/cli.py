"""judge-gate CLI. v0.1 ships a single subcommand: run."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from judge_gate.contract import ContractError, load_scenario
from judge_gate.judge import JudgeError
from judge_gate.report import markdown_report, stdout_summary
from judge_gate.runner import check_totals, run_scenario


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="judge-gate")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="run a scenario contract and check its outcomes")
    run_parser.add_argument("scenario", type=Path, help="path to a scenario YAML file")
    run_parser.add_argument("--report", type=Path, default=None, help="write a markdown report to this path")

    args = parser.parse_args(argv)

    if args.command == "run":
        return _run(args.scenario, args.report)

    parser.print_help()
    return 1


def _run(scenario_path: Path, report_path: Path | None) -> int:
    try:
        scenario = load_scenario(scenario_path)
        results = run_scenario(scenario)
    except (ContractError, JudgeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(stdout_summary(scenario, results))

    if report_path is not None:
        report_path.write_text(markdown_report(scenario, results), encoding="utf-8")

    # Three gates must hold: every case matched its contract, every declared case
    # actually produced an outcome, AND the run as a whole exercised the branches it
    # claims to test. A run can satisfy every per-case expectation and still be
    # worthless if a whole branch never executed - or if half the cases vanished and
    # only the survivors were graded.
    all_passed = all(r.passed for r in results)
    covered = not check_totals(
        results, scenario.expect_totals, expected_count=len(scenario.cases)
    )
    return 0 if (all_passed and covered) else 1


if __name__ == "__main__":
    raise SystemExit(main())
