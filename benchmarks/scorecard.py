"""One scorecard for Kosika on one free model: is the engine getting better?

    python benchmarks/scorecard.py run MODEL [--label NAME] [--suites builder,fresh,kosi]
                                   [--url http://127.0.0.1:11434] [--quick]
    python benchmarks/scorecard.py show [LABEL ...]
    python benchmarks/scorecard.py compare BEFORE AFTER

Three suites that already exist, run the same way every time, so a change to
the engine gets a fair before and after:

  builder  `kosika spec-eval`: 40 specs, Kosika judges each program (checker,
           structure, an exact fixture run). Up to 2 attempts.
  fresh    scoreboard.py --set fresh --library: tasks 21 to 30, written on
           Dec 8 and never tuned on. One run per task; the best mode counts.
  kosi     benchmarks/kosi/run.py: Kosi, the companion, turn by turn, checked
           by plain word rules.

For each suite it keeps what passed, how long it took, and (where the suite
can tell) how many tokens the model read and wrote. Reading is most of the
work for a small model on a laptop CPU, so it is measured on its own.

The model is reached through Ollama on this computer (--url). Results go to
benchmarks/scorecard/results/LABEL.json; nothing is sent anywhere else.
A suite that fails to run is recorded as not run, with the reason, never as 0.
--focus gives builder the short prompt (spec-eval --focus) so the same model
can be compared on the whole guide and on the focused one.
--mend lets Kosika fix the shape mistakes small models make (kosika.shape_fix)
before a program is judged; mended passes are counted on their own.
--quick runs a small slice of each suite (5 specs, fresh tasks 21-25, 1 Kosi
conversation) to check the set-up before a long run.

Set-up the suites need: fresh needs trial-agents.md next to scoreboard.py and
`python scoreboard.py library build` once; kosi needs the kosika-agents folder
(--agents, or the one Studio is set to).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = Path(__file__).resolve().parent / "scorecard" / "results"
SUITES = ("builder", "fresh", "kosi")


def _run(cmd: list[str], env: dict[str, str] | None = None) -> tuple[int, str, float]:
    started = time.time()
    proc = subprocess.run(
        cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout + proc.stderr)[-2000:], time.time() - started


def builder(
    model: str, url: str, quick: bool, focus: bool = False, mend: bool = False
) -> dict:
    out = Path(tempfile.mkdtemp(prefix="scorecard-")) / "builder.json"
    cmd = [
        sys.executable, "-m", "kosika.cli", "spec-eval", "--solver", "model",
        "--protocol", "ollama", "--base-url", url, "--model", model,
        "--output", str(out),
    ]
    if quick:
        cmd += ["--limit", "5"]
    if focus:
        cmd += ["--focus"]
    if mend:
        cmd += ["--mend"]
    code, tail, seconds = _run(cmd)
    if not out.exists():
        return {"ran": False, "why": tail.strip().splitlines()[-1:] or ["no output"]}
    data = json.loads(out.read_text("utf-8"))
    usage = data.get("usage", {})
    attempts = max(1, int(usage.get("attempts", 0) or 0))
    return {
        "ran": True,
        "passed": data["passed"],
        "tasks": data["tasks"],
        "first_try": data["passed_first_try"],
        "mended": data.get("passed_mended", 0),
        "seconds": round(seconds, 1),
        "attempts": attempts,
        "read_tokens": usage.get("prompt_tokens", 0),
        "written_tokens": usage.get("completion_tokens", 0),
        "read_per_attempt": round(usage.get("prompt_tokens", 0) / attempts),
        "seconds_per_attempt": round(seconds / attempts, 1),
        "levels": data.get("levels", {}),
        "top_failures": dict(
            sorted(data.get("failure_codes", {}).items(), key=lambda kv: -kv[1])[:5]
        ),
    }


def fresh(model: str, label: str, quick: bool) -> dict:
    rows_file = ROOT / "scoreboard-results.jsonl"
    tag = "scorecard-" + label
    cmd = [
        sys.executable, "scoreboard.py", model, "--set", "fresh", "--library",
        "--runs", "1", "--label", tag,
    ]
    if quick:
        cmd += ["--tasks", "1-5"]
    code, tail, seconds = _run(cmd)
    rows = []
    if rows_file.exists():
        for line in rows_file.read_text("utf-8").splitlines():
            row = json.loads(line) if line.strip() else {}
            if row.get("label") == tag and row.get("model") == model:
                rows.append(row)
    if not rows:
        return {"ran": False, "why": tail.strip().splitlines()[-1:] or ["no rows"]}
    modes = ("bare", "notes", "skeleton", "repair", "library", "libskel", "libfix")
    by_mode = {m: sum(int(r.get(m, 0)) for r in rows) for m in modes if m in rows[0]}
    best = sum(1 for r in rows if any(int(r.get(m, 0)) for m in by_mode))
    return {
        "ran": True,
        "tasks": len(rows),
        "passed": best,
        "by_mode": by_mode,
        "seconds": round(seconds, 1),
    }


def kosi(model: str, url: str, quick: bool, agents: str = "") -> dict:
    out = Path(tempfile.mkdtemp(prefix="scorecard-")) / "kosi.json"
    env = dict(os.environ)
    if agents:
        env["KOSIKA_AGENTS_HOME"] = agents
    env["KOSIKA_DESIGNS_MODEL"] = model
    env["KOSIKA_DESIGNS_MODEL_URL"] = url.rstrip("/") + "/v1"
    cmd = [sys.executable, "benchmarks/kosi/run.py", "--out", str(out)]
    if quick:
        first = _first_conversation()
        if first:
            cmd += ["--only", first]
    code, tail, seconds = _run(cmd, env)
    if not out.exists():
        return {"ran": False, "why": tail.strip().splitlines()[-1:] or ["no output"]}
    rows = json.loads(out.read_text("utf-8"))
    missing = [r for r in rows if "is not in this copy of Kosika" in " ".join(r["wrong"])]
    if rows and len(missing) == len(rows):
        return {"ran": False, "why": ["Kosi was not found: pass --agents with the kosika-agents folder"]}
    failed_runs = sum(1 for r in rows if any("run failed" in w for w in r["wrong"]))
    return {
        "ran": True,
        "tasks": len(rows),
        "passed": sum(1 for r in rows if r["passed"]),
        "runs_failed": failed_runs,
        "seconds": round(seconds, 1),
    }


def _first_conversation() -> str:
    sys.path.insert(0, str(ROOT / "benchmarks" / "kosi"))
    try:
        import run as kosi_run  # noqa: PLC0415

        return kosi_run.CONVERSATIONS[0][0]
    except Exception:  # noqa: BLE001 - only used to pick a slice
        return ""


def cmd_run(args: argparse.Namespace) -> int:
    label = args.label or datetime.date.today().isoformat()
    suites = [s for s in args.suites.split(",") if s]
    unknown = [s for s in suites if s not in SUITES]
    if unknown:
        sys.exit("unknown suite: " + ", ".join(unknown))
    card = {
        "schema": "kosika.scorecard/v1",
        "label": label,
        "model": args.model,
        "quick": args.quick,
        "focus": args.focus,
        "mend": args.mend,
        "when": datetime.datetime.now().isoformat(timespec="seconds"),
        "commit": _commit(),
        "suites": {},
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{label}.json"
    for name in suites:
        print(f"{name}: running on {args.model} ...", flush=True)
        if name == "builder":
            result = builder(args.model, args.url, args.quick, args.focus, args.mend)
        elif name == "fresh":
            result = fresh(args.model, label, args.quick)
        else:
            result = kosi(args.model, args.url, args.quick, args.agents)
        card["suites"][name] = result
        path.write_text(json.dumps(card, indent=1), encoding="utf-8")
        print("  " + line(name, result), flush=True)
    print(f"\nsaved {path.relative_to(ROOT)}")
    return 0


def _commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
            text=True, check=True,
        ).stdout.strip()
    except Exception:  # noqa: BLE001 - not a git checkout
        return ""


def line(name: str, r: dict) -> str:
    if not r.get("ran"):
        return f"{name:8} not run: {' '.join(r.get('why', []))}"
    text = f"{name:8} {r['passed']}/{r['tasks']} passed in {r['seconds']} s"
    if name == "builder":
        text += (
            f", {r['first_try']} first try, {r.get('mended', 0)} mended by Kosika; "
            f"{r['seconds_per_attempt']} s and "
            f"{r['read_per_attempt']} tokens read per attempt"
        )
    if name == "fresh":
        text += " (best mode); " + ", ".join(f"{k} {v}" for k, v in r["by_mode"].items())
    if name == "kosi" and r.get("runs_failed"):
        text += f"; {r['runs_failed']} turns failed to run"
    return text


def load(label: str) -> dict:
    path = RESULTS / f"{label}.json"
    if not path.exists():
        sys.exit(f"no scorecard named {label} in {RESULTS.relative_to(ROOT)}")
    return json.loads(path.read_text("utf-8"))


def cmd_show(args: argparse.Namespace) -> int:
    labels = args.labels or sorted(p.stem for p in RESULTS.glob("*.json"))
    for label in labels:
        card = load(label)
        quick = " (quick)" if card.get("quick") else ""
        print(f"{label}{quick}: {card['model']} at {card.get('commit') or '?'}")
        for name, r in card["suites"].items():
            print("  " + line(name, r))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    before, after = load(args.before), load(args.after)
    if before["model"] != after["model"]:
        print(f"note: different models ({before['model']} vs {after['model']})")
    if before.get("quick") != after.get("quick"):
        print("note: one run was --quick, so the task counts differ")
    for name in SUITES:
        b, a = before["suites"].get(name), after["suites"].get(name)
        if not (b and a and b.get("ran") and a.get("ran")):
            continue
        parts = [f"passed {b['passed']}/{b['tasks']} -> {a['passed']}/{a['tasks']}"]
        parts.append(f"time {b['seconds']} -> {a['seconds']} s")
        if name == "builder":
            parts.append(
                f"read per attempt {b['read_per_attempt']} -> {a['read_per_attempt']} tokens"
            )
        print(f"{name:8} " + "; ".join(parts))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("model")
    run.add_argument("--label", default="")
    run.add_argument("--suites", default=",".join(SUITES))
    run.add_argument("--url", default="http://127.0.0.1:11434")
    run.add_argument("--quick", action="store_true")
    run.add_argument(
        "--focus", action="store_true",
        help="builder shows only the guide parts each spec needs (spec-eval --focus)",
    )
    run.add_argument(
        "--mend", action="store_true",
        help="builder lets Kosika mend shape mistakes before judging (spec-eval --mend)",
    )
    run.add_argument(
        "--agents", default="",
        help="the kosika-agents folder, where Kosi lives (else Studio's setting)",
    )
    run.set_defaults(func=cmd_run)
    show = sub.add_parser("show")
    show.add_argument("labels", nargs="*")
    show.set_defaults(func=cmd_show)
    compare = sub.add_parser("compare")
    compare.add_argument("before")
    compare.add_argument("after")
    compare.set_defaults(func=cmd_compare)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
