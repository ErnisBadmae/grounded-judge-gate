"""grounded-judge-gate: a deterministic-authority gate with a grounded LLM-judge rescue path."""

from judge_gate.totals import TotalsContract, TotalsContractError, check_run

__version__ = "0.2.0"

__all__ = ["TotalsContract", "TotalsContractError", "check_run", "__version__"]
