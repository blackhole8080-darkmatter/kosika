"""Read this into Kosika: kosika translate examples/translate/grades.py"""

import re


def average(marks: list[int]) -> float:
    """The mean mark, or 0 when there are none."""
    if not marks:
        return 0.0
    return sum(marks) / len(marks)


def grade(mark: int) -> str:
    if mark >= 80:
        return "A"
    elif mark >= 60:
        return "B"
    return "C"


def tally(marks: list[int]) -> dict[str, int]:
    """How many of each grade."""
    counts: dict[str, int] = {}
    for mark in marks:
        name = grade(mark)
        counts[name] = counts.get(name, 0) + 1
    return counts


def surname(name: str) -> str:
    return re.split(r"\s+", name)[-1]
