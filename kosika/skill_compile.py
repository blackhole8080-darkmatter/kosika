"""The tasks of one workflow, written down as a skill it can be called by.

The third rung of what this project can learn. A promotion pins the answers of
one run; several promotions of the same workflow say what that workflow is
expected to keep answering, and what it takes to ask it. Compiling them puts
that in one file: the workflow's name, the parameters it is asked with, the
record it answers with, the program those live in, and the task files whose
answers must keep passing.

A skill is a promise, not a run. It is not executed here; `kosika learn-eval`
runs the task files it names, cold and warm, and a program edited away from
what the skill describes is refused before anything is asked of a model.
Compiling is deliberately narrow: a task file that reads for a workflow the
program does not declare, a task asked with other inputs than the workflow
takes, or two task files of different workflows is refused rather than
guessed at, and the file is read back with the reader this module writes for
before it is left behind.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Sequence

from .checker import check
from .learning_evaluation import _read_tasks
from .modules import load_program

SKILL_SCHEMA = "kosika.skill/v1"
_SKILL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")


class SkillError(ValueError):
    """A set of tasks cannot stand as a skill, or the skill does not read."""


def _slug(text: str) -> str:
    """A skill id from a workflow name: safe, lowercase, and stable."""

    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:56] or "skill"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compiled_skill(
    source: str | Path, tasks: Sequence[str | Path], *, skill_id: str = ""
) -> dict[str, Any]:
    """The skill a program and its task files make, or why they cannot."""

    program_path = Path(source)
    if not program_path.is_file():
        raise SkillError(f"{source} is not a program file")
    program = load_program(program_path)
    check(program)
    if not tasks:
        raise SkillError("No task file was given")
    workflows: set[str] = set()
    fixtures: list[dict[str, Any]] = []
    pinned = 0
    ids: set[str] = set()
    for given in tasks:
        path = Path(given)
        workflow, found = _read_tasks(path)
        workflows.add(workflow)
        mine: list[str] = []
        for task in found:
            if task["id"] in ids:
                raise SkillError(f"Task {task['id']!r} appears in more than one file")
            ids.add(task["id"])
            mine.append(task["id"])
        pinned += len(found)
        fixtures.append(
            {"path": path.as_posix(), "sha256": _digest(path), "tasks": mine}
        )
    if len(workflows) != 1:
        raise SkillError(
            "The task files are of different workflows: " + ", ".join(sorted(workflows))
        )
    workflow_name = workflows.pop()
    declared = next(
        (item for item in program.workflows if item.name == workflow_name), None
    )
    if declared is None:
        raise SkillError(f"The program declares no workflow {workflow_name!r}")
    parameters = [
        {"name": parameter.name, "type": parameter.type_name}
        for parameter in declared.parameters
    ]
    wanted = {parameter["name"] for parameter in parameters}
    for given in tasks:
        _, found = _read_tasks(given)
        for task in found:
            asked = set(task["inputs"])
            if asked != wanted:
                raise SkillError(
                    f"Task {task['id']!r} is asked with {sorted(asked)}; "
                    f"{workflow_name!r} takes {sorted(wanted)}"
                )
    name = skill_id or _slug(workflow_name)
    if not _SKILL_ID.fullmatch(name):
        raise SkillError(
            f"{name!r} is not a skill id: letters, digits, dots, dashes and "
            "underscores, up to 64 of them"
        )
    return {
        "schema": SKILL_SCHEMA,
        "id": name,
        "workflow": workflow_name,
        "program": {
            "path": program_path.as_posix(),
            "sha256": _digest(program_path),
        },
        "parameters": parameters,
        "output": declared.output_type,
        "tasks": pinned,
        "fixtures": fixtures,
    }


def read_skill(path: str | Path) -> dict[str, Any]:
    """The skill a file holds, or why it does not hold one."""

    try:
        if Path(path).stat().st_size > 1_000_000:
            raise SkillError("A skill file above 1 MB is not one of ours")
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except SkillError:
        raise
    except (OSError, ValueError) as exc:
        raise SkillError(f"Cannot read skill: {exc}") from exc
    fields = {
        "schema",
        "id",
        "workflow",
        "program",
        "parameters",
        "output",
        "tasks",
        "fixtures",
    }
    if not isinstance(payload, dict) or set(payload) != fields:
        raise SkillError("A skill needs exactly " + ", ".join(sorted(fields)))
    if payload["schema"] != SKILL_SCHEMA:
        raise SkillError(f"A skill must use schema {SKILL_SCHEMA}")
    if not isinstance(payload["id"], str) or not _SKILL_ID.fullmatch(payload["id"]):
        raise SkillError("A skill id must be safe")
    for key in ("workflow", "output"):
        if not isinstance(payload[key], str) or not payload[key]:
            raise SkillError(f"A skill needs a {key}")
    program = payload["program"]
    if (
        not isinstance(program, dict)
        or set(program) != {"path", "sha256"}
        or not all(isinstance(value, str) and value for value in program.values())
    ):
        raise SkillError("A skill names its program and its sha256")
    parameters = payload["parameters"]
    if not isinstance(parameters, list) or any(
        not isinstance(parameter, dict)
        or set(parameter) != {"name", "type"}
        or not all(isinstance(value, str) and value for value in parameter.values())
        for parameter in parameters
    ):
        raise SkillError("A skill's parameters each need a name and a type")
    fixtures = payload["fixtures"]
    if not isinstance(fixtures, list) or not fixtures:
        raise SkillError("A skill names at least one task file")
    for fixture in fixtures:
        if (
            not isinstance(fixture, dict)
            or set(fixture) != {"path", "sha256", "tasks"}
            or not isinstance(fixture["path"], str)
            or not isinstance(fixture["sha256"], str)
            or not isinstance(fixture["tasks"], list)
            or not all(isinstance(task, str) for task in fixture["tasks"])
        ):
            raise SkillError("Each fixture needs a path, a sha256 and its task ids")
    if type(payload["tasks"]) is not int or payload["tasks"] != sum(
        len(fixture["tasks"]) for fixture in fixtures
    ):
        raise SkillError("A skill's task count is the tasks of its fixtures")
    return payload


def learn_skill(
    source: str | Path,
    tasks: Sequence[str | Path],
    out: str | Path,
    *,
    skill_id: str = "",
) -> dict[str, Any]:
    """Write the skill and read it back before leaving it behind."""

    skill = compiled_skill(source, tasks, skill_id=skill_id)
    path = Path(out)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(skill, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        kept = read_skill(path)
    except (OSError, ValueError) as exc:
        path.unlink(missing_ok=True)
        raise SkillError(f"The skill written back does not read: {exc}") from exc
    return {"path": str(path), "skill": kept}


def skill_to_text(written: dict[str, Any]) -> str:
    """The result as a few aligned lines a person can read."""

    skill = written["skill"]
    asked = ", ".join(
        f"{parameter['name']}: {parameter['type']}" for parameter in skill["parameters"]
    )
    fixtures = ", ".join(Path(item["path"]).name for item in skill["fixtures"])
    return "\n".join(
        (
            f"{'skill':<16}: {skill['id']}",
            f"{'workflow':<16}: {skill['workflow']}",
            f"{'asked with':<16}: {asked or 'nothing'}",
            f"{'answers':<16}: {skill['output']}",
            f"{'tasks pinned':<16}: {skill['tasks']}",
            f"{'fixtures':<16}: {fixtures}",
            f"{'program':<16}: {skill['program']['sha256'][:16]}",
            f"{'wrote':<16}: {written['path']}",
        )
    )
