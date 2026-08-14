#!/usr/bin/env python3
"""Предрелизная проверка: собрать пакет, поставить в чистое окружение, прогнать
полные наборы тестов всех потребителей против собранного артефакта.

Зачем командой, а не пунктом в чеклисте: этот же репозиторий утверждает, что
защита, которую нужно не забыть включить, защитой не является. Чеклист «перед
релизом прогнать потребителей» — ровно такая защита.

Объём проверки объявляет сам потребитель полем `tests=`. По умолчанию — весь
`tests/`, потому что контрактные тесты показывают лишь, что интеграция с ядром
жива, а не что ядро не сломало всё остальное. Но у потребителя может быть набор,
уходящий в сеть и идущий десятками минут; тогда он обязан назвать срез сам, и это
осознанное сужение, а не молчаливое.

Потребители приватные, поэтому список берётся из файла рядом, а не из кода:

    consumers.txt   # по строке: <имя> path=... [python=...] [tests=a,b]
                    # пустые строки и # игнорируются

Использование:
  python scripts/release_check.py
  python scripts/release_check.py --consumers ../my_consumers.txt
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONSUMERS = REPO_ROOT / "consumers.txt"


@dataclass(frozen=True)
class Consumer:
    name: str
    path: Path
    python: Path
    tests: tuple[str, ...]


@dataclass
class Result:
    name: str
    ok: bool
    detail: str


def _read_consumers(path: Path) -> list[Consumer]:
    if not path.exists():
        return []
    consumers = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        name = parts[0]
        fields = dict(p.split("=", 1) for p in parts[1:] if "=" in p)
        if "path" not in fields:
            raise ValueError(f"у потребителя {name} не указан path=")
        repo = Path(fields["path"])
        python = Path(fields.get("python") or repo / "venv" / "Scripts" / "python.exe")
        tests = tuple(t for t in fields.get("tests", "tests/").split(",") if t)
        consumers.append(Consumer(name=name, path=repo, python=python, tests=tests))
    return consumers


def _run(args: list[str], cwd: Path | None = None, env: dict | None = None) -> tuple[int, str]:
    proc = subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def build_wheel(workdir: Path) -> Path | None:
    # --no-isolation намеренно: изолированная сборка поднимает свой pip, который
    # читает пользовательский pip.ini и лезет в сеть за зависимостями сборки. Если
    # прокси оттуда недоступен, предрелизная проверка падает по причине, не имеющей
    # отношения к релизу. Зависимости сборки уже стоят в этом окружении.
    code, out = _run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(workdir)],
        cwd=REPO_ROOT,
        env=dict(os.environ),
    )
    if code != 0:
        print(out[-2000:])
        return None
    wheels = sorted(workdir.glob("*.whl"))
    return wheels[-1] if wheels else None


def check_consumer(consumer: Consumer, wheel: Path, basetemp_root: Path) -> Result:
    if not consumer.python.exists():
        return Result(consumer.name, False, f"нет интерпретатора: {consumer.python}")
    if not consumer.path.exists():
        return Result(consumer.name, False, f"нет репозитория: {consumer.path}")

    # Ставим собранный артефакт поверх того, что стоит у потребителя. Прокси в
    # пользовательском pip.ini может быть недоступен, поэтому снимаем его явно.
    code, out = _run(
        [str(consumer.python), "-m", "pip", "install", "--proxy", "", "--force-reinstall",
         "--no-deps", str(wheel)],
        cwd=consumer.path,
    )
    if code != 0:
        return Result(consumer.name, False, f"установка не прошла:\n{out[-800:]}")

    # basetemp кладём в домашний каталог, а не в системный временный: на этой
    # машине последний закрыт для pytest, и тесты с фикстурой tmp_path падают ещё
    # до запуска. Проверка сообщала бы о сбое релиза по причине, не имеющей к
    # релизу отношения — ровно тот ложный сигнал, из-за которого гейты отключают.
    basetemp = basetemp_root / consumer.name
    code, out = _run(
        [str(consumer.python), "-m", "pytest", *consumer.tests, "-q",
         "--basetemp", str(basetemp)],
        cwd=consumer.path,
    )
    lines = [ln for ln in out.strip().splitlines() if ln.strip()]
    if code == 0:
        return Result(consumer.name, True, lines[-1] if lines else "<нет вывода>")
    # На сбое короткой строки мало: нужен повод, а не только счёт.
    indent = "\n      "
    return Result(consumer.name, False, indent + indent.join(lines[-12:]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--consumers", type=Path, default=DEFAULT_CONSUMERS)
    args = parser.parse_args()

    consumers = _read_consumers(args.consumers)
    if not consumers:
        print(f"[ERR] не найдено ни одного потребителя в {args.consumers}")
        print("      Проверка без потребителей бессмысленна: она подтвердила бы")
        print("      только то, что пакет собирается.")
        return 1

    print(f"потребителей объявлено: {len(consumers)}")
    workdir = Path(tempfile.mkdtemp(prefix="gjg-release-"))
    # pytest создаёт сам каталог basetemp, но не его родителя, поэтому родитель
    # обязан существовать заранее — иначе прогон падает FileNotFoundError ещё до
    # сбора тестов.
    basetemp_root = Path.home() / ".gjg-release-pytest"
    shutil.rmtree(basetemp_root, ignore_errors=True)
    basetemp_root.mkdir(parents=True, exist_ok=True)
    try:
        print("сборка колеса...")
        wheel = build_wheel(workdir)
        if wheel is None:
            print("[FAIL] пакет не собрался")
            return 1
        print(f"собрано: {wheel.name}\n")

        results = [check_consumer(c, wheel, basetemp_root) for c in consumers]
        for result in results:
            mark = "PASS" if result.ok else "FAIL"
            print(f"[{mark}] {result.name}: {result.detail}")

        failed = [r for r in results if not r.ok]
        print()
        if failed:
            print(f"РЕЛИЗ НЕ ГОТОВ: потребителей со сбоем — {len(failed)} из {len(results)}")
            return 1
        print(f"РЕЛИЗ ГОТОВ: все {len(results)} потребителей зелёные на собранном артефакте")
        return 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        shutil.rmtree(basetemp_root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
