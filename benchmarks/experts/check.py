"""How much of the standard library the experts can write, and prove.

    python benchmarks/experts/check.py --count 300 --seed 77

Draws functions of `kosika/std` at random, translates each with everything it
calls, and runs original and translation on the same inputs. The outcomes:

same        every answer was the same
different   at least one was not, so the translation was refused
unsure      Kosika itself answers too few made-up inputs to tell
uncovered   it uses something the experts cannot write yet
"""

from __future__ import annotations

import argparse
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kosika import experts  # noqa: E402


def judge(work: tuple[Path, str, list[str]]) -> list[tuple[str, str, str, str]]:
    path, language, names = work
    book = experts.read_book()
    program, types = experts.open_program(path)
    said = []
    for name in names:
        try:
            made = experts.translate(program, types, language, name, book)
            if made.missing:
                raise experts.NotYet("a phrase for " + ", ".join(made.missing))
            proof = experts.prove(program, made)
        except experts.NotYet as problem:
            said.append((language, "uncovered", f"{path.name} {name}", str(problem)))
            continue
        kind = "same" if proof.same else "different"
        if "too few" in proof.problem:
            kind = "unsure"
        said.append((language, kind, f"{path.name} {name}", proof.problem))
    return said


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--to", choices=experts.LANGUAGES, action="append")
    args = parser.parse_args()
    everything = [
        (path, name)
        for path in sorted(experts.STD.glob("*.kos"))
        for name in experts.declared_in(path)
    ]
    drawn: dict[Path, list[str]] = {}
    for path, name in random.Random(args.seed).sample(everything, args.count):
        drawn.setdefault(path, []).append(name)
    languages = args.to or list(experts.LANGUAGES)
    work = [
        (path, language, names)
        for path, names in drawn.items()
        for language in languages
    ]
    counts = {language: Counter() for language in languages}
    with ProcessPoolExecutor(args.jobs) as pool:
        for part in pool.map(judge, work):
            for language, kind, name, why in part:
                counts[language][kind] += 1
                if kind != "same":
                    print(f"{language:6} {kind:9} {name}: {why[:200]}")
    print(f"\n{args.count} of {len(everything)} functions, seed {args.seed}")
    for language, count in counts.items():
        print(language, dict(count.most_common()))


if __name__ == "__main__":
    main()
