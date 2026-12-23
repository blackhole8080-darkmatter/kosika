"""Exam for the service officer (examples/officer/main.kos).

    python benchmarks/officer/run.py plan                      no model
    python benchmarks/officer/run.py teach --model M --model-url URL
    python benchmarks/officer/run.py ask   --model M --model-url URL

plan    Goals the officer has no recipe for, made from a fixed seed: what is
        known and what is wanted are drawn at random, some logs are broken,
        and some goals cannot be reached. Every answer is marked against the
        answer key below, written separately in Python.
teach   Each of the eight lessons once, with a real model as teacher and an
        empty memory; then a fresh question for every lesson with no model at
        all, to see what the officer can do by itself afterwards.
ask     The first of the same goals put straight to a model in words, with
        every rule the officer has, for comparison.

Uses the Go engine when --engine names one, else the Python reference.
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OFFICER = ROOT / "examples" / "officer" / "main.kos"

#: The answer key: what each number is worked out from, and how.
RULES = {
    "daily_requests": (("users", "visits", "pages"), lambda u, v, p: u * v * p),
    "average_rps": (("daily_requests",), lambda d: d / 86400),
    "servers": (("peak_rps", "server_rps"), lambda p, s: max(1, -(-p // s))),
    "server_bill": (("servers", "server_price"), lambda s, p: s * p),
    "monthly_gb": (("daily_requests", "page_kb"), lambda d, k: d * k * 30 / 1e6),
    "traffic_bill": (("monthly_gb", "gb_price"), lambda g, p: g * p),
    "total_bill": (("server_bill", "traffic_bill"), lambda a, b: a + b),
}
LESSONS = {
    "in_flight": (("peak_rps", "latency_ms"), lambda r, m: r * m / 1000),
    "origin_rps": (("peak_rps", "hit_rate"), lambda r, h: r * (100 - h) / 100),
    "downtime_minutes": (("uptime",), lambda u: 43200 * (100 - u) / 100),
    "chain_uptime": (("uptime", "database_uptime"), lambda a, b: a * b / 100),
    "failures_allowed": (
        ("daily_requests", "uptime"),
        lambda d, u: d * (100 - u) / 100,
    ),
    "stored_gb": (
        ("data_gb", "copies", "spare"),
        lambda d, c, s: d * c * (100 + s) / 100,
    ),
    "copy_seconds": (("data_gb", "link_mbps"), lambda d, m: d * 8000 / m),
    "compressed_bill": (("monthly_gb", "gb_price", "ratio"), lambda g, p, r: g * p / r),
}
GIVEN = {
    "users": (1000, 90000, 1000),
    "visits": (1, 6, 1),
    "pages": (2, 20, 1),
    "peak_factor": (2, 9, 1),
    "server_rps": (20, 200, 10),
    "server_price": (5, 60, 1),
    "page_kb": (50, 900, 50),
    "gb_price": (1, 9, 1),
    "latency_ms": (20, 900, 20),
    "hit_rate": (5, 95, 5),
    "uptime": (90, 99, 1),
    "database_uptime": (90, 99, 1),
    "data_gb": (5, 500, 5),
    "copies": (2, 5, 1),
    "spare": (10, 60, 10),
    "link_mbps": (100, 2000, 100),
    "ratio": (2, 6, 1),
}


def key(known: dict, log_peak: float | None, rules: dict) -> dict:
    """Every number that can be had from what is known."""

    have = dict(known)
    # A measured peak is used before an estimate.
    if log_peak is not None and "peak_rps" not in have:
        have["peak_rps"] = log_peak
    changed = True
    while changed:
        changed = False
        for name, (needs, rule) in rules.items():
            if name not in have and all(need in have for need in needs):
                have[name] = rule(*(have[need] for need in needs))
                changed = True
        if "peak_rps" not in have and {"average_rps", "peak_factor"} <= set(have):
            have["peak_rps"] = have["average_rps"] * have["peak_factor"]
            changed = True
    return have


def goals(count: int, seed: int) -> list[dict]:
    dice = random.Random(seed)
    made = []
    base = [name for name in list(GIVEN)[:8]]
    for _ in range(count):
        known = {
            name: dice.randrange(low, high + 1, step)
            for name, (low, high, step) in GIVEN.items()
            if name in base and dice.random() < 0.85
        }
        if dice.random() < 0.25:
            known["daily_requests"] = dice.randrange(10000, 900000, 10000)
        kind = dice.choice(["none", "none", "good", "broken"])
        peak = dice.randrange(30, 900) if kind == "good" else None
        log = {
            "none": "",
            "good": f"12:00:01 {(peak or 0) // 2} requests\n12:00:02 {peak} requests",
            "broken": "12:00:01 the disk was full, nothing was counted",
        }[kind]
        want = dice.sample(list(RULES), dice.choice([1, 1, 2]))
        want = [name for name in want if name not in known] or ["total_bill"]
        made.append({"known": known, "want": want, "log": log, "peak": peak})
    return made


def officer(args, goal: dict, memory: str, *extra: str) -> dict:
    ask = {
        "ask": {
            "known": [{"name": n, "value": v} for n, v in goal["known"].items()],
            "want": goal["want"],
            "log": goal.get("log", ""),
        }
    }
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "ask.json"
        source.write_text(json.dumps(ask), encoding="utf-8")
        engine = args.engine or [sys.executable, "-m", "kosika.cli"]
        command = [*([engine] if isinstance(engine, str) else engine), "run"]
        command += [str(OFFICER), "--input", str(source), "--memory", memory]
        command += ["--trace", str(Path(folder) / "trace.jsonl"), *extra]
        ran = subprocess.run(command, capture_output=True, text=True, cwd=ROOT)
        for line in ran.stdout.splitlines():
            if line.startswith("{'state'") or line.startswith("{'answers'"):
                report = ast.literal_eval(line)
                trace = (Path(folder) / "trace.jsonl").read_text(encoding="utf-8")
                report["refused"] = re.findall(
                    r"checked and refused: ([^\"]*?)\"", trace
                )[:1]
                return report
        raise SystemExit(ran.stdout + ran.stderr)


def close(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-6 * max(1, abs(a), abs(b))


def right(report: dict, goal: dict, rules: dict) -> bool:
    """Every number that can be had is given and right; nothing else is given."""

    have = key(goal["known"], goal.get("peak"), rules)
    due = {name: have[name] for name in goal["want"] if name in have}
    got = {item["name"]: item["value"] for item in report["answers"]}
    done = report["state"] == "done"
    return (
        set(got) == set(due)
        and all(close(got[name], due[name]) for name in due)
        and done == (len(due) == len(goal["want"]))
    )


def plan(args) -> None:
    asked = goals(args.count, args.seed)
    passed = whole = part = rerouted = 0
    routes = set()
    with tempfile.TemporaryDirectory() as memory:
        for goal in asked:
            report = officer(args, goal, memory)
            good = right(report, goal, RULES)
            passed += good
            whole += report["state"] == "done"
            part += report["state"] in ("partly done", "stuck")
            rerouted += "failed." in report["did"] and bool(report["answers"])
            routes.add(tuple(re.findall(r"\d+\. (\w+):", report["did"])))
            if not good:
                print("WRONG", json.dumps(goal), json.dumps(report))
    print(
        f"{passed} of {len(asked)} goals right, with no model: {whole} reached, "
        f"{part} could not be (all of it) and said what was missing. "
        f"{len(routes)} different plans; {rerouted} went another way after a "
        "skill failed."
    )


def teach(args) -> None:
    dice = random.Random(args.seed)
    live = (
        "--workflow",
        "study",
        "--model",
        args.model,
        "--model-url",
        args.model_url,
        "--model-timeout",
        "300",
    )

    def fresh(name: str) -> dict:
        needs = LESSONS[name][0]
        known = {}
        for need in needs:
            low, high, step = GIVEN.get(need, (100, 900, 50))
            known[need] = dice.randrange(low, high + 1, step)
        return {"known": known, "want": [name]}

    with tempfile.TemporaryDirectory() as memory:
        kept = []
        for name in args.lessons or LESSONS:
            started = time.time()
            report = officer(args, fresh(name), memory, *live)
            learned = report["lessons"] == 1
            kept += [name] if learned else []
            why = "" if learned else " ".join(report["refused"])
            print(
                f"{'learned' if learned else 'refused'}  {name:18} "
                f"{time.time() - started:5.0f} s  {why}",
                flush=True,
            )
        alone = 0
        for name in kept:
            goal = fresh(name)
            report = officer(args, goal, memory)
            alone += right(report, goal, LESSONS)
        print(
            f"{len(kept)} of {len(args.lessons or LESSONS)} skills learned and "
            f"proved. Afterwards, with no model: {alone} of {len(kept)} new "
            "questions right."
        )


def ask(args) -> None:
    said = """daily_requests = users * visits * pages
