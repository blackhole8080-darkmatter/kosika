"""Typed line-splice edits: validate the whole program before writing.

A model does not need to rewrite a 600-line file to add one branch. It can
name a span of whole lines and the text that replaces them. This module turns
that request into a preview and refuses it unless the result still parses,
checks with its imports, and survives the conservative formatter. Nothing is
written until `apply_edit` is called, and the file must still be the one the
preview was made from.

Line spans are one-indexed and include both ends. The replacement is text,
not a patch: it replaces every selected line, and the rest of the file is
left byte for byte.
"""

from __future__ import annotations

import difflib
import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .checker import CheckError
from .devtools import format_source
from .lexer import LexError, lex
from .modules import load_program
from .parser import ParseError, parse
from .project import ProjectError, read_project


class EditError(ValueError):
    """A splice cannot be made, or cannot be trusted once made."""


#: Declaration words a body selector may name. A call named `greet` is not
#: confused with `fn greet`, because only the word before it is considered.
_DECLARATION_WORDS = frozenset(
    {
        "fn",
        "workflow",
        "chain",
        "record",
        "agent",
        "tool",
        "model",
        "enum",
        "schema",
        "shape",
        "choice",
        "store",
    }
)


def body_span(source: str, name: str) -> tuple[int, int]:
    """The whole lines between a top-level declaration's braces.

    The parser's AST does not carry line numbers, so this walks the lexer's
    tokens: keyword, name, opening brace, then the matching closing brace.
    Only declarations at brace depth zero count, so a nested `fn` cannot be
    selected by name and silently changed. Strings and comments cannot
    confuse the walk because the lexer already removed or tokenized them. A
    declaration whose body is not on lines of its own is refused rather than
    guessed at.
    """

    tokens = [token for token in lex(source) if token.kind != "EOF"]
    depth = 0
    for index, token in enumerate(tokens):
        if token.kind == "SYMBOL":
            if token.value == "{":
                depth += 1
            elif token.value == "}":
                depth -= 1
            continue
        if depth != 0:
            continue
        if token.kind != "IDENT" or token.value not in _DECLARATION_WORDS:
            continue
        if index + 1 >= len(tokens):
            continue
        named = tokens[index + 1]
        if named.kind != "IDENT" or named.value != name:
            continue
        opening = next(
            (
                position
                for position in range(index + 2, len(tokens))
                if tokens[position].kind == "SYMBOL" and tokens[position].value == "{"
            ),
            None,
        )
        if opening is None:
            raise EditError(f"{name!r} has no body")
        depth = 0
        closing = None
        for position in range(opening, len(tokens)):
            current = tokens[position]
            if current.kind != "SYMBOL":
                continue
            if current.value == "{":
                depth += 1
            elif current.value == "}":
                depth -= 1
                if depth == 0:
                    closing = position
                    break
        if closing is None:
            raise EditError(f"{name!r} has no closing brace")
        start = tokens[opening].line + 1
        end = tokens[closing].line - 1
        if end < start:
            raise EditError(
                f"The body of {name!r} does not occupy whole lines; use --lines"
            )
        return start, end
    raise EditError(f"No declaration named {name!r} at the top level")


@dataclass(frozen=True)
class EditPreview:
    """One checked splice, before and after, waiting to be applied."""

    path: Path
    start: int
    end: int
    before: str
    after: str
    diff: str

    @property
    def before_hash(self) -> str:
        return hashlib.sha256(self.before.encode("utf-8")).hexdigest()

    @property
    def after_hash(self) -> str:
        return hashlib.sha256(self.after.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "start": self.start,
            "end": self.end,
            "before_hash": self.before_hash,
            "after_hash": self.after_hash,
            "diff": self.diff,
        }


def _read(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise EditError(f"Cannot read {path}: {exc}") from exc


def _nearest_project_root(folder: Path) -> Path:
    """The closest folder at or above this one holding a project file."""

    current = folder
    while True:
        if (current / "kosika.toml").is_file():
            return current
        parent = current.parent
        if parent == current:
            return folder
        current = parent


def _resolve(path: str | Path, root: str | Path | None) -> tuple[Path, Path]:
    """The file and the folder it may be edited inside.

    Without an explicit root, a file in `src/lib` still belongs to the
    project whose `kosika.toml` is above it, not only to `src/lib`. The
    nearest project root wins, so a nested project can have its own entry.
    """

    wanted = Path(path)
    try:
        resolved = wanted.resolve(strict=True)
    except OSError as exc:
        raise EditError(f"There is no file at {wanted}") from exc
    if root is not None:
        try:
            boundary = Path(root).resolve(strict=True)
        except OSError as exc:
            raise EditError(f"There is no folder at {root}") from exc
    else:
        boundary = _nearest_project_root(resolved.parent)
    if not boundary.is_dir():
        raise EditError(f"{boundary} is not a folder")
    if not resolved.is_relative_to(boundary):
        raise EditError(f"{resolved} is outside {boundary}")
    if not resolved.is_file():
        raise EditError(f"{resolved} is not a file")
    if resolved.suffix != ".kos":
        raise EditError("A typed edit is for a .kos file")
    return resolved, boundary


def _changed_span(before: str, after: str, path: Path) -> str:
    """The unified diff of one checked splice."""

    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"a/{path.name}",
            tofile=f"b/{path.name}",
        )
    )


