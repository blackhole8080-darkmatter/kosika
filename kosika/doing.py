"""Kosika on this desktop: a request becomes steps, the steps become a habit.

The hands (`examples/agents/hands/hands.py`) are already there — a cursor of
the agent's own, a ring around it, windows read by name through Windows' own
accessibility, one key at a time, Escape to stop. What this adds is the loop
above them:

    kosika teach "say hello in notepad" --step "open notepad" --step "type-into notepad hello"
    kosika do "say hello in notepad"      # the same steps again, without asking anyone

Doing it once is a demonstration. Doing it and keeping what worked is how it
learns: every step list that finishes is a recipe named after the request,
and a request asked in different words finds the recipe that fits it best.
A recipe that stops part way is counted as broken rather than silently
retried, so it does not become a habit that never works.

Nothing here clicks a guessed pixel. A step names a program and a thing in it
— "click on Edit in notepad" — and the hands find it by the name the window
gives it. Only the programs the hands already allow can be opened, and the
files it writes and scripts it runs stay in one folder.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

#: The programs the hands will open, and so the ones a step may name. A test
#: reads this list out of hands.py as text and fails if the two drift apart.
ALLOWED = ("notepad", "calculator")

#: What a step may be: the verb, then what it takes.
POWERS: dict[str, str] = {
    "open": "open PROGRAM",
    "look": "look PROGRAM — what the window offers, by name",
    "click-on": "click-on PROGRAM NAME — move the pointer there and click",
    "press": "press PROGRAM NAME — press it without moving the hand's mouse",
    "type-into": "type-into PROGRAM TEXT",
    "type": "type TEXT — into whatever has the keyboard now",
    "key": "key enter|tab|escape|backspace|space",
    "move": "move X Y — glide the agent's own pointer there",
    "wait": "wait SECONDS",
    "write": "write NAME TEXT — a file in this folder",
    "run": "run NAME — a program (.py) in this folder",
}
KEYS = ("enter", "tab", "escape", "backspace", "space")
#: A step that does nothing to the desktop still belongs in the list.
QUIET = ("wait", "write", "run")
#: How much of two requests has to be shared for one to be the other, asked
#: differently. Enough for "say hello in notepad" to find "write hello in notepad".
SAME = 0.6


class NotLearned(Exception):
    """A request nobody has done on this desktop yet."""


class Refused(Exception):
    """A step that would go outside what the hands are allowed to do."""


@dataclass
class Step:
    verb: str
    arguments: list[str]
    said: str = ""
    ok: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {"verb": self.verb, "arguments": self.arguments}

    @classmethod
    def of(cls, data: dict[str, Any]) -> "Step":
        verb = str(data.get("verb", ""))
        arguments = [str(item) for item in data.get("arguments") or ()]
        step = cls(verb, arguments)
        step.check()
        return step

    def text(self) -> str:
        return " ".join([self.verb, *self.arguments])

    def check(self) -> None:
        """Refuse a step that names nothing this keeps within the rules."""

        if self.verb not in POWERS:
            raise Refused(
                f"There is no {self.verb!r} in what Kosika can do. "
                + "It has: "
                + ", ".join(sorted(POWERS))
            )
        if self.verb in ("open", "look", "click-on", "press", "type-into"):
            if not self.arguments:
                raise Refused(f"A {self.verb} step has to name a program, as {POWERS[self.verb]}")
            if self.arguments[0] not in ALLOWED:
                raise Refused(
                    f"Kosika does not open {self.arguments[0]!r}; it opens "
                    + ", ".join(ALLOWED)
                )
        needs = {"click-on": 2, "press": 2, "type-into": 2, "type": 1, "key": 1, "move": 2, "wait": 1, "write": 1, "run": 1}
        if len(self.arguments) < needs.get(self.verb, 0):
            raise Refused(f"{self.verb} needs more: {POWERS[self.verb]}")
        if self.verb == "key" and self.arguments[0] not in KEYS:
            raise Refused(f"Kosika can press {', '.join(KEYS)}, not {self.arguments[0]!r}")
        if self.verb == "move":
            for number in self.arguments[:2]:
                if not re.fullmatch(r"-?\d+", number):
                    raise Refused(f"move takes two whole numbers, as {POWERS['move']}")
        if self.verb == "wait":
            try:
                float(self.arguments[0])
            except ValueError:
                raise Refused("wait takes seconds, as `wait 1.5`") from None
        if self.verb in ("write", "run"):
            if "/" in self.arguments[0] or "\\" in self.arguments[0] or self.arguments[0] in (".", ".."):
                raise Refused(
                    f"{self.verb} stays in this folder, so it takes a name, not a path: {self.arguments[0]!r}"
                )


def parse(line: str) -> Step:
    """One step written as words, the way it is typed on the command line."""

    words = line.strip().split()
    if not words:
        raise Refused("A step needs at least a verb.")
    step = Step(words[0], words[1:])
    step.check()
    return step


def home() -> Path:
    """Where what it has been taught is kept: the recipes, the trace, the work."""

    return Path(os.environ.get("KOSIKA_DOING_HOME") or (Path.home() / ".kosika" / "doing"))


def hands_script() -> Path:
    """Where the hands live: beside the source, or beside the installed app."""

    for base in (Path(__file__).resolve().parents[1], Path(sys.executable).resolve().parent):
        found = base / "examples" / "agents" / "hands" / "hands.py"
        if found.is_file():
            return found
    raise FileNotFoundError(
        "Kosika's hands are not with this copy (examples/agents/hands/hands.py)"
    )


@dataclass
class Hands:
    """The hands, one run of the script per action: a step, and what it said."""

    script: Path = field(default_factory=hands_script)
    agent: str = "Kosika"
    folder: Path | None = None

    def available(self) -> bool:
        return self.script.is_file()

    def run(self, step: Step) -> Step:
        """Do one step. Never raises for a step that failed: says so instead."""

        step.ok, step.said = self._do(step)
        return step

    def _do(self, step: Step) -> tuple[bool, str]:
        verb, arguments = step.verb, step.arguments
        if verb == "wait":
            time.sleep(float(arguments[0]))
            return True, f"waited {arguments[0]} s"
        if verb == "write":
            if self.folder is None:
                return False, "there is no folder to write in"
            name = arguments[0]
            text = " ".join(arguments[1:])
            target = self.folder / name
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text + "\n", encoding="utf-8")
            except OSError as trouble:
                return False, f"could not write {name}: {trouble}"
            return True, f"wrote {name}"
        if verb == "run":
            if self.folder is None:
                return False, "there is no folder to run from"
            target = self.folder / arguments[0]
            if not target.is_file():
                return False, f"there is no {arguments[0]} in {self.folder}"
            done = subprocess.run(
                [sys.executable, str(target), *arguments[1:]],
                cwd=str(self.folder),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=600,
            )
            said = (done.stdout or done.stderr or "").strip().splitlines()
            last = said[-1] if said else ""
            return done.returncode == 0, f"{arguments[0]} said {last!r}" if last else arguments[0]
        # Everything else is the hands' own: one run of the script, so the
        # person can be asked before each one when it is used by an agent.
        done = subprocess.run(
            [sys.executable, str(self.script), verb, *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            env={**os.environ, "KOSIKA_AGENT": self.agent},
        )
        said = ((done.stdout or "") + (done.stderr or "")).strip().splitlines()
        last = said[-1] if said else ""
        if done.returncode == 3:
            return False, "stopped: Escape was held"
        return done.returncode == 0, last or f"{verb} {' '.join(arguments)} ({done.returncode})"


def _words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if len(word) > 2}


def sameness(one: str, other: str) -> float:
    """How much two requests are the same request, said differently."""

    mine, theirs = _words(one), _words(other)
    if not mine or not theirs:
        return 1.0 if one.strip().lower() == other.strip().lower() else 0.0
    return len(mine & theirs) / len(mine | theirs)


@dataclass
class Recipe:
    request: str
    steps: list[Step]
    learned: str = ""
    used: int = 0
    broken: int = 0
    said: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "request": self.request,
            "steps": [step.as_dict() for step in self.steps],
            "learned": self.learned,
            "used": self.used,
            "broken": self.broken,
            "said": self.said,
        }

    @classmethod
    def of(cls, data: dict[str, Any]) -> "Recipe":
        return cls(
            request=str(data.get("request", "")),
            steps=[Step.of(item) for item in data.get("steps") or ()],
            learned=str(data.get("learned", "")),
            used=int(data.get("used", 0)),
            broken=int(data.get("broken", 0)),
            said=str(data.get("said", "")),
        )


class Recipes:
    """What this desktop has been taught, kept where it can be read by eye."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def all(self) -> list[Recipe]:
        if not self.path.is_file():
            return []
        found: list[Recipe] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                found.append(Recipe.of(json.loads(line)))
        return found

    def best(self, request: str) -> Recipe | None:
        """The recipe that fits this request best, if one fits well enough."""

        fits = [(sameness(request, recipe.request), recipe) for recipe in self.all()]
        fits = [(score, recipe) for score, recipe in fits if score >= SAME]
        if not fits:
            return None
        score, recipe = max(fits, key=lambda pair: (pair[0], pair[1].used - pair[1].broken))
        return recipe

    def learn(self, request: str, steps: list[Step], said: str = "") -> Recipe:
        recipe = Recipe(
            request=request,
            steps=steps,
            learned=time.strftime("%Y-%m-%d %H:%M"),
            used=1,
            said=said,
        )
        kept = [item for item in self.all() if sameness(item.request, request) < SAME]
        kept.append(recipe)
        self._write(kept)
        return recipe

    def used(self, recipe: Recipe, worked: bool) -> None:
        kept = self.all()
        for index, item in enumerate(kept):
            if sameness(item.request, recipe.request) >= SAME:
                kept[index] = Recipe(
                    request=item.request,
                    steps=item.steps,
                    learned=item.learned,
                    used=item.used + (1 if worked else 0),
                    broken=item.broken + (0 if worked else 1),
                    said=item.said,
                )
        self._write(kept)

    def forget(self, request: str) -> int:
        kept = [item for item in self.all() if sameness(item.request, request) < SAME]
        gone = len(self.all()) - len(kept)
        self._write(kept)
        return gone

    def _write(self, recipes: list[Recipe]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = "".join(json.dumps(item.as_dict(), ensure_ascii=False) + "\n" for item in recipes)
        self.path.write_text(text, encoding="utf-8")


@dataclass
class Done:
    request: str
    steps: list[Step]
    learned: bool
    said: str = ""

    @property
    def worked(self) -> bool:
        return all(step.ok for step in self.steps) and bool(self.steps)


def do(
    request: str,
    *,
    hands: Hands | None = None,
    recipes: Recipes | None = None,
    trace: Path | None = None,
    say: Callable[[str], None] = print,
) -> Done:
    """Do what was asked, if it has been done here before.

    A request nobody has done here yet is not guessed at: guessing at the
    desktop is how a pointer ends up somewhere nobody wanted. It says what it
    does know instead, and how to show it this.
    """

    hands = hands or Hands()
    recipes = recipes or Recipes(home() / "recipes.jsonl")
    recipe = recipes.best(request)
    if recipe is None:
        known = [item.request for item in recipes.all()]
        hint = (
            "It knows: " + "; ".join(known)
            if known
            else "It has not been shown anything on this desktop yet."
        )
        raise NotLearned(
            f"Kosika has not done {request!r} on this desktop before. {hint}\n"
            "Show it once with:  kosika teach "
            + json.dumps(request)
            + ' --step "open notepad" --step "type-into notepad hello"'
        )
    if recipe.broken >= max(recipe.used, 1):
        # It has stopped more often than it has worked: do not repeat a habit
        # that has stopped being one.
        raise NotLearned(
            f"{request!r} was shown to Kosika once and stopped part way "
            f"({recipe.broken} attempt{'s' if recipe.broken > 1 else ''}). "
            "Show it again with `kosika teach`."
        )
    say(f"Kosika has done this before ({recipe.learned}); doing it the same way.")
    steps: list[Step] = []
    for step in recipe.steps:
        done = hands.run(step)
        steps.append(done)
        say(f"  {step.text()} -> {done.said or ('done' if done.ok else 'failed')}")
        if not done.ok:
            break
    worked = all(step.ok for step in steps) and len(steps) == len(recipe.steps)
    recipes.used(recipe, worked)
    if trace is not None:
        trace.parent.mkdir(parents=True, exist_ok=True)
        with trace.open("a", encoding="utf-8") as log:
            log.write(
                json.dumps(
                    {
                        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "request": request,
                        "from": recipe.request,
                        "worked": worked,
                        "steps": [
                            {"step": step.text(), "ok": step.ok, "said": step.said}
                            for step in steps
                        ],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    if not worked:
        failed = next(step for step in steps if not step.ok)
        raise Refused(f"{failed.text()} did not work: {failed.said}")
    return Done(request, steps, learned=False, said=f"the same {len(steps)} steps as last time")


def teach(
    request: str,
    steps: list[Step],
    *,
    hands: Hands | None = None,
    recipes: Recipes | None = None,
    trace: Path | None = None,
    say: Callable[[str], None] = print,
) -> Done:
    """Show it once: run the steps, and keep them only if they all work."""

    hands = hands or Hands()
    recipes = recipes or Recipes(home() / "recipes.jsonl")
    done: list[Step] = []
    for step in steps:
        result = hands.run(step)
        done.append(result)
        say(f"  {step.text()} -> {result.said or ('done' if result.ok else 'failed')}")
        if not result.ok:
            break
    worked = all(step.ok for step in done) and len(done) == len(steps)
    if trace is not None:
        trace.parent.mkdir(parents=True, exist_ok=True)
        with trace.open("a", encoding="utf-8") as log:
            log.write(
                json.dumps(
                    {
                        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "request": request,
                        "taught": True,
                        "worked": worked,
                        "steps": [
                            {"step": step.text(), "ok": step.ok, "said": step.said}
                            for step in done
                        ],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    if not worked:
        failed = next(step for step in done if not step.ok)
        raise Refused(
            f"{failed.text()} did not work ({failed.said}), so this was not learned. "
            "Nothing that stopped part way becomes a habit."
        )
    recipes.learn(request, steps, said=f"shown on {time.strftime('%Y-%m-%d')}")
    return Done(request, done, learned=True, said="learned")
