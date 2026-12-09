"""Show a small model only the parts of the language guide a task needs.

A small model on a laptop CPU spends most of each answer reading its prompt:
the whole AGENT_GUIDE is about 4,800 tokens, against a hundred or so it
writes back. Most specs need the core of the language (shapes, types,
functions, choosing, workflows) and one or two other parts, if any.

`GuideFocus` splits the guide at its `## ` headings. The core parts are the
same for every task, so they go first and unchanged, and a server that keeps
the start of the last prompt (Ollama does) need not read them again. The
other parts are added only when the task's own words ask for them, followed
by up to two short example programs from examples/ whose words are closest
to the task's.

Only the task's words choose; the reference answers are never read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

#: Parts every program needs. Their order in the guide is kept.
CORE = (
    "Shape of a program",
    "Types",
    "Functions",
    "Choosing and repeating",
    "Workflows",
    "Checklist before answering",
)

#: A part outside the core, and the words in a task that call for it.
WHEN = {
    "Models": r"\bmodels?\b|use_model|\bask(s|ed)? (a|the) model|\bllm\b",
    "Holding a run to a qualification": r"\bqualif|\bverify\b|\buntil\b",
    "Engines": r"\bengines?\b|\bparallel\b|\bnative\b",
    "Thinking steps": r"\bclassif|\bextract|\bsummari[sz]|\bdecide\b|\bthinking\b",
    "Tools and agents": r"\btools?\b|\bagents?\b",
    "Memory": r"\bmemor(y|ies)\b|\bremember|\bkeeps?\b.*\bbetween runs\b",
    "Boards": r"\bboards?\b",
    "Tests": r"\btests?\b",
    "Swarms": r"\bswarms?\b",
    "Drawing mathematics": r"\bdraw|\bplot|\bgraph of\b|\bcurve\b",
    "Explaining in lines": r"\bexplain|\bdiagram\b",
}

#: The longest example program shown, in characters.
EXAMPLE_LIMIT = 1200
EXAMPLES = 2
_WORD = re.compile(r"[a-z_][a-z0-9_]+")
_COMMON = frozenset(
    "the a an and or of to in is are be by for with as it its that this from "
    "on at each every one two returns return equal text number record records "
    "workflow main list true false".split()
)


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _COMMON}


@dataclass(frozen=True)
class Part:
    title: str
    text: str


@dataclass(frozen=True)
class Focused:
    """What one task is shown: `core` is the same for every task."""

    core: str
    extra: str
    parts: tuple[str, ...]
    examples: tuple[str, ...]


class GuideFocus:
    def __init__(self, guide: str, examples: dict[str, str] | None = None) -> None:
        self.preamble, self.parts = split_guide(guide)
        self.examples = dict(examples or {})
        missing = [t for t in CORE if t not in {p.title for p in self.parts}]
        if missing:
            raise ValueError("the guide has no part named " + ", ".join(missing))
        self.core = self.preamble + "".join(
            p.text for p in self.parts if p.title in CORE
        )
        self._example_words = {name: _words(src) for name, src in self.examples.items()}

    def wanted(self, task_text: str) -> tuple[str, ...]:
        low = task_text.lower()
        return tuple(
            p.title
            for p in self.parts
            if p.title in WHEN and re.search(WHEN[p.title], low)
        )

    def nearest(self, task_text: str, k: int = EXAMPLES) -> tuple[str, ...]:
        words = _words(task_text)
        scored = sorted(
            (
                (len(words & ex) / (1 + len(ex)) ** 0.5, name)
                for name, ex in self._example_words.items()
                if words & ex
            ),
            key=lambda pair: (-pair[0], pair[1]),
        )
        return tuple(name for _, name in scored[:k])

    def focus(self, task_text: str) -> Focused:
        wanted = self.wanted(task_text)
        extra = "".join(p.text for p in self.parts if p.title in wanted)
        picked = self.nearest(task_text)
        if picked:
            extra += "\n## Working examples\n\nShort programs that check and run.\n"
            for name in picked:
                extra += f"\n{name}:\n```kosika\n{self.examples[name].strip()}\n```\n"
        return Focused(self.core, extra, wanted, picked)


def split_guide(guide: str) -> tuple[str, list[Part]]:
    pieces = re.split(r"(?m)^(?=## )", guide)
    preamble, parts = pieces[0], []
    for piece in pieces[1:]:
        title = piece.splitlines()[0][3:].strip()
        parts.append(Part(title, piece))
    return preamble, parts


def example_pool(root: Path, limit: int = EXAMPLE_LIMIT) -> dict[str, str]:
    """Short example programs in root/examples, by their path from root."""

    pool: dict[str, str] = {}
    folder = root / "examples"
    if not folder.is_dir():
        return pool
    for path in sorted(folder.rglob("*.kos")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if 0 < len(text) <= limit and "import " not in text:
            pool[path.relative_to(root).as_posix()] = text
    return pool
