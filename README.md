# grounded-judge-gate

A raw LLM-judge opinion is not authority, and a kappa computed without understanding
what each side of the comparison actually is can mislead you. This repository is a small,
fully offline demonstration of a short-answer grading gate built around one rule:
**an LLM judge may rescue an equivalent form of an answer, but only if the rescued value
re-passes deterministic authority.** Anything not accepted by authority and not legally
rescued fails closed into manual review.

CLI: `judge-gate`

## Why this exists

On a real tutoring project, comparing a raw LLM judge against a raw exact-match checker
on 25 unique answer triples (27 attempts) gave agreement 0.36 and Cohen's kappa 0.04.
That is **not** a judge-vs-human result, and it is not proof of a bad judge: exact-match
only matched 1 of 25 triples, because almost every answer included worked-out steps the
exact checker was never designed to parse. The metric surfaced a role mismatch, not a
quality problem — the two checkers were answering different questions.

The fix is architectural, not a better prompt:

1. **Deterministic authority is the only thing that can accept or reject on its own.**
2. **The judge is only allowed into the zone authority couldn't parse**, and it may only
   rescue an answer by extracting a value that itself re-passes deterministic authority.
3. **Everything else fails closed** into a manual-review queue with a machine-readable reason.

This repository implements that architecture on one synthetic domain (short-answer
probability) so the mechanism — not the numbers — is reproducible by anyone.

## Architecture

```
                answer
                   |
                   v
        +---------------------+
        | deterministic       |
        | authority           |---- parsed, matches canonical -----> accept
        | (normalize+compare) |---- parsed, doesn't match -----------> reject
        +---------------------+
                   |
           unparseable / non-numeric text
                   |
                   v
        +---------------------+
        | judge (recorded)    |---- not equivalent -----------------> needs_manual_review
        | rescue attempt      |
        +---------------------+
                   |
            claims equivalence, extracts a value
                   |
                   v
        +---------------------+
        | grounding check:    |---- extracted value re-passes -------> accept (route=judge)
        | re-run authority on |      authority
        | the extracted value |---- extracted value fails -----------> needs_manual_review
        +---------------------+      (ungrounded_rescue)
```

Authority's verdict is final in both directions. The judge never overturns an accept and
never overturns an unambiguous reject — it is only ever consulted on text authority could
not parse at all.

## Quickstart (five minutes, offline after install)

```bash
git clone <this-repo>
cd grounded-judge-gate
uv sync              # or: pip install -e ".[dev]"
judge-gate run scenarios/short_answer.yaml --report report.md
```

Expected output (exact numbers depend on the gold set, shape shown here):

```
scenario: short_answer_probability   cases: 15
route=authority: 9   route=judge: 2   manual_review: 4
PASS 15/15 (verdict+route+grounding matched contract)
```

Exit code 0 on a full contract match, 1 on any mismatch (verdict, route, or grounded
value) — the gate is usable as a CI step out of the box. No network calls happen after
`clone`/`sync`; the judge path runs from a recorded JSON fixture
(`scenarios/fixtures/judge_responses.json`), not a live API.

## Calibration

```bash
python scripts/calibrate.py
```

This prints two separate sections, deliberately not conflated:

1. **Raw judge vs. synthetic human label** — agreement, confusion matrix, and Cohen's
   kappa on a small (`n=40`) fully synthetic dataset (`data/calibration_set.json`).
   Cohen's kappa is reimplemented here from its public mathematical definition
   (observed vs. chance-expected agreement); nothing is copied from any other
   implementation. This section demonstrates the mechanic, not a model benchmark.
2. **Grounded three-route pipeline** — coverage, manual-review rate, and unsafe-accept
   count on the gold-set scenario. This is a different kind of result (routing +
   fail-closed behavior) and is intentionally never reported as a second binary kappa.

## Scenario contract

One YAML file = one gate run, fully declarative:

