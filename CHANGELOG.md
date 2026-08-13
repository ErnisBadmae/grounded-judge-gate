# Changelog

## 0.3.0 — safety-invariant corrective (breaking)

### Packaging: first PyPI release

`0.3.0` is the first version published to PyPI. The code is unchanged from the
GitHub tag; only distribution metadata was completed:

- `py.typed` marker ships with the package, so consumers running `mypy` see the
  annotations instead of treating the package as untyped;
- project URLs, classifiers, keywords and author added for the PyPI listing.

Two holes were found by wiring the package into a live pipeline rather than by
reading it. Both are the defect the package exists to prevent, one storey up.

### Breaking: zero-ceilings no longer depend on how the contract was built

Until 0.2.0 the implicit `judge_error: 0` / `timeout: 0` ceiling was applied by
`contract._parse_totals`, i.e. **only on the YAML path**. A `TotalsExpectation`
built by constructor ran with no protection at all:

```python
# 0.2.0: three cases with judge_error, no violations reported
check_totals(results, TotalsExpectation(route_min={ROUTE_JUDGE: 2}, reason_max={}))
```

A safety invariant that depends on which constructor you used is not an
invariant. The defaulting moved into `TotalsContract`, so every construction path
behaves identically.

**Migration.** A run that legitimately tolerates a broken judge must now say so:

```python
# before: reason_max={}          (silently unprotected)
# after:  an explicit, reviewable opt-out
TotalsExpectation(route_min={ROUTE_JUDGE: 2}, reason_max={REASON_JUDGE_ERROR: 3})
```

`TotalsContract.opted_out_of()` reports raised infrastructure ceilings so an
opt-out is visible rather than merely legal.

### New: conservation of inputs

Floors prove a branch ran; they cannot prove that everything which went in came
out. A run that drops eleven of twelve inputs and grades the survivor satisfies
every per-case contract and every floor.

`check_run(..., expected_count=N, exclusions={...})` enforces:

```
expected_count == observed outcomes + declared exclusions
```

Anything unaccounted for is reported as inputs that vanished before
classification. `exclusion_reasons` on the contract names the only sanctioned
hole, and an undeclared exclusion name is a hard error.

`check_totals(..., expected_count=...)` is optional and defaults to `None`
(check skipped); `cli` and `report` pass `len(scenario.cases)`.

### Breaking: an observation outside the vocabulary raises

`check_run` previously reported an unknown route or reason as a violation. It now
raises `TotalsContractError`: the caller and the contract disagreeing about what
the pipeline does means a whole branch would go uncounted, which is a defect in
the caller rather than an outcome of the run.

### Added in 0.2.x, unchanged here

`judge_gate.totals` holds the domain-free core (`TotalsContract`, `check_run`);
`runner.check_totals` is a thin wrapper over it.
