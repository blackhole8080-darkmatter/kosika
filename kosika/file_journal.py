"""A write-ahead journal for checked file edits.

An edit is applied atomically, but two files cannot be replaced atomically
together. The journal records the text before and after each write before the
write starts, so an interrupted change set can be put back exactly as it was.
It is deliberately small: a person can read it, and `recover` can tell whether
the file on disk is still the one the journal wrote.

The normal lifecycle for one change is:

    journal.record(preview)
    apply_edit(preview)
    journal.finish(preview)

`record` writes the journal first. If the process stops between the file write
and `finish`, the journal is left pending and `recover` restores the before
text. A journal whose entries are all finished is removed and is never rolled
back.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .edit import EditError, EditPreview, _nearest_project_root


class FileJournalError(EditError):
    """A journal cannot be read, trusted, or recovered."""


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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
            return f"Nothing to recover: {self.journal} holds a completed change set"
        lines = [f"Recovered {len(self.paths)} edit(s) from {self.journal}"]
        lines.extend(f"Restored {path}" for path in self.paths)
        return "\n".join(lines)


def _read(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise FileJournalError(f"Cannot read {path}: {exc}") from exc


def _write_atomic(path: Path, data: bytes) -> None:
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
                for name in ("path", "before", "after", "before_hash", "after_hash")
            ):
                raise FileJournalError(f"{self.path} has an invalid entry")
            if entry.get("state") not in {"pending", "done"}:
                raise FileJournalError(f"{self.path} has an invalid entry state")
            if "existed" in entry and not isinstance(entry["existed"], bool):
                raise FileJournalError(f"{self.path} has an invalid entry")
        return value

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        encoded = (
            json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8")
        _write_atomic(self.path, encoded)

    def record(self, preview: EditPreview) -> None:
        """Write the before and after text, before the file is touched."""

        self._append(
            preview.path,
            preview.before,
            preview.after,
            preview.before_hash,
            preview.after_hash,
        )

    def record_text(self, file: str | Path, before: str | None, after: str) -> None:
        """Record a whole-file write, including the creation of a new file."""

        self._append(
            Path(file),
            before,
            after,
            _hash(before) if before is not None else "",
            _hash(after),
        )

    def _append(
        self,
        file: str | Path,
        before: str | None,
        after: str,
        before_hash: str,
        after_hash: str,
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
            entries = list(existing["entries"])
            if any(entry["state"] == "done" for entry in entries):
                raise FileJournalError(
                    f"{self.path} holds a completed change set; run kosika edit recover"
                )
        entry = {
            "path": relative.as_posix(),
            "before": before or "",
            "after": after,
            "before_hash": before_hash,
            "after_hash": after_hash,
            "existed": before is not None,
            "state": "pending",
        }
        self._save(
            {
                "version": 1,
                "root": str(boundary),
                "entries": [*entries, entry],
            }
        )

    def finish(self, preview: EditPreview) -> None:
        """Mark one recorded write complete, removing a fully finished journal."""

        data = self._load()
        if data is None:
            raise FileJournalError(f"No edit journal at {self.path}")
        entries = data["entries"]
        try:
            relative = preview.path.resolve().relative_to(Path(data["root"]))
        except ValueError as exc:
            raise FileJournalError(
                f"{preview.path} is outside the journal's project"
            ) from exc
        found = False
        for entry in reversed(entries):
            if (
                entry["state"] == "pending"
                and entry["path"] == relative.as_posix()
                and entry["after_hash"] == preview.after_hash
            ):
                entry["state"] = "done"
                found = True
                break
        if not found:
            raise FileJournalError(
                f"No pending entry for {preview.path} in {self.path}"
            )
        if all(entry["state"] == "done" for entry in entries):
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
            return
        self._save(data)

    def pending(self) -> tuple[Path, ...]:
        """Files a stopped change set still has to put back, if any."""

        data = self._load()
        if data is None:
            return ()
        entries = data["entries"]
        if all(entry["state"] == "done" for entry in entries):
            self.path.unlink(missing_ok=True)
            return ()
        if any(entry["state"] == "done" for entry in entries):
            raise FileJournalError(
                "The journal has both completed and pending edits; recover the "
                "pending files by hand."
            )
        root = Path(data["root"])
        return tuple((root / entry["path"]).resolve() for entry in entries)

    def finish_all(self) -> None:
        """Commit every pending entry in this change set."""

        data = self._load()
        if data is None:
            return
        for entry in data["entries"]:
            entry["state"] = "done"
        self.path.unlink(missing_ok=True)

    def recover(self) -> Recovery:
        """Put back every pending entry, refusing if any file moved since."""

        data = self._load()
        if data is None:
            raise FileJournalError(
                f"Nothing to recover: no edit journal at {self.path}"
            )
        root = Path(data["root"]).resolve()
        entries = data["entries"]
        if all(entry["state"] == "done" for entry in entries):
            self.path.unlink(missing_ok=True)
            return Recovery(journal=self.path, paths=(), rolled_back=False)
        if any(entry["state"] == "done" for entry in entries):
            raise FileJournalError(
                "The journal has both completed and pending edits; refusing a partial "
                "rollback. Restore the pending files by hand."
            )
        restored: list[Path] = []
        for entry in reversed(entries):
            target = (root / entry["path"]).resolve()
            if target != root and root not in target.parents:
                raise FileJournalError(f"Journal entry leaves its project: {target}")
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
            _write_atomic(target, entry["before"].encode("utf-8"))
            restored.append(target)
        self.path.unlink(missing_ok=True)
        return Recovery(
            journal=self.path, paths=tuple(restored), rolled_back=bool(restored)
        )
