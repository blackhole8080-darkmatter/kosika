"""Nexus's duel: the same job done by Kosika and by outside AI software.

    pip install -r benchmarks/nexus/requirements.txt
    python benchmarks/nexus/run.py [--json]

The jobs are the two model tasks of benchmarks/compare. The outside side is
Pydantic AI, twice: as its guide writes it, and with every record set to
strict, which it leaves off. All get the same scripted model answers, so this scores the
software around the model, never a model, and it needs no key or network.

* refused: a broken model answer, asked once. Is it refused?
* recovered: the same broken answer, then a good one, with one retry allowed
  on every side. Is the job finished correctly?
* told why: when asked again, does the model hear what was wrong?
* lines: non-blank, non-comment lines, as benchmarks/compare counts them.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
sys.path.insert(0, str(ROOT))

from kosika.comparison import measure  # noqa: E402
from kosika.model import ModelResponse, ScriptedModelProvider  # noqa: E402
from kosika.modules import load_program  # noqa: E402
from kosika.runtime import run  # noqa: E402
from kosika.spec_benchmark import json_equal  # noqa: E402

TASKS = {"05_ticket_router": "ticket_router.py", "06_invoice_extract": "invoice_extract.py"}
SIDES = ("kosika", "outside", "strict")
#: Which answer of each case is the broken one. The others in it are valid.
SECOND = {"the model answers yes as text instead of true", "the model leaves out the reason"}
MODEL_STEP = re.compile(r"^(\s*\w+\s*=\s*(?:classify|decide|extract)\b.*)$", re.M)


def kosika(folder: Path, inputs: Any, answers: list[Any], retries: int) -> tuple[Any, list[str]]:
    source = (folder / "solution.kos").read_text(encoding="utf-8")
    if retries:
        source, changed = MODEL_STEP.subn(rf"\1 retry {retries}", source)
        assert changed, "no model step to retry"
    provider = ScriptedModelProvider([ModelResponse(content=json.dumps(a)) for a in answers])
    with tempfile.TemporaryDirectory() as made:
        path = Path(made) / "solution.kos"
        path.write_text(source, encoding="utf-8")
        program = load_program(path)
        names = [m.name for m in program.models if m.provider is None]
        result = run(program, "main", None, inputs=inputs, model_bindings=dict.fromkeys(names, provider))
    return result, [repr(request) for request in provider.requests]


def outside(file: Path, inputs: Any, answers: list[Any], retries: int, strict: bool = False) -> tuple[Any, list[str]]:
    from pydantic_ai.messages import ModelResponse as Reply
    from pydantic_ai.messages import ToolCallPart
    from pydantic_ai.models.function import FunctionModel

    left, asked = list(answers), []

    def scripted(messages: Any, info: Any) -> Reply:
        asked.append(repr(messages))
        if not left:
            raise RuntimeError("the script has no answer left")
        return Reply(parts=[ToolCallPart(info.output_tools[0].name, json.dumps(left.pop(0)))])

    source = file.read_text(encoding="utf-8")
    if strict:
        source = source.replace("(BaseModel):", '(BaseModel, strict=True, extra="forbid"):')
    made: dict[str, Any] = {"__name__": f"nexus_{file.stem}"}
    exec(compile(source, str(file), "exec", dont_inherit=True), made)
    return made["main"](inputs, FunctionModel(scripted), retries), asked


def outside_strict(file: Path, inputs: Any, answers: list[Any], retries: int) -> tuple[Any, list[str]]:
    return outside(file, inputs, answers, retries, strict=True)


def attempt(side: Any, where: Path, inputs: Any, answers: list[Any], retries: int) -> dict[str, Any]:
    try:
        result, asked = side(where, inputs, answers, retries)
        return {"ok": True, "result": result, "asked": asked}
    except Exception as exc:  # any refusal counts; its words are kept
        return {"ok": False, "why": f"{type(exc).__name__}: {exc}"[:300], "asked": []}


def told_why(asked: list[str], broken: int) -> bool:
    """Is the second asking of the broken step different from its first?"""

    return len(asked) > broken + 1 and asked[broken + 1] != asked[broken]


def duel() -> dict[str, Any]:
    rows = []
    sizes = dict.fromkeys(SIDES, 0)
    for name, file in TASKS.items():
        folder, other = ROOT / "benchmarks" / "compare" / name, HERE / "tasks" / file
        task = json.loads((folder / "task.json").read_text(encoding="utf-8"))
        good = task["model_answers"]
        sides = {"kosika": (kosika, folder), "outside": (outside, other), "strict": (outside_strict, other)}
        sizes["kosika"] += measure((folder / "solution.kos").read_text(encoding="utf-8"), "//")["lines"]
        for side in ("outside", "strict"):
            sizes[side] += measure(other.read_text(encoding="utf-8"), "#")["lines"]
        for side, (do, where) in sides.items():
            done = attempt(do, where, task["inputs"], good, 0)
            if not done["ok"] or not json_equal(done["result"], task["expected"]):
                raise SystemExit(f"{name}: {side} gets the plain job wrong: {done}")
        for case in task["bad"]:
            if "model_answers" not in case:
                continue
            bad = case["model_answers"]
            broken = 1 if case["label"] in SECOND else 0
            mended = [*good[:broken], bad[broken], *good[broken:]]
            row: dict[str, Any] = {"task": name, "case": case["label"]}
            for side, (do, where) in sides.items():
                once = attempt(do, where, task["inputs"], bad, 0)
                again = attempt(do, where, task["inputs"], mended, 1)
                row[side] = {
                    "refused": not once["ok"],
                    "recovered": again["ok"] and json_equal(again["result"], task["expected"]),
                    "told_why": told_why(again["asked"], broken),
                    "detail": once.get("why") or once.get("result"),
                }
            rows.append(row)
    totals = {
        side: {"lines": sizes[side], **{k: sum(r[side][k] for r in rows) for k in ("refused", "recovered", "told_why")}}
        for side in SIDES
    }
    return {"schema": "kosika.nexus-duel/v1", "outside": f"pydantic-ai {version('pydantic-ai-slim')}",
            "cases": len(rows), "totals": totals, "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true")
    report = duel()
    if parser.parse_args().json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    totals, n = report["totals"], report["cases"]
    print(f"outside = {report['outside']}\n{'':<30}" + "".join(f"{side:>10}" for side in SIDES))
    for key, title in (("refused", "broken answers refused"), ("recovered", "recovered with one retry"), ("told_why", "model told what was wrong")):
        print(f"{title:<30}" + "".join(f"{f'{totals[side][key]}/{n}':>10}" for side in SIDES))
    print(f"{'lines of code, both jobs':<30}" + "".join(f"{totals[side]['lines']:>10}" for side in SIDES))
    for r in report["rows"]:
        for side in SIDES:
            if not (r[side]["refused"] and r[side]["recovered"]):
                print(f"  {side}: {r['task']}, {r['case']}: {'refused' if r[side]['refused'] else 'ACCEPTED'}, "
                      f"{'recovered' if r[side]['recovered'] else 'not recovered'} ({r[side]['detail']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