average_rps = daily_requests / 86400
peak_rps = the highest number in the log when it has one, else average_rps * peak_factor
servers = peak_rps / server_rps, rounded up, at least 1
server_bill = servers * server_price
monthly_gb = daily_requests * page_kb * 30 / 1000000
traffic_bill = monthly_gb * gb_price
total_bill = server_bill + traffic_bill"""
    passed = 0
    asked = goals(args.count, args.seed)
    for goal in asked:
        text = (
            f"Rules:\n{said}\n\nKnown: {json.dumps(goal['known'])}\n"
            f"Log: {goal['log'] or 'none'}\nWanted: {', '.join(goal['want'])}\n\n"
            "Work it out step by step. Then end with one line of JSON: an "
            "object with each wanted name and its number, or null when it "
            "cannot be worked out from what is known."
        )
        body = {
            "model": args.model,
            "temperature": 0,
            "max_tokens": 900,
            "messages": [{"role": "user", "content": text}],
        }
        request = urllib.request.Request(
            args.model_url.rstrip("/") + "/chat/completions",
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=600) as answer:
            words = json.load(answer)["choices"][0]["message"]["content"]
        got = {}
        for found in re.findall(r"\{[^{}]*\}", words):
            try:
                got = json.loads(found)
            except ValueError:
                continue
        have = key(goal["known"], goal["peak"], RULES)
        # Lenient: within one percent is right.
        good = all(
            (got.get(name) is None and name in got)
            if name not in have
            else isinstance(got.get(name), (int, float))
            and abs(got[name] - have[name]) <= 0.01 * max(1, abs(have[name]))
            for name in goal["want"]
        )
        passed += good
        print("right" if good else "wrong", goal["want"], got, flush=True)
    print(f"{passed} of {len(asked)} goals right, asked of {args.model} in words.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("part", choices=["plan", "teach", "ask"])
    parser.add_argument("--engine", help="Path of the Go engine.")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=20261223)
    parser.add_argument("--model")
    parser.add_argument("--model-url")
    parser.add_argument("--lessons", nargs="*", help="Only these lessons.")
    args = parser.parse_args()
    if args.part != "plan" and not (args.model and args.model_url):
        parser.error("this part needs --model and --model-url")
    {"plan": plan, "teach": teach, "ask": ask}[args.part](args)


if __name__ == "__main__":
    main()
