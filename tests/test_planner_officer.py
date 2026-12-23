"""std/planner.kos against an exhaustive search, and the officer's exam."""

import importlib.util
import random
import subprocess
import sys
from itertools import combinations
from pathlib import Path

from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1]

BATCH = """import "std/planner.kos"
record Case { have: Text[] want: Text[] skills: PlanSkill[] }
record Batch { cases: Case[] }
record Found { route: PlanRoute problem: Text }
record Routes { found: Found[] }
fn route_of(c: Case) -> Found {
  let route = plan_find(c.have, c.want, c.skills, [])
  return {route: route, problem: plan_problem(c.have, c.want, c.skills, route.steps)}
}
fn routes_of(batch: Batch) -> Routes { return {found: for c in batch.cases { route_of(c) }} }
workflow main(batch: Batch) -> Routes { out = routes_of(batch) }
"""


def reached(have, skills):
    known = set(have)
    while True:
        more = {
            fact
            for skill in skills
            if set(skill["needs"]) <= known
            for fact in skill["gives"]
        }
        if more <= known:
            return known
        known |= more


def cheapest(case):
    """The least any set of skills costs that gets there; None when none does."""

    best = None
    for size in range(len(case["skills"]) + 1):
        for some in combinations(case["skills"], size):
            if set(case["want"]) <= reached(case["have"], some):
                cost = sum(skill["cost"] for skill in some)
                best = cost if best is None else min(best, cost)
    return best


def test_a_plan_is_found_exactly_when_there_is_one(tmp_path):
    dice = random.Random(7)
    facts = list("abcdefg")
    cases = [
        {
            "have": dice.sample(facts, dice.randint(0, 2)),
            "want": dice.sample(facts, dice.randint(1, 2)),
            "skills": [
                {
                    "name": f"s{n}",
                    "needs": dice.sample(facts, dice.randint(0, 2)),
                    "gives": dice.sample(facts, dice.randint(1, 2)),
                    "cost": dice.randint(1, 5),
                }
                for n in range(dice.randint(1, 7))
            ],
        }
        for _ in range(300)
    ]
    source = tmp_path / "batch.kos"
    source.write_text(BATCH, encoding="utf-8")
    program = load_program(source)
    found = [
        item
        for at in range(0, len(cases), 100)
        for item in run(
            program, "main", None, inputs={"batch": {"cases": cases[at : at + 100]}}
        )["found"]
    ]
    ways = best = 0
    for case, got in zip(cases, found, strict=True):
        least = cheapest(case)
        assert got["route"]["found"] == (least is not None), case
        if least is None:
            # What is named as missing is truly out of reach.
            known = reached(case["have"], case["skills"])
            assert got["route"]["missing"]
            assert not set(got["route"]["missing"]) & known, case
            continue
        ways += 1
        assert got["problem"] == "", case
        assert got["route"]["cost"] >= least
        best += got["route"]["cost"] == least
        # Nothing in the plan could be left out.
        used = [s for s in case["skills"] if s["name"] in got["route"]["steps"]]
        for skill in used:
            rest = [other for other in used if other is not skill]
            assert not set(case["want"]) <= reached(case["have"], rest), case
    assert ways > 50
    # Usually the cheapest, not always; the module says so.
    assert best >= 0.9 * ways, (best, ways)


def test_the_officer_passes_its_exam_with_no_model():
    exam = ROOT / "benchmarks" / "officer" / "run.py"
    ran = subprocess.run(
        [sys.executable, str(exam), "plan", "--count", "12"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert "12 of 12 goals right" in ran.stdout, ran.stdout + ran.stderr


def test_the_exam_marks_a_wrong_answer_wrong():
    path = ROOT / "benchmarks" / "officer" / "run.py"
    spec = importlib.util.spec_from_file_location("officer_exam", path)
    exam = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exam)
    goal = {"known": {"daily_requests": 1000, "page_kb": 100}, "want": ["monthly_gb"]}
    good = {"state": "done", "answers": [{"name": "monthly_gb", "value": 3}]}
    bad = {"state": "done", "answers": [{"name": "monthly_gb", "value": 3.1}]}
    none = {"state": "stuck", "answers": []}
    assert exam.right(good, goal, exam.RULES)
    assert not exam.right(bad, goal, exam.RULES)
    assert not exam.right(none, goal, exam.RULES)
