"""Independent truth-table oracle for the bounded Logic tutorial."""
from itertools import product
from pathlib import Path
from random import Random

from kosika.modules import load_program
from kosika.runtime import run


ROOT = Path(__file__).resolve().parents[1] / "examples" / "brain_v2.kos"


def test_small_held_out_problems_agree_with_independent_truth_table():
    rng = Random(284)
    program = load_program(ROOT)
    states = set()
    for n in range(1, 6):
        literals = list(range(1, n + 1)) + list(range(-n, 0))
        for index in range(12):
            cnf = [[rng.choice(literals) for _ in range(rng.randint(1, 4))]
                   for _ in range(rng.randint(1, 10))]
            allowed = [list(bits) for bits in product((False, True), repeat=n)
                       if all(any(bits[abs(lit) - 1] == (lit > 0) for lit in row) for row in cnf)]
            answer = run(program, "use_logic", None, inputs={"a": {"id": "kosika.brain.logic/v1",
                "problem": {"variables": n, "clauses": [{"any_of": row} for row in cnf]}}})
            got = answer["outcome"]
            assert answer["source"] == "computed", (n, index)
            states.add(got["state"])
            if allowed:
                assert got["state"] == "satisfied" and got["assignment"] in allowed, (n, index)
                assert 1 <= got["tried"] <= 2 ** n
            else:
                assert got["state"] == "contradiction" and got["tried"] == 2 ** n, (n, index)
                assert not got["assignment"]
    assert states == {"satisfied", "contradiction"}
