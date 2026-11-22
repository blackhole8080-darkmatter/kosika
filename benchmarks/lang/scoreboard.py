"""The language's numbers: how fast Kosika runs, what it costs to check, and
how much language is written twice.

    python benchmarks/lang/scoreboard.py
    python benchmarks/lang/scoreboard.py --runs 3 --json-out benchmarks/lang/baseline.json

Every program in `programs/` comes twice: `NAME.kos` and the same work in
`NAME.py`. Each engine runs it, and every engine's number is compared with
CPython's before it is reported, so a program that quietly does nothing
cannot look fast.

Three timings are reported, because they answer three different questions:

    check    parse and check the file alone: what an editor pays per keystroke
    run      the whole command, engine startup included: what a user pays
    work     run minus check of the same file: what the interpreter costs

Startup on a shared machine is 1.5-3.5 s and noisy, so `work` is the number
to compare engines with; `run` is the number to care about as a user. The
fastest of N runs is used, which is the standard way to read a microbenchmark
on a machine that is doing other things too.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PROGRAMS = HERE / "programs"
NATIVE = Path(
    os.environ.get("KOSIKA_NATIVE", str(Path.home() / ".kosika" / "bin" / "kosika-native.exe"))
)
# A benchmark measures the interpreter, not the budget: these programs call
# functions tens of thousands of times on purpose.
CALL_BUDGET = "1000000"


def once(command: list[str], timeout: int = 900) -> tuple[float, subprocess.CompletedProcess]:
    began = time.perf_counter()
    done = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
    return (time.perf_counter() - began) * 1000.0, done


def best_ms(command: list[str], runs: int) -> tuple[float, subprocess.CompletedProcess]:
    """The fastest of N runs, which is how a noisy machine is read."""
    times = []
    done = None
    for _ in range(max(1, runs)):
        ms, done = once(command)
        times.append(ms)
    return min(times), done


def number_in(text: str) -> int | None:
    """The number a run printed: Kosika prints a record, CPython a bare int."""
    found = re.search(r"['\"]n['\"]:\s*(-?\d+)", text)
    if found:
        return int(found.group(1))
    last = text.strip().splitlines()[-1] if text.strip() else ""
    found = re.search(r"(-?\d+)", last)
    return int(found.group(1)) if found else None


def floor_ms() -> dict[str, float]:
    """What it costs to start each engine and do nothing at all."""
    out: dict[str, float] = {}
    out["cpython"], _ = best_ms([sys.executable, "-c", "pass"], 3)
    with tempfile.TemporaryDirectory() as tmp:
        empty = Path(tmp) / "empty.kos"
        empty.write_text(
            "record Out { n: Number }\n\n"
            "fn out_of(n: Number) -> Out {\n  return {n: n}\n}\n\n"
            "workflow main() -> Out {\n  done = out_of(n: 1)\n}\n",
            encoding="utf-8",
        )
        out["kosika_check"], _ = best_ms([sys.executable, "-m", "kosika.cli", "check", str(empty)], 3)
        if NATIVE.exists():
            out["native_check"], _ = best_ms([str(NATIVE), "check", str(empty)], 3)
    return out


def health() -> dict[str, int]:
    def kos_files(folder: Path) -> int:
        return len(list(folder.glob("*.kos"))) if folder.is_dir() else 0

    tests = sum(
        path.read_text(encoding="utf-8", errors="replace").count("def test_")
        for path in (ROOT / "tests").glob("*.py")
    )
    agents = list((ROOT / "examples" / "agents").glob("*/main.kos"))
    texts = {path: path.read_text(encoding="utf-8", errors="replace") for path in agents}
    return {
        "conformance_cases": kos_files(ROOT / "conformance" / "cases"),
        "conformance_failing": kos_files(ROOT / "conformance" / "failing"),
        "conformance_refused": kos_files(ROOT / "conformance" / "refused"),
        "python_test_defs": tests,
        "agent_programs": len(agents),
        "agents_defining_kind_of": sum("fn kind_of(" in text for text in texts.values()),
        "agents_importing_a_module": sum('import "' in text for text in texts.values()),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Time both Kosika engines against CPython.")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--only", default="", help="run only programs whose name contains this")
    args = parser.parse_args(argv)

    base = floor_ms()
    programs = sorted(PROGRAMS.glob("*.kos"))
    if args.only:
        programs = [path for path in programs if args.only in path.name]
    if not programs:
        print("no programs in", PROGRAMS)
        return 1

    rows: list[dict] = []
    problems: list[str] = []

    for program in programs:
        name = program.stem
        twin = program.with_suffix(".py")
        row: dict = {"program": name}
        with tempfile.TemporaryDirectory() as tmp:
            trace = str(Path(tmp) / "trace.jsonl")

            if twin.exists():
                row["cpython"], ran = best_ms([sys.executable, str(twin)], args.runs)
                row["expected"] = number_in(ran.stdout)
                if row["expected"] is None:
                    problems.append(f"{name}: the Python twin printed no number")

            row["check_python"], ran = best_ms(
                [sys.executable, "-m", "kosika.cli", "check", str(program)], args.runs
            )
            if ran.returncode != 0:
                problems.append(f"{name}: reference check failed: {(ran.stdout + ran.stderr).strip()[:300]}")

            row["run_python"], ran = best_ms(
                [
                    sys.executable, "-m", "kosika.cli", "run", str(program),
                    "--trace", trace, "--max-function-calls", CALL_BUDGET,
                ],
                args.runs,
            )
            row["python_says"] = number_in(ran.stdout)
            if ran.returncode != 0:
                problems.append(f"{name}: reference run failed: {(ran.stdout + ran.stderr).strip()[:300]}")

            if NATIVE.exists():
                row["check_go"], ran = best_ms([str(NATIVE), "check", str(program)], args.runs)
                if ran.returncode != 0:
                    problems.append(f"{name}: native check failed: {(ran.stdout + ran.stderr).strip()[:300]}")
                row["run_go"], ran = best_ms(
                    [
                        str(NATIVE), "run", str(program),
                        "--trace", trace, "--max-function-calls", CALL_BUDGET,
                    ],
                    args.runs,
                )
                row["go_says"] = number_in(ran.stdout)
                if ran.returncode != 0:
                    problems.append(f"{name}: native run failed: {(ran.stdout + ran.stderr).strip()[:300]}")

        for engine in ("python_says", "go_says"):
            if row.get(engine) is not None and row.get("expected") is not None:
                if row[engine] != row["expected"]:
                    problems.append(
                        f"{name}: {engine} gave {row[engine]}, the Python twin gave {row['expected']}"
                    )

        # The interpreter's own cost: the same file run minus its check.
        if isinstance(row.get("run_python"), (int, float)) and isinstance(row.get("check_python"), (int, float)):
            row["work_python"] = max(row["run_python"] - row["check_python"], 0.0)
        if isinstance(row.get("run_go"), (int, float)) and isinstance(row.get("check_go"), (int, float)):
            row["work_go"] = max(row["run_go"] - row["check_go"], 0.0)
        if isinstance(row.get("cpython"), (int, float)):
            row["work_cpython"] = max(row["cpython"] - base["cpython"], 0.0)
        rows.append(row)

    def cell(value: float | None) -> str:
        return f"{value:8.0f}" if isinstance(value, (int, float)) else "       -"

    def work_cell(value: float | None) -> str:
        """Work the run did not show: on a busy machine a check can be slower
        than the run that follows it, which means the noise was the work."""
        if not isinstance(value, (int, float)):
            return "       -"
        return "   noise" if value <= 0 else f"{value:8.0f}"

    print()
    print("Kosika language scoreboard")
    print("=" * 92)
    print(
        f"floor: cpython {base['cpython']:.0f} ms · kosika check {base['kosika_check']:.0f} ms"
        + (
            f" · native check {base['native_check']:.0f} ms"
            if "native_check" in base
            else " · native absent"
        )
    )
    print()
    header = (
        f"{'program':20}{'chk py':>8}{'run py':>8}{'chk go':>8}{'run go':>8}"
        f"{'work py':>9}{'work go':>9}{'cpython':>9}"
    )
    print(header)
    print("-" * len(header))
    for row in rows:
        print(
            f"{row['program']:20}"
            f"{cell(row.get('check_python'))}{cell(row.get('run_python'))}"
            f"{cell(row.get('check_go'))}{cell(row.get('run_go'))}"
            f"{work_cell(row.get('work_python'))}{work_cell(row.get('work_go'))}"
            f"{work_cell(row.get('work_cpython'))}"
        )
    print("-" * len(header))

    vs_go = [row["work_python"] / row["work_go"] for row in rows
             if row.get("work_go", 0) > 1 and row.get("work_python", 0) > 1]
    vs_cp = [row["work_python"] / row["work_cpython"] for row in rows
             if row.get("work_cpython", 0) > 1 and row.get("work_python", 0) > 1]
    print()
    if vs_go:
        print(
            f"work only — reference vs native: {statistics.median(vs_go):.1f}x slower "
            f"(median of {len(vs_go)}, range {min(vs_go):.1f}-{max(vs_go):.1f}x)"
        )
    if vs_cp:
        print(
            f"work only — reference vs CPython: {statistics.median(vs_cp):.1f}x slower "
            f"(median of {len(vs_cp)}, range {min(vs_cp):.1f}-{max(vs_cp):.1f}x)"
        )

    counts = health()
    print()
    print("language health")
    print("-" * 92)
    print(
        f"conformance: {counts['conformance_cases']} passing, {counts['conformance_failing']} failing, "
        f"{counts['conformance_refused']} refused"
    )
    print(f"python tests: {counts['python_test_defs']} def test_")
    print(
        f"agents: {counts['agent_programs']} programs, "
        f"{counts['agents_importing_a_module']} import another module, "
        f"{counts['agents_defining_kind_of']} define kind_of themselves"
    )

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(
                {"when": time.strftime("%Y-%m-%dT%H:%M:%S"), "floor_ms": base, "rows": rows, "health": counts},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"\nwrote {args.json_out}")

    if problems:
        print()
        print("problems")
        print("-" * 92)
        for problem in problems:
            print(" -", problem)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
