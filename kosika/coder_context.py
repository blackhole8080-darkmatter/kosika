"""Choosing what a coder needs to see, from the folder itself.

A model cannot read a project. It reads what it is shown, and something
has to choose that. This module is the choosing, and it asks no model: it
reads the folder, names what is in it, and puts in front of the model the
few places a task speaks of, with the line numbers to read.

Three parts, usable on their own:

1. ``build(folder)`` indexes the folder: every file that is the project's
   own (git's view where there is a git project), the symbols it declares
   with the line each is on, and what it imports.
2. ``brief(index, task, budget)`` ranks those files against the words of a
   task and writes a plan that fits in ``budget`` characters: what to write
   or change, what to read for shape, where in each file to look, and the
   numbered text of those places so the model reads the right lines first.
3. ``compact(messages, budget)`` cuts a long transcript down to a budget,
   keeping the beginning and the end and saying what was left out.

Everything here is deterministic: the same folder and the same task give
the same brief. That is what lets a run be measured, replayed and compared
instead of being admired.

Why a plan of line numbers rather than the files themselves: a whole file
costs tokens the model has to pay for on every later step, and a model
given 20,000 characters of source spends its answer budget looking for the
one function it needed. A map is cheap, is read once, and keeps the model's
room for the work.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from .selfdev import SKIPPED

#: The most files one index will hold, so a large folder still answers.
MAX_FILES = 4000
#: The largest file read into an index. A larger one is named, not read.
MAX_BYTES = 512 * 1024
#: Characters of a file kept for matching, not for showing.
HEAD_CHARS = 2048
#: Words a task is not ranked by, because nearly every task has them.
STOPWORDS = frozenset(
    """a about after all also an and any are as at be because been
    before being both but by can could do does for from get gets give had
    has have here how if in into is it its just keep like make me more most
    my need new no not now of on one only or other our out over please same
    should so some such than that the their them then there these they this
    to too up us use used uses using want was way we were what when where
    which while who why will with would you your""".split()
)
#: Endings that name a file a task may ask for.
SUFFIXES = (
    ".py",
    ".kos",
    ".ts",
    ".tsx",
    ".js",
    ".mjs",
    ".cjs",
    ".go",
    ".rs",
    ".c",
    ".h",
    ".cpp",
    ".java",
    ".json",
    ".md",
    ".txt",
    ".html",
    ".css",
    ".toml",
    ".yml",
    ".yaml",
)

#: A declaration at the left margin of a Kosika file, as the coder's own
#: `defined()` reads them: a name and the kind of thing it is.
_KOSIKA_DECLARATION = re.compile(
    r"^(fn|record|workflow|agent|tool|model|enum|choice|shape|memory)\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)
#: A Kosika test, kept by the words it says it shows.
_KOSIKA_TEST = re.compile(r'^test\s+"([^"]{0,120})"', re.MULTILINE)
_KOSIKA_IMPORT = re.compile(r'^import\s+"([^"]+)"', re.MULTILINE)
#: A JavaScript or TypeScript declaration named at the left margin.
_JS_DECLARATION = re.compile(
    r"^(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:async\s+)?"
    r"(?:function\*?|class|const|let|var|interface|type|enum)\s+"
    r"([A-Za-z_$][A-Za-z0-9_$]*)",
    re.MULTILINE,
)
_JS_IMPORT = re.compile(r'from\s+"([^"]+)"')


def _short(text: str, most: int) -> str:
    """A text cut to at most `most` characters, saying so when it was cut."""

    if len(text) <= most:
        return text
    mark = "\n[... cut]"
    if most <= len(mark):
        return text[:most]
    return text[: most - len(mark)].rstrip() + mark


@dataclass(frozen=True)
class Symbol:
    """One name a file declares, and the line it is declared on."""

    name: str
    kind: str
    line: int


@dataclass
class FileInfo:
    """What the index knows of one file, without holding its text."""

    path: str
    language: str
    lines: int
    symbols: tuple[Symbol, ...] = ()
    imports: tuple[str, ...] = ()
    is_test: bool = False
    too_large: bool = False


@dataclass
class Index:
    """A folder as a coder sees it: names, symbols, imports, and heads.

    `heads` holds the first characters of each file's text, kept only for
    matching words against it; nothing of it is ever printed whole.
    """

    folder: Path
    files: dict[str, FileInfo] = field(default_factory=dict)
    heads: dict[str, str] = field(default_factory=dict)
    by_symbol: dict[str, list[str]] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.files)

    def declared(self, name: str) -> list[str]:
        return list(self.by_symbol.get(name, ()))


@dataclass(frozen=True)
class Source:
    """Numbered lines of one file, included in a brief."""

    path: str
    start: int
    end: int
    text: str
    whole: bool = False


@dataclass(frozen=True)
class Brief:
    """A plan of what to read, and the text a model is shown."""

    text: str
    files: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    sources: tuple[Source, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "files": list(self.files),
            "missing": list(self.missing),
            "sources": [
                {
                    "path": source.path,
                    "start": source.start,
                    "end": source.end,
                    "whole": source.whole,
                    "text": source.text,
                }
                for source in self.sources
            ],
            "characters": len(self.text),
        }


def _language(path: str) -> str:
    name = path.lower()
    if name.endswith(".py"):
        return "python"
    if name.endswith(".kos"):
        return "kosika"
    if name.endswith((".ts", ".tsx", ".mts", ".cts")):
        return "typescript"
    if name.endswith((".js", ".mjs", ".cjs", ".jsx")):
        return "javascript"
    if name.endswith(".go"):
        return "go"
    if name.endswith(".rs"):
        return "rust"
    return "text"


def _test_file(path: str) -> bool:
    """Whether a path names a test, by the conventions every project uses."""

    name = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    parts = path.replace("\\", "/").lower().split("/")
    return (
        name.startswith("test_")
        or name.endswith(("_test.py", "_test.go"))
        or ".test." in name
        or ".spec." in name
        or "tests" in parts
        or "__tests__" in parts
    )


def _tokens(text: str) -> list[str]:
    """The words of a text worth ranking by: lower case, no stopwords."""

    return [
        word
        for word in re.findall(r"[A-Za-z0-9_]+", text.lower())
        if len(word) > 2 and word not in STOPWORDS
    ]


def _named(task: str) -> list[str]:
    """The files a task names, by their ending: calc.py, src/text.ts."""

    found: list[str] = []
    for word in re.split(r"[\s,;:()\[\]`'\"]+", task):
        clean = word.strip(".!?'\"`")
        lowered = clean.lower()
        if len(clean) <= 1 or clean in found:
            continue
        if any(
            lowered.endswith(suffix) and len(clean) > len(suffix) for suffix in SUFFIXES
        ):
            found.append(clean)
    return found


def _listed(folder: Path) -> list[str] | None:
    """The project's own files, by git's rules, or None outside a project.

    A git project's view is the right one: it keeps out caches, builds and
    anything the project itself ignores, and includes a new file not yet
    added. Elsewhere every file outside the usual stores is the project's.
    """

    if not (folder / ".git").exists() or shutil.which("git") is None:
        return None
    try:
        done = subprocess.run(  # noqa: S603, S607 - git, asked only to list
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=folder,
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    names = done.stdout.decode("utf-8", "replace").split(chr(0))
    return sorted(name for name in names if name)


def _walk(folder: Path) -> list[str]:
    """Every file under a folder outside the stores that are not the project's."""

    found: list[str] = []
    stack = [folder]
    while stack:
        here = stack.pop()
        try:
            entries = sorted(here.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if entry.name not in SKIPPED:
                    stack.append(entry)
                continue
            if entry.is_file():
                found.append(entry.relative_to(folder).as_posix())
    return sorted(found)


def _python_symbols(text: str) -> tuple[tuple[Symbol, ...], tuple[str, ...]]:
    """A Python file's declarations and imports, or nothing it cannot parse."""

    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return (), ()
    symbols: list[Symbol] = []
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(Symbol(node.name, "function", node.lineno))
        elif isinstance(node, ast.ClassDef):
            symbols.append(Symbol(node.name, "class", node.lineno))
        elif isinstance(node, ast.Import):
            imports.extend(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.level == 0:
                imports.append(node.module.split(".")[0])
    symbols.sort(key=lambda symbol: (symbol.line, symbol.name))
    return tuple(symbols), tuple(dict.fromkeys(imports))


def _kosika_symbols(text: str) -> tuple[tuple[Symbol, ...], tuple[str, ...]]:
    """A Kosika file's declarations, its tests, and what it imports."""

    symbols = [
        Symbol(match.group(2), match.group(1), text.count("\n", 0, match.start()) + 1)
        for match in _KOSIKA_DECLARATION.finditer(text)
    ]
    symbols.extend(
        Symbol(
            f'test "{match.group(1)}"',
            "test",
            text.count("\n", 0, match.start()) + 1,
        )
        for match in _KOSIKA_TEST.finditer(text)
    )
    symbols.sort(key=lambda symbol: (symbol.line, symbol.name))
    imports = tuple(
        dict.fromkeys(match.group(1) for match in _KOSIKA_IMPORT.finditer(text))
    )
    return tuple(symbols), imports


def _script_symbols(text: str) -> tuple[tuple[Symbol, ...], tuple[str, ...]]:
    """A JavaScript or TypeScript file's declarations and imports."""

    symbols = tuple(
        Symbol(
            match.group(1),
            "declaration",
            text.count("\n", 0, match.start()) + 1,
        )
        for match in _JS_DECLARATION.finditer(text)
    )
    imports = tuple(
        dict.fromkeys(match.group(1) for match in _JS_IMPORT.finditer(text))
    )
    return symbols, imports


def _info(folder: Path, name: str) -> FileInfo | None:
    """What one file declares, or None when it is not text worth indexing."""

    path = folder / name
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if size == 0:
        return FileInfo(path=name, language=_language(name), lines=0)
    if size > MAX_BYTES:
        return FileInfo(path=name, language=_language(name), lines=0, too_large=True)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if chr(0) in text[:1024]:
        return None
    language = _language(name)
    if language == "python":
        symbols, imports = _python_symbols(text)
    elif language == "kosika":
        symbols, imports = _kosika_symbols(text)
    elif language in ("javascript", "typescript"):
        symbols, imports = _script_symbols(text)
    else:
        symbols, imports = (), ()
    return FileInfo(
        path=name,
        language=language,
        lines=text.count("\n") + 1,
        symbols=symbols,
        imports=imports,
        is_test=_test_file(name),
    )


def build(folder: Path, *, max_files: int = MAX_FILES) -> Index:
    """Index a folder: its files, what each declares, and what imports what."""

    folder = Path(folder)
    names = _listed(folder)
    if names is None:
        names = _walk(folder)
    index = Index(folder=folder)
    for name in names[:max_files]:
        info = _info(folder, name)
        if info is None:
            continue
        index.files[name] = info
        if not info.too_large:
            try:
                index.heads[name] = (
                    (folder / name)
                    .read_text(encoding="utf-8", errors="replace")[:HEAD_CHARS]
                    .lower()
                )
            except OSError:
                index.heads[name] = ""
        for symbol in info.symbols:
            index.by_symbol.setdefault(symbol.name, []).append(name)
    return index


def _stem(path: str) -> str:
    """A file's name without its ending, and without the test_ before it."""

    name = path.replace("\\", "/").rsplit("/", 1)[-1]
    name = name.rsplit(".", 1)[0]
    for prefix in ("test_",):
        if name.startswith(prefix):
            name = name[len(prefix) :]
    for suffix in ("_test", ".test", ".spec"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    return name.lower()


def _score(
    index: Index, name: str, info: FileInfo, words: set[str], named: Sequence[str]
) -> tuple[float, str]:
    """How much a file has to do with a task, and why, in a few words.

    The reasons are kept because a brief that says why a file was chosen is
    one a person can correct, while a bare list is a list to be trusted or
    not. They are also what a failed task is diagnosed from.
    """

    score = 0.0
    reasons: list[str] = []
    # A file the task names is the file the task is about. Nothing else
    # outranks it, or a test of it would be offered first and the source
    # the work belongs in would be read second.
    if any(name == asked or name.endswith("/" + asked) for asked in named):
        score += 30
        reasons.append("named in the task")
    for asked in named:
        if _stem(name) == _stem(asked) and name != asked:
            score += 7
            reasons.append(f"goes with {asked}")
    name_words = set(_tokens(name.replace("/", " ")))
    shared = name_words & words
    if shared:
        score += 4 * len(shared)
        reasons.append("path says " + ", ".join(sorted(shared)[:3]))
    declared = set()
    for symbol in info.symbols:
        declared.update(_tokens(symbol.name))
    declared_shared = declared & words
    if declared_shared:
        score += 3 * len(declared_shared)
        reasons.append("declares " + ", ".join(sorted(declared_shared)[:3]))
    head = index.heads.get(name, "")
    if head:
        inside = sum(1 for word in words if word in head)
        if inside:
            score += min(4, inside / 2)
    # A test of a file the task names is what will judge the change.
    if info.is_test and any(_stem(name) == _stem(asked) for asked in named):
        score += 5
        reasons.append("tests what the task names")
    # A file the task names imports is usually the place a thing belongs.
    if any(asked in name for asked in named):
        score += 1
    return score, "; ".join(reasons[:3])


def _spans(info: FileInfo, words: set[str], most: int = 3) -> list[tuple[int, int]]:
    """Where in a file the task's words are: line ranges to read, in order."""

    wanted: list[Symbol] = []
    for symbol in info.symbols:
        if set(_tokens(symbol.name)) & words:
            wanted.append(symbol)
        if len(wanted) >= most:
            break
    spans: list[tuple[int, int]] = []
    for symbol in wanted:
        start = max(1, symbol.line - 1)
        spans.append((start, min(info.lines, symbol.line + 28)))
    return spans


def _describe(info: FileInfo, words: set[str], most: int = 8) -> str:
    """What a file declares, on one line, the symbols the task speaks of first."""

    if info.too_large:
        return "too large to read whole"
    if not info.symbols:
        return f"{info.lines} lines"
    wanted = [s for s in info.symbols if set(_tokens(s.name)) & words]
    shown = (wanted + [s for s in info.symbols if s not in wanted])[:most]
    said = ", ".join(f"{symbol.name} ({symbol.line})" for symbol in shown)
    more = len(info.symbols) - len(shown)
    return f"{said}" + (f", and {more} more" if more > 0 else "")


def _numbered(rows: Sequence[str], start: int, end: int) -> str:
    """Lines `start` to `end`, one-indexed, with their line numbers."""

    width = len(str(end))
    return "\n".join(
        f"{number:>{width}}  {rows[number - 1]}" for number in range(start, end + 1)
    )


def _source_header(
    name: str,
    start: int,
    end: int,
    total: int,
    *,
    whole: bool,
    requested_end: int,
) -> str:
    """The one line that says exactly which lines of a file follow."""

    if whole and end == total:
        note = " (whole file)"
    elif end < requested_end:
        note = f" (showing through line {end}; the rest did not fit)"
    else:
        note = ""
    return f"\nSource: {name}, lines {start}-{end} of {total}{note}"


def _fit_source(
    rows: Sequence[str],
    name: str,
    total: int,
    start: int,
    end: int,
    remaining: int,
    *,
    whole: bool,
) -> tuple[Source, str] | None:
    """The most of `start`..`end` that fits, or None when no line does."""

    start = max(1, start)
    end = min(end, total)
    if start > end or remaining <= 0:
        return None
    best: tuple[int, str, str] | None = None
    low, high = start, end
    while low <= high:
        middle = (low + high) // 2
        header = _source_header(
            name, start, middle, total, whole=whole, requested_end=end
        )
        body = _numbered(rows, start, middle)
        section = header + "\n" + body
        if len(section) <= remaining:
            best = (middle, header, body)
            low = middle + 1
        else:
            high = middle - 1
    if best is None:
        return None
    middle, header, body = best
    return (
        Source(
            name, start, middle, body, whole=whole and start == 1 and middle == total
        ),
        header + "\n" + body,
    )


def _source_sections(
    index: Index,
    chosen: Sequence[tuple[float, str, str]],
    words: set[str],
    named: Sequence[str],
    budget: int,
) -> list[tuple[Source, str]]:
    """Numbered source for the chosen files, most relevant first."""

    found: list[tuple[Source, str]] = []
    used = 0
    for _, name, _ in chosen:
        info = index.files[name]
        if info.too_large or (info.language == "text" and not info.symbols):
            continue
        try:
            text = (index.folder / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rows = text.splitlines()
        total = len(rows)
        if total == 0:
            continue
        named_here = any(name == asked or name.endswith("/" + asked) for asked in named)
        added = False
        # A named file whole when it fits. A large one is shown by its
        # relevant spans instead: a prefix of two hundred lines can miss the
        # function the task is actually about.
        if named_here:
            whole = _fit_source(rows, name, total, 1, total, budget - used, whole=True)
            if whole is not None and whole[0].whole:
                source, section = whole
                found.append((source, section))
                used += len(section)
                added = True
                if used >= budget:
                    break
        if not added:
            for start, end in _spans(info, words):
                fitted = _fit_source(
                    rows,
                    name,
                    total,
                    start,
                    min(end, total),
                    budget - used,
                    whole=False,
                )
                if fitted is None:
                    continue
                source, section = fitted
                found.append((source, section))
                used += len(section)
                added = True
                if used >= budget:
                    break
        if not added:
            # No symbol names the task's words: the start is still better
            # than saying nothing about a file the task named.
            fitted = _fit_source(
                rows,
                name,
                total,
                1,
                min(total, 40),
                budget - used,
                whole=False,
            )
            if fitted is not None:
                source, section = fitted
                found.append((source, section))
                used += len(section)
    return found


def _project_map(index: Index, budget: int) -> str:
    """A compact map of the project's files, symbols and sizes."""

    rows = ["", 'Project map (paths are relative to "."):']
    for name in sorted(index.files):
        info = index.files[name]
        if info.too_large or (info.language == "text" and not info.symbols):
            continue
        symbols = ", ".join(symbol.name for symbol in info.symbols[:6])
        mark = ", a test" if info.is_test else ""
        row = f"- {name} ({info.lines} lines{mark})"
        if symbols:
            row += ": " + symbols
        if len("\n".join([*rows, row])) > budget:
            break
        rows.append(row)
        if len(rows) >= 30:
            break
    return "\n".join(rows) if len(rows) > 2 else ""


def _failure_text(failures: Sequence[str], budget: int) -> str:
    """What the last run's checks said, cut to the room available."""

    if not failures:
        return ""
    rows = ["", "What the checks said last time:"]
    for failure in failures[:4]:
        for line in _short(str(failure).strip(), 1200).splitlines():
            row = "  " + line
            if len("\n".join([*rows, row])) > budget:
                return "\n".join(rows) if len(rows) > 2 else ""
            rows.append(row)
    return "\n".join(rows)


def brief(
    index: Index,
    task: str,
    *,
    budget: int = 8000,
    most: int = 8,
    source: bool = True,
    failures: Sequence[str] = (),
) -> Brief:
    """A plan of what to read for a task, written to fit in `budget` characters.

    Nothing is written about a file that was not chosen. A task that names
    a file the folder does not have is told so, because creating it is then
    the work, and a model told "not here" stops looking for it.

    `source` adds the numbered text of the chosen files: a named file whole
    when it fits, otherwise the most relevant line ranges. `failures` adds
    what the last run's checks said. A new-file task also gets a compact
    project map, so the model can see the conventions around the missing
    file instead of guessing them.
    """

    words = set(_tokens(task))
    named = _named(task)
    ranked: list[tuple[float, str, str]] = []
    for name, info in index.files.items():
        score, why = _score(index, name, info, words, named)
        if score > 0:
            ranked.append((score, name, why))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    chosen = ranked[:most]

    missing = [
        asked
        for asked in named
        if asked not in index.files
        and not any(name.endswith("/" + asked) for name in index.files)
    ]

    lines = [f"Task: {_short(task.strip(), 300)}"]
    # Named, not addressed: a model shown a path here copies it into a tool
    # call, which then cannot find the folder it is already standing in.
    lines.append(
        f"Folder: {Path(index.folder).resolve().name} ({len(index)} files indexed; "
        f"{sum(1 for f in index.files.values() if not f.is_test)} source files)"
    )
    lines.append('Every path below and in every tool call is relative to ".".')
    if chosen:
        lines.append("")
        lines.append("Where this task lives, most likely first:")
        for score, name, why in chosen:
            info = index.files[name]
            mark = ", a test file" if info.is_test else ""
            lines.append(f"- {name} ({info.lines} lines{mark}, score {score:.0f})")
            if why:
                lines.append(f"  chosen because {why}")
            lines.append(f"  declares: {_short(_describe(info, words), 240)}")
            spans = _spans(info, words)
            if not spans and name in named:
                # A file the task names is read whatever its symbols are
                # called: the start is enough to see how it is written.
                spans = [(1, min(max(info.lines, 1), 40))]
            if spans:
                where = ", ".join(f"{start}-{end}" for start, end in spans)
                lines.append(f"  read first: lines {where}")
        imported = sorted(
            {
                module
                for _, name, _ in chosen
                for module in index.files[name].imports
                if module
            }
        )
        if imported:
            lines.append("Their imports name: " + ", ".join(imported[:12]))
    else:
        lines.append("")
        lines.append(
            "No file in this folder speaks of the task's words. List the folder "
            "and read the files named below before writing."
        )
    if missing:
        lines.append("")
        lines.append(
            "Named in the task and not in this folder: " + ", ".join(missing[:6])
        )
    text = "\n".join(lines)
    sources: list[Source] = []
    if len(text) < budget:
        remaining = budget - len(text)
        failure_text = _failure_text(failures, remaining)
        if failure_text:
            text += failure_text
            remaining -= len(failure_text)
        if source and remaining > 0:
            for item, section in _source_sections(
                index, chosen, words, named, remaining
            ):
                text += section
                sources.append(item)
                remaining -= len(section)
                if remaining <= 0:
                    break
        if (not chosen or missing) and remaining > 80:
            project_map = _project_map(index, remaining)
            if project_map:
                text += project_map
    if len(text) > budget:
        text = _short(text, budget)
        # The numbered excerpts no longer describe what is shown.
        sources = []
    return Brief(
        text=text,
        files=tuple(name for _, name, _ in chosen),
        missing=tuple(missing),
        sources=tuple(sources),
    )


def compact(
    messages: Sequence[tuple[str, str]],
    budget: int,
    *,
    keep_first: int = 2,
    keep_last: int = 6,
) -> list[tuple[str, str]]:
    """A transcript cut down to `budget` characters, saying what went.

    The first messages are the instructions and the task; the last are the
    work in hand. What is between them is usually a series of reads whose
    value is in their conclusions, so each is replaced by one line naming
    who said it, how much, and how it began. Nothing is invented: the note
    is built from the text it replaces.
    """

    turns = [(role, text or "") for role, text in messages]
    if sum(len(text) for _, text in turns) <= budget:
        return turns
    head = turns[:keep_first]
    tail = turns[keep_last:] if keep_last else []
    middle = turns[len(head) : len(turns) - len(tail)] if tail else turns[len(head) :]
    note = [f"[left out: {len(middle)} earlier messages]"]
    for role, text in middle:
        note.append(
            f"  {role}: {len(text)} characters, begins {_short(text.strip(), 60)!r}"
        )
    kept = head + [("system", "\n".join(note))] + tail
    total = sum(len(text) for _, text in kept)
    if total > budget and kept:
        # The note is the cheapest thing to shorten; then each kept message
        # is cut to a fair share, keeping its beginning.
        if len(kept) > len(head) + len(tail):
            note_at = len(head)
            kept[note_at] = ("system", _short(kept[note_at][1], 600))
            total = sum(len(text) for _, text in kept)
        share = max(120, budget // max(1, len(kept)))
        kept = [(role, _short(text, share)) for role, text in kept]
        # Whatever the fair share left over is cut from the longest message
        # again, so the result is always within the budget it was given.
        while sum(len(text) for _, text in kept) > budget:
            longest = max(range(len(kept)), key=lambda at: len(kept[at][1]))
            role, text = kept[longest]
            if len(text) <= 40:
                break
            kept[longest] = (role, text[: max(20, len(text) - 80)] + "\n[...]")
    return kept


def as_json(index: Index, task: str, *, budget: int = 8000, most: int = 8) -> str:
    """The brief as JSON, for a program that would rather parse than read."""

    return json.dumps(brief(index, task, budget=budget, most=most).to_dict(), indent=2)
