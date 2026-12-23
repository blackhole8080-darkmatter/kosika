"""Independent oracle: enumerate exact fractions and evaluate both original sides."""
from fractions import Fraction
from itertools import product
from math import gcd
from pathlib import Path
from random import Random

from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1] / "examples" / "brain_v2.kos"


def _answer(engine, coefficients):
    return run(engine, "use_maths", None, inputs={"a": {
        "id": "kosika.brain.maths/v1", "equation": dict(zip("abcd", coefficients))}})["outcome"]


def test_exact_fraction_enumeration_agrees_on_80_held_out_equations():
    rng = Random(392)
    engine = load_program(ROOT)
    # With slopes from -5 to 5 and constants from -12 to 12, any unique
    # root has reduced |numerator| <= 24 and denominator <= 10. Search that
    # complete grid, without solving by transposing the terms.
    grid = {Fraction(n, d) for n, d in product(range(-24, 25), range(1, 11))}
    cases = [(2, 3, 2, 3), (-2, 3, -2, 4), (1, -12, 0, 12), (-5, 12, 5, -12)]
    cases += [(rng.randint(-5, 5), rng.randint(-12, 12),
               rng.randint(-5, 5), rng.randint(-12, 12)) for _ in range(76)]
    states = set()
    for a, b, c, d in cases:
        matches = {x for x in grid if a*x + b == c*x + d}
        out = _answer(engine, [a, b, c, d])
        expected = "all_values" if matches == grid else "solved" if matches else "no_solution"
        states.add(expected)
        assert out["state"] == expected, (a, b, c, d)
        root = out["solution"]
        if not matches or matches == grid:
            assert root is None
            continue
        n, den = root["numerator"], root["denominator"]
        assert len(matches) == 1 and Fraction(n, den) in matches
        assert den > 0 and gcd(n, den) == 1
        assert root["left_scaled"] == (a * Fraction(n, den) + b) * den
        assert root["right_scaled"] == (c * Fraction(n, den) + d) * den
    assert states == {"all_values", "solved", "no_solution"}


def test_large_bounded_fraction_and_invalid_coefficients_do_not_round_or_guess():
    engine = load_program(ROOT)
    result = _answer(engine, [10000, -9998, -9999, 10000])
    root = result["solution"]
    assert Fraction(root["numerator"], root["denominator"]) == Fraction(19998, 19999)
    assert root["left_scaled"] == root["right_scaled"]
    for coefficients in ([2.5, 0, 0, 5], [2, -10001, 0, 5]):
        out = _answer(engine, coefficients)
        assert out["state"] == "invalid_input" and out["solution"] is None
