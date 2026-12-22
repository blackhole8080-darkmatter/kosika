"""One read-only door to everything Kosika remembers.

Kosika keeps what it remembers in several stores, each written by its own
part and each with its own rules (docs/MEMORY_MAP.md describes them all):

* the Brain's episodes and today's talk (std/brain_core.kos brain_record,
  in the Brain's memory folder: timeline.json, working.json);
* what Kosi was taught with Remember (Kosi's home, memory/brain.json);
* in a program's memory folder (`kosika run --memory DIR`): the program's
  own memories (DIR/<name>.json), the answers its learning steps kept
  (DIR/lessons/), and the results its `step` units remembered (DIR/steps/).

This door does not merge them and never writes to any of them. It reads
the stores it is given, and only those: a project's memory folder is named
by the caller, never found by searching, so one project's lessons are not
shown while working on another. Each hit says which store it came from and
how far it was checked, in that store's own words:

* an episode: "passed", "failed" or "unchecked", as brain_record kept it;
* a lesson: "kept after acceptance"; Kosika checks it again before it is
  reused (Brain v2's verified lessons), so recall here is not reuse;
* a step result or a program memory: "not checked here";
* a taught Kosi lesson: "taught by you".

Matching is by words (no model, nothing leaves this computer): a hit's score
is the share of the question's words it holds.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable

#: Words too common to tell one memory from another.
_PLAIN = frozenset(
    "the and for with that this from what when where which into have has had was were "
    "are can how why who you your our its it's not but all any one two out use used "
    "does did doing done will would should could about over then than them they there".split()
)
_WORD = re.compile(r"[a-z0-9]+")
#: The most hits one recall gives back.
MOST = 10
#: A hit's text is cut to this many characters.
SNIPPET = 200
#: A store file bigger than this is skipped, said so, not read.
BIGGEST = 20_000_000


_ENDINGS = ("ing", "ers", "er", "ed", "es", "s", "e")


def stem(word: str) -> str:
    """A word without its common English ending, at most six letters, so
    "parse", "parser" and "parsing" or "date" and "dates" meet."""
    for ending in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            word = word[: -len(ending)]
            break
    return word[:6]


def words(text: str) -> set[str]:
    return {stem(w) for w in _WORD.findall(text.lower()) if len(w) >= 3 and w not in _PLAIN}


@dataclass(frozen=True)
class Scope:
    """The stores one recall may read. Every path is the caller's choice."""

    brain: Path | None = None
    kosi: Path | None = None
    projects: tuple[Path, ...] = ()

    @staticmethod
    def default(projects: Iterable[str | Path] = ()) -> "Scope":
        """Studio's own Brain and Kosi homes, plus the project folders named."""
        from .brain_page import memory_folder
        from .kosi_door import kosi_home

        return Scope(memory_folder(), kosi_home(), tuple(Path(p).expanduser() for p in projects))


@dataclass
class Hit:
    store: str
    where: str
    text: str
    checked: str
    at: str = ""
    score: float = 0.0


@dataclass
class Store:
    name: str
    where: str
    entries: int
    note: str = ""


@dataclass
class Found:
    hits: list[Hit] = field(default_factory=list)
    stores: list[Store] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"hits": [asdict(h) for h in self.hits], "stores": [asdict(s) for s in self.stores]}


def _read(path: Path) -> tuple[Any, str]:
    """A store file's JSON, or (None, why not)."""
    try:
        if path.stat().st_size > BIGGEST:
            return None, "too big to read here"
        return json.loads(path.read_text(encoding="utf-8")), ""
    except FileNotFoundError:
        return None, "not there"
    except (OSError, ValueError) as exc:
        return None, f"cannot be read ({type(exc).__name__})"


