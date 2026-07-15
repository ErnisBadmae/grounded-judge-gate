"""Judge adapters. v0.1 ships only a recorded (offline) adapter.

The judge's only legal role is to rescue an equivalent textual form of the canonical
answer. Its opinion is never trusted directly: the runner re-checks `extracted`
against deterministic authority before any judge-routed case can be accepted.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


class JudgeError(Exception):
    """Raised when the judge cannot produce a usable response for a case."""


@dataclass(frozen=True)
class JudgeResponse:
    equivalent: bool
    extracted: str | None
    timeout: bool = False


class RecordedJudgeAdapter:
    """Reads pre-recorded judge responses from a JSON fixture. No network calls."""

    def __init__(self, fixture_path: Path):
        try:
            raw = json.loads(fixture_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise JudgeError(f"judge fixture not found: {fixture_path}") from exc
        except json.JSONDecodeError as exc:
            raise JudgeError(f"judge fixture is not valid JSON: {fixture_path}") from exc
        self._responses: dict[str, dict] = raw

    def evaluate(self, case_id: str) -> JudgeResponse:
        entry = self._responses.get(case_id)
        if entry is None:
            raise JudgeError(f"no recorded judge response for case '{case_id}'")
        if entry.get("timeout"):
            return JudgeResponse(equivalent=False, extracted=None, timeout=True)
        return JudgeResponse(
            equivalent=bool(entry.get("equivalent", False)),
            extracted=entry.get("extracted"),
        )
