"""A write-ahead journal for checked file edits.

An edit is applied atomically, but two files cannot be replaced atomically
together. The journal records the text before and after each write before the
write starts, so an interrupted change set can be put back exactly as it was.
It is deliberately small: a person can read it, and `recover` can tell whether
the file on disk is still the one the journal wrote.

The normal lifecycle for one change is:

    journal.record(preview)
    apply_edit(preview)
    journal.finish_all()

`record` writes the journal first. If the process stops before `finish_all`,
the journal is left pending and `recover` restores the before text.

A change set belongs to one session, and the journal records which. A second
session cannot add to it, and finishing another session's set leaves it where
it is, so neither can commit or delete the other's entries. A lock folder
beside the journal makes one change's read and write take turns.
"""

from __future__ import annotations

import json
import secrets
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from .edit import EditError, EditPreview, _nearest_project_root, write_bytes_atomic


class FileJournalError(EditError):
    """A journal cannot be read, trusted, or recovered."""


#: How long a writer waits for another session's momentary lock, and how old
#: a lock folder must be before its writer is taken to have died holding it.
LOCK_WAIT_SECONDS = 5.0
LOCK_STALE_SECONDS = 30.0


@contextmanager
def _locked(path: Path) -> Iterator[None]:
    """Holds PATH.lock, a folder, while the journal is read and written.

    Making a folder is atomic on every system, so two sessions take turns
    instead of each reading the same entries and writing back only its own.
    The lock is held for one read-and-write, never for a whole session: a
    coder that stops mid-turn must not keep `recover` out.
    """

    lock = path.with_name(path.name + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    while True:
        try:
            lock.mkdir()
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > LOCK_STALE_SECONDS:
                    lock.rmdir()
                    continue
            except OSError:
                pass
            if time.monotonic() > deadline:
                raise FileJournalError(
                    f"{path} is being changed by another session; try again when it finishes"
                ) from None
            time.sleep(0.02)
    try:
        yield
    finally:
        try:
            lock.rmdir()
        except OSError:
            pass


@dataclass(frozen=True)
class Recovery:
    """What `recover` found and did."""

    journal: Path
    paths: tuple[Path, ...]
    rolled_back: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "journal": str(self.journal),
            "rolled_back": self.rolled_back,
            "paths": [str(path) for path in self.paths],
        }

    def to_text(self) -> str:
        if not self.rolled_back:
            return f"Nothing to restore: every pending file was already in place ({self.journal})"
        lines = [f"Recovered {len(self.paths)} edit(s) from {self.journal}"]
        lines.extend(f"Restored {path}" for path in self.paths)
        return "\n".join(lines)