```yaml
version: 1
scenario: short_answer_probability
authority:
  canonical: "3/4"
  numeric_tolerance: 0.0
judge:
  enabled: true
  adapter: recorded
  fixture: fixtures/judge_responses.json
cases:
  - id: exact-fraction
    answer: "3/4"
    expect: {verdict: accept, route: authority}
  - id: verbal-form
    answer: "три четверти"
    expect: {verdict: accept, route: judge, grounded: "3/4"}
  - id: illegal-rescue-trap
    answer: "примерно 0.7"
    expect: {verdict: needs_manual_review, route: judge}
```

The contract checks not just the verdict but the **route** (who decided) and the
**grounding** (what the judge actually extracted). See `scenarios/short_answer.yaml`
for the full 15-case gold set, including 3 illegal-rescue traps where the judge wants
to accept but grounding must block it.

## What this is not

- Not a Langfuse/Promptfoo competitor: no tracing, UI, server, database, or dashboards.
- No Langfuse adapter, no live-judge adapter by default (see below).
- One scenario type only: short numeric answers. Intervals, worked-out proofs,
  code review, and multi-turn agents are out of scope for v0.1.
- No generic contract DSL, plugin system, multi-provider abstraction, or agent framework.
- No CI integration beyond an exit code (no GitHub Action, no badge service).
- Not a production library — a demonstration of a method, with an honest disclaimer.

## Live judge adapter

v0.1 ships only the `recorded` adapter so the whole demo runs offline with zero API
keys. A live OpenAI-compatible adapter is a natural v0.2 candidate but is intentionally
out of scope here — adding one is only worth doing on top of a stable contract format.

## Development

```bash
pip install -e ".[dev]"
pytest -q
```

Tests cover the normalizer, the authority/judge route hierarchy, and the core
invariant: no case can be accepted without passing deterministic authority, either
directly or through a grounded rescue.

## Provenance

This is a clean-room implementation. No code, data, function names, tests, or comments
are copied from any private or employer-owned repository. Cohen's kappa is implemented
from its published mathematical definition. The only real-world numbers referenced (in
the article this repo accompanies) are aggregate counts — `25/27`, `agreement 0.36`,
`kappa 0.04`, `14/16 grounded`, `2/16 blocked` — with the methodology spelled out
explicitly (raw judge vs. raw exact-match, not judge vs. human). No task text, raw
answers, or learner-identifying information from that source appear here or in the
article.

## License

MIT — see `LICENSE`.

---

## На русском

Голое мнение LLM-судьи — не авторитет, а kappa без понимания двух сравниваемых ролей
может ввести в заблуждение. На реальном baseline (25 уникальных троек ответов, 27
попыток) сравнение сырого LLM-judge с сырой exact-проверкой дало agreement 0.36 и
kappa 0.04. Это **не** сравнение с человеком и не доказательство плохого judge:
exact совпал только для 1 из 25 троек, потому что почти все ответы содержали ход
решения, который exact-проверка не умеет разбирать. Метрика обнаружила, что два
контура решали разные задачи, а не то, что один из них хуже другого.

Архитектурное решение, реализованное в этом репозитории:

1. **Детерминированная проверка (authority)** — единственный компонент, который может
   самостоятельно принять или отклонить ответ.
2. **LLM-судья допускается только в узкую роль «спасателя»** эквивалентных текстовых
   форм и обязан заземлить свой вердикт: извлечённое значение повторно проходит через
   детерминированную проверку.
3. **Всё остальное** — что не принято authority и не спасено легально — уходит в
   ручную проверку (`needs_manual_review`) с машиночитаемой причиной.

Демонстрация выполнена на одном синтетическом домене (короткие числовые ответы по
вероятности), полностью офлайн после установки, без API-ключей. Гейт из коробки
пригоден как шаг CI — интеграция через exit code.

Что это НЕ такое: не конкурент Langfuse/Promptfoo, не production-библиотека, не
универсальный DSL для контрактов, не multi-provider фреймворк. Один сценарий, одна
демонстрация метода — с честным дисклеймером.

Реализация clean-room: ни строчки кода, данных или структуры не скопировано ни из
одного приватного или принадлежащего работодателю репозитория. Cohen's kappa
реализована заново по опубликованному математическому определению.