def plan_body_edit(
    path: str | Path,
    name: str,
    replacement: str,
    *,
    root: str | Path | None = None,
    expected: str | None = None,
) -> EditPreview:
    """Plan a splice into the whole-line body of a named declaration."""

    resolved, boundary = _resolve(path, root)
    source = _read(resolved)
    try:
        start, end = body_span(source, name)
    except LexError as exc:
        raise EditError(f"The file does not lex: {exc}") from exc
    return plan_edit(
        resolved, start, end, replacement, root=boundary, expected=expected
    )


def plan_edit(
    path: str | Path,
    start: int,
    end: int,
    replacement: str,
    *,
    root: str | Path | None = None,
    expected: str | None = None,
) -> EditPreview:
    """Plan a whole-line splice, or refuse it before anything is written.

    A replacement without a final newline gets one when it is not empty, so a
    splice cannot accidentally join the next line onto the last replacement
    line. `expected`, when given, is parsed and must have the same AST as the
    result: it is how a caller says what it meant to produce, separately from
    the bytes it produced.
    """

    resolved, boundary = _resolve(path, root)
    before = _read(resolved)
    lines = before.splitlines(keepends=True)
    if not lines:
        raise EditError("There are no lines to replace in an empty file")
    if start < 1 or end < start or end > len(lines):
        raise EditError(
            f"Lines {start}-{end} are not inside this file's {len(lines)} line(s)"
        )
    # Keep the file's newline convention. Text read on Windows may arrive as
    # CRLF even when the file is LF; a splice must not mix the two.
    newline = "\r\n" if "\r\n" in before else "\n"
    addition = replacement.replace("\r\n", "\n").replace("\r", "\n")
    if addition and not addition.endswith("\n"):
        addition += "\n"
    addition = addition.replace("\n", newline)
    prefix = "".join(lines[: start - 1])
    suffix = "".join(lines[end:])
    after = prefix + addition + suffix
    if after == before:
        raise EditError(f"Lines {start}-{end} already say exactly that")

    try:
        parse(before)
        after_ast = parse(after)
    except (LexError, ParseError) as exc:
        raise EditError(f"The edit does not parse: {exc}") from exc
    if expected is not None:
        try:
            intended = parse(expected)
        except (LexError, ParseError) as exc:
            raise EditError(f"The expected program does not parse: {exc}") from exc
        if intended != after_ast:
            raise EditError("The edit does not have the expected AST")
    try:
        formatted = format_source(after)
        if format_source(formatted) != formatted:
            raise EditError("The formatter is not idempotent for this edit")
        if parse(formatted) != after_ast:
            raise EditError("The formatter would change the meaning of this edit")
    except EditError:
        raise
    except (LexError, ParseError, ValueError) as exc:
        raise EditError(f"The edit does not survive the formatter: {exc}") from exc

    try:
        # The edited module is checked on its own, then the project's entry is
        # checked when there is one, because a module can stay valid while an
        # importer that names its old shape stops checking.
        load_program(resolved, root=boundary, source_overrides={resolved: after})
        try:
            project = read_project(boundary)
        except ProjectError:
            project = None
        if project is not None:
            entry = (boundary / project.entry).resolve()
            if entry != resolved:
                load_program(entry, root=boundary, source_overrides={resolved: after})
    except (CheckError, OSError, UnicodeError, ValueError, TypeError) as exc:
        raise EditError(f"The edit does not check: {exc}") from exc

    diff = _changed_span(before, after, resolved)
    return EditPreview(
        path=resolved,
        start=start,
        end=end,
        before=before,
        after=after,
        diff=diff,
    )


def apply_edit(preview: EditPreview) -> Path:
    """Write a checked preview, refusing if the file moved under it."""

    current = _read(preview.path)
    if current != preview.before:
        raise EditError("The file changed after this preview; plan the edit again")
    write_bytes_atomic(preview.path, preview.after.encode("utf-8"))
    return preview.path


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Replace one file with bytes, or leave it exactly alone."""

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if hasattr(os, "chmod"):
            try:
                os.chmod(temporary, path.stat().st_mode)
            except OSError:
                pass
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def to_text(preview: EditPreview) -> str:
    """The preview as a person reads it."""

    return "\n".join(
        (
            f"Edit    {preview.path}",
            f"Lines   {preview.start}-{preview.end}",
            f"Before  sha256:{preview.before_hash[:16]}",
            f"After   sha256:{preview.after_hash[:16]}",
            "",
            preview.diff.rstrip(),
        )
    )