def _read(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise FileJournalError(f"Cannot read {path}: {exc}") from exc


def default_journal(file: str | Path) -> Path:
    """The journal beside the project that owns a file.

    A file's nearest `kosika.toml` is the project; a file outside one uses its
    own folder. Keeping this under `.kosika` means it is ignored by the coder's
    file index and is not mistaken for project source.
    """

    wanted = Path(file)
    if wanted.is_file():
        folder = wanted.parent
    else:
        folder = Path.cwd()
        # A coder can keep its own journal below a project folder. When that
        # local journal is the one waiting, recovering from that folder means
        # this file, not the enclosing project's journal.
        local = folder / ".kosika" / "edit" / "journal.json"
        if local.is_file():
            return local
    root = _nearest_project_root(folder)
    return root / ".kosika" / "edit" / "journal.json"


class FileJournal:
    """One change set's before-and-after text, written before it is applied."""

    def __init__(self, path: str | Path, *, root: str | Path | None = None):
        self.path = Path(path).resolve()
        self.root = Path(root).resolve() if root is not None else None
        #: Which change set this is. The journal records it, so another
        #: session can tell that the pending set is not its own.
        self.session = secrets.token_hex(16)

    @classmethod
    def beside(cls, file: str | Path, *, root: str | Path | None = None) -> FileJournal:
        """A journal beside the project that owns `file`."""

        resolved = Path(file).resolve()
        boundary = (
            Path(root).resolve()
            if root is not None
            else _nearest_project_root(resolved.parent)
        )
        return cls(boundary / ".kosika" / "edit" / "journal.json", root=boundary)

    def _load(self) -> dict[str, Any] | None:
        if not self.path.exists():
            return None
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise FileJournalError(f"Cannot read journal {self.path}: {exc}") from exc
        if not isinstance(value, dict) or value.get("version") != 1:
            raise FileJournalError(f"{self.path} is not a version 1 edit journal")
        root = value.get("root")
        entries = value.get("entries")
        if not isinstance(root, str) or not isinstance(entries, list):
            raise FileJournalError(f"{self.path} is not a valid edit journal")
        for entry in entries:
            if not isinstance(entry, dict) or any(
                not isinstance(entry.get(name), str)
                for name in ("path", "before", "after")
            ):
                raise FileJournalError(f"{self.path} has an invalid entry")
            if "existed" in entry and not isinstance(entry["existed"], bool):
                raise FileJournalError(f"{self.path} has an invalid entry")
        if "session" in value and not isinstance(value["session"], str):
            raise FileJournalError(f"{self.path} has an invalid session")
        return value

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        encoded = (
            json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8")
        write_bytes_atomic(self.path, encoded)

    def record(self, preview: EditPreview) -> None:
        """Write the before and after text, before the file is touched."""

        self._append(preview.path, preview.before, preview.after)

    def record_text(self, file: str | Path, before: str | None, after: str) -> None:
        """Record a whole-file write, including the creation of a new file."""

        self._append(Path(file), before, after)

    def _append(
        self,
        file: str | Path,
        before: str | None,
        after: str,
    ) -> None:
        target = Path(file).resolve()
        boundary = (
            self.root if self.root is not None else _nearest_project_root(target.parent)
        )
        try:
            relative = target.relative_to(boundary)
        except ValueError as exc:
            raise FileJournalError(
                f"{file} is outside the journal's project {boundary}"
            ) from exc
        # The check, the read and the write happen under one lock: two
        # sessions reading the same entries would otherwise each write back
        # only its own, losing the other's before and after text.
        with _locked(self.path):
            current = None if not target.exists() else _read(target)
            if current != before:
                raise FileJournalError(
                    f"{target} changed after this preview; plan the edit again"
                )
            existing = self._load()
            entries: list[dict[str, Any]] = []
            if existing is not None:
                if existing["root"] != str(boundary):
                    raise FileJournalError(
                        f"{self.path} belongs to {existing['root']}, not {boundary}"
                    )
                # A change set is one session's: adding to another's would
                # let either finish commit or delete the other's entries.
                if existing.get("session") != self.session:
                    raise FileJournalError(
                        f"{self.path} holds a change set from another session; "
                        "run `kosika edit recover` before editing again"
                    )
                entries = list(existing["entries"])
            entry = {
                "path": relative.as_posix(),
                "before": before or "",
                "after": after,
                "existed": before is not None,
            }
            self._save(
                {
                    "version": 1,
                    "root": str(boundary),
                    "session": self.session,
                    "entries": [*entries, entry],
                }
            )

    def pending(self) -> tuple[Path, ...]:
        """Files a stopped change set still has to put back, if any."""

        data = self._load()
        if data is None:
            return ()
        root = Path(data["root"])
        return tuple((root / entry["path"]).resolve() for entry in data["entries"])

    def finish_all(self) -> None:
        """Commit every pending entry in this change set.

        Another session's change set is left where it is: it is that
        session's to finish, or a person's to recover.
        """

        with _locked(self.path):
            data = self._load()
            if data is None or data.get("session") != self.session:
                return
            self.path.unlink(missing_ok=True)

    def recover(self) -> Recovery:
        """Put back every pending entry, refusing if any file moved since."""

        with _locked(self.path):
            data = self._load()
            if data is None:
                raise FileJournalError(
                    f"Nothing to recover: no edit journal at {self.path}"
                )
            root = Path(data["root"]).resolve()
            entries = data["entries"]
            restored: list[Path] = []
            for entry in reversed(entries):
                target = (root / entry["path"]).resolve()
                if target != root and root not in target.parents:
                    raise FileJournalError(
                        f"Journal entry leaves its project: {target}"
                    )
                existed = entry.get("existed", True)
                if not existed:
                    if not target.exists():
                        continue
                    current = _read(target)
                    if current != entry["after"]:
                        raise FileJournalError(
                            f"{target} changed after the journal was written; refusing "
                            "to remove it"
                        )
                    target.unlink()
                    restored.append(target)
                    continue
                current = _read(target)
                if current == entry["before"]:
                    continue
                if current != entry["after"]:
                    raise FileJournalError(
                        f"{target} changed after the journal was written; refusing to "
                        "overwrite it"
                    )
                write_bytes_atomic(target, entry["before"].encode("utf-8"))
                restored.append(target)
            self.path.unlink(missing_ok=True)
            return Recovery(
                journal=self.path, paths=tuple(restored), rolled_back=bool(restored)
            )