def _text(value: Any) -> str:
    """The words of a stored value, for matching and showing."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(_text(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return " ".join(_text(v) for v in value)
    if value is None or isinstance(value, bool):
        return ""
    return str(value)


def _cut(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= SNIPPET else text[: SNIPPET - 1] + "…"


def _brain(folder: Path) -> tuple[list[Hit], list[Store]]:
    hits: list[Hit] = []
    stores: list[Store] = []
    timeline, why = _read(folder / "timeline.json")
    episodes = list(timeline.values()) if isinstance(timeline, dict) else []
    stores.append(Store("brain episodes", str(folder / "timeline.json"), len(episodes), why))
    for episode in episodes:
        if not isinstance(episode, dict):
            continue
        said = " · ".join(str(episode.get(k, "")) for k in ("ask", "did") if episode.get(k))
        outcome = str(episode.get("outcome", "")) or "unchecked"
        hits.append(Hit("brain episodes", f"{episode.get('part', '')} {episode.get('session', '')}".strip(),
                        said, outcome, str(episode.get("at", ""))))
    working, why = _read(folder / "working.json")
    talks = working if isinstance(working, dict) else {}
    stores.append(Store("brain talk", str(folder / "working.json"), len(talks), why))
    for key, talk in talks.items():
        turns = talk.get("turns") if isinstance(talk, dict) else None
        for turn in turns or []:
            hits.append(Hit("brain talk", str(key), str(turn), "unchecked"))
    return hits, stores


def _kosi(home: Path) -> tuple[list[Hit], list[Store]]:
    notes, why = _read(home / "memory" / "brain.json")
    found = [n for n in (notes.values() if isinstance(notes, dict) else []) if isinstance(n, dict) and n.get("kind") == "lesson"]
    hits = [Hit("kosi taught", "Remember", f"{n.get('topic', '')} → {n.get('text', '')}", "taught by you") for n in found]
    return hits, [Store("kosi taught", str(home / "memory" / "brain.json"), len(found), why)]


def _project(folder: Path) -> tuple[list[Hit], list[Store]]:
    hits: list[Hit] = []
    stores: list[Store] = []
    name = folder.name or str(folder)
    if not folder.is_dir():
        return [], [Store("project", str(folder), 0, "not there")]
    lessons = sorted((folder / "lessons").glob("*.json"))
    count = 0
    for path in lessons:
        book, _ = _read(path)
        for item in book if isinstance(book, list) else []:
            if not isinstance(item, dict):
                continue
            count += 1
            step = path.stem.rsplit("-", 1)[0]
            hits.append(Hit("lessons", f"{name}: {step}",
                            f"{item.get('question', '')} → {_text(item.get('answer'))}",
                            "kept after acceptance; rechecked before reuse", str(item.get("at", ""))))
    stores.append(Store("lessons", str(folder / "lessons"), count))
    steps = sorted((folder / "steps").glob("*.json"))
    for path in steps:
        kept, _ = _read(path)
        if isinstance(kept, dict):
            hits.append(Hit("steps", f"{name}: {kept.get('step', path.stem)}",
                            f"{_text(kept.get('inputs'))} → {_text(kept.get('result'))}", "not checked here"))
    stores.append(Store("steps", str(folder / "steps"), len(steps)))
    memories = 0
    for path in sorted(folder.glob("*.json")):
        entries, _ = _read(path)
        if not isinstance(entries, dict):
            continue
        for key, value in entries.items():
            memories += 1
            hits.append(Hit("memories", f"{name}: {path.stem} [{key}]", f"{key} {_text(value)}", "not checked here"))
    stores.append(Store("memories", str(folder), memories))
    return hits, stores


def gather(scope: Scope) -> tuple[list[Hit], list[Store]]:
    """Every entry the scope's stores hold, and what each store is."""
    hits: list[Hit] = []
    stores: list[Store] = []
    parts = []
    if scope.brain is not None:
        parts.append(_brain(scope.brain))
    if scope.kosi is not None:
        parts.append(_kosi(scope.kosi))
    for project in scope.projects:
        parts.append(_project(project))
    for more_hits, more_stores in parts:
        hits.extend(more_hits)
        stores.extend(more_stores)
    return hits, stores


def stores(scope: Scope) -> list[Store]:
    """The memory map: each store in scope, where it is, how much it holds."""
    return gather(scope)[1]


def recall(question: str, scope: Scope, most: int = MOST) -> Found:
    """The entries nearest a question by words, best first, then newest."""
    asked = words(question)
    hits, found_stores = gather(scope)
    if not asked:
        return Found([], found_stores)
    scored: list[Hit] = []
    for hit in hits:
        share = len(asked & words(hit.text)) / len(asked)
        if share > 0:
            hit.score = round(share, 3)
            hit.text = _cut(hit.text)
            scored.append(hit)
    best = sorted(scored, key=lambda h: (-h.score, _when(h.at)))
    return Found(best[:most], found_stores)


def _when(at: str) -> float:
    """Newest first within a score: a negative time, so it sorts ascending."""
    try:
        return -float(at)
    except ValueError:
        return 0.0 if not at else -_iso(at)


def _iso(at: str) -> float:
    from datetime import datetime

    try:
        return datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def describe(found: Found) -> str:
    """The recall in plain lines, for a terminal."""
    lines = []
    for hit in found.hits:
        lines.append(f"{hit.score:.2f}  [{hit.store}] {hit.where}: {hit.text}  ({hit.checked})")
    if not found.hits:
        lines.append("Nothing in these stores matches those words.")
    read = ", ".join(f"{s.name} {s.entries}" + (f" ({s.note})" if s.note else "") for s in found.stores)
    lines.append(f"Read only: {read}.")
    return "\n".join(lines)


def describe_map(found_stores: list[Store]) -> str:
    lines = [f"{s.name:16} {s.entries:6}  {s.where}" + (f"  ({s.note})" if s.note else "") for s in found_stores]
    return "\n".join(lines) or "No stores in scope."
