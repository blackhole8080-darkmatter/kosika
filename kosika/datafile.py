"""A data file a program can check: a schema line, then one JSON object a line.

JSON never says what a file is supposed to hold, so a reader trusts every row
it gets. JSONL says even less: the first line is a row like any other, and a
truncated file is indistinguishable from a complete one.

Kosika's answer is the one it gives everywhere else: declare the shape, then
refuse what does not fit.

    {"kosika": "kosika.data/v1", "record": "Note", "schema": {...}}
    {"done": true, "id": 1, "title": "Buy milk"}
    {"done": false, "id": 2, "title": "Read the trace"}

The first line is the schema: the version, the record's name, and the JSON
schema that the program's `record Note { ... }` compiles to (`schema.py`).
Every line after it is validated against that schema before the caller sees
it, and a row that does not fit is refused with its line number and the field,
so a bad file names the row rather than the file.

This is not a new grammar. It is JSON, with JSONL's one-object-a-line layout,
and one line of metadata the language can check. Any tool that reads JSONL
still reads the file; a Kosika program gets the guarantee JSON never made.

    from .datafile import header_for, read
    header = header_for(program, "Note")     # from the record's declaration
    header, rows = read("notes.kosd", schema=header.schema)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from .schema import SchemaValidationError, schema_for_record, schemas_equal, validate

#: What the first line says it is. A reader refuses any other version.
DATA_SCHEMA = "kosika.data/v1"


class DataFileError(ValueError):
    """A data file cannot be written or read, in words a person can act on."""


@dataclass(frozen=True)
class Header:
    """What a data file says it holds: one record's schema, versioned."""

    record: str
    schema: dict[str, Any]

    def line(self) -> str:
        """The first line, exactly as it is written."""

        return json.dumps(
            {"kosika": DATA_SCHEMA, "record": self.record, "schema": self.schema},
            sort_keys=True,
            ensure_ascii=False,
        )


def header_for(program: Any, record_name: str) -> Header:
    """The schema line for a record a checked program declares."""

    return Header(record=record_name, schema=schema_for_record(program, record_name))


def _header_of(line: str, where: str) -> Header:
    try:
        value = json.loads(line)
    except json.JSONDecodeError as exc:
        raise DataFileError(
            f"{where}: the first line is not JSON ({exc.msg}), and a data file "
            "begins with its schema line"
        ) from exc
    if not isinstance(value, dict):
        raise DataFileError(
            f"{where}: the first line must be the schema line, a JSON object"
        )
    version = value.get("kosika")
    if version != DATA_SCHEMA:
        raise DataFileError(
            f"{where}: the first line is not a {DATA_SCHEMA} schema line "
            f"(it says kosika: {version!r})"
        )
    record = value.get("record")
    if not isinstance(record, str) or not record.strip():
        raise DataFileError(f"{where}: the schema line names no record")
    schema = value.get("schema")
    if not isinstance(schema, dict):
        raise DataFileError(f"{where}: the schema line holds no schema object")
    return Header(record=record, schema=schema)


def _row_of(value: Any, index: int) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise DataFileError(
            f"line {index}: a row must be a JSON object, not {type(value).__name__}"
        )
    return value


def read(
    path: Path | str,
    *,
    schema: Optional[Mapping[str, Any]] = None,
    record: Optional[str] = None,
) -> tuple[Header, list[dict[str, Any]]]:
    """Read a data file, validating every row against its schema line.

    When `schema` is given (the program's own record), a schema line that
    disagrees is refused: a file whose header drifted from the declaration is
    not silently read with the file's version of the truth. When `record` is
    given, the header must name that record.
    """

    where = str(path)
    text = Path(path).read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines:
        raise DataFileError(
            f"{where}: the file is empty, and a data file begins with its schema line"
        )
    header = _header_of(lines[0], where)
    if record is not None and header.record != record:
        raise DataFileError(
            f"{where}: the file says its rows are {header.record!r}, not {record!r}"
        )
    if schema is not None and not schemas_equal(header.schema, schema):
        raise DataFileError(
            f"{where}: the schema line disagrees with the record "
            f"{header.record!r} this program declares"
        )
    rows: list[dict[str, Any]] = []
    for index, line in enumerate(lines[1:], start=2):
        if not line.strip():
            raise DataFileError(f"line {index}: a blank line is not a row")
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise DataFileError(f"line {index}: not JSON ({exc.msg})") from exc
        row = _row_of(value, index)
        try:
            validate(row, header.schema)
        except SchemaValidationError as exc:
            raise DataFileError(
                f"line {index}: does not fit {header.record}: {exc}"
            ) from exc
        rows.append(row)
    return header, rows


def write(
    path: Path | str,
    header: Header,
    rows: Iterable[Mapping[str, Any]],
) -> int:
    """Write the schema line and the rows, or write nothing at all.

    Every row is validated before the file is touched, so a refused row leaves
    no half-written file behind.
    """

    lines = [header.line()]
    count = 0
    for index, row in enumerate(rows, start=2):
        if not isinstance(row, Mapping):
            raise DataFileError(
                f"line {index}: a row must be a record, not {type(row).__name__}"
            )
        try:
            validate(dict(row), header.schema)
        except SchemaValidationError as exc:
            raise DataFileError(
                f"line {index}: does not fit {header.record}: {exc}"
            ) from exc
        try:
            lines.append(
                json.dumps(
                    dict(row), sort_keys=True, ensure_ascii=False, allow_nan=False
                )
            )
        except ValueError as exc:
            raise DataFileError(
                f"line {index}: cannot be written as JSON ({exc})"
            ) from exc
        count += 1
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return count


def verify(
    path: Path | str,
    *,
    schema: Optional[Mapping[str, Any]] = None,
    record: Optional[str] = None,
) -> dict[str, Any]:
    """Read the file and report what is wrong with it, without raising."""

    report: dict[str, Any] = {
        "file": str(path),
        "record": record,
        "rows": 0,
        "ok": True,
        "problems": [],
    }
    try:
        header, rows = read(path, schema=schema, record=record)
    except (DataFileError, OSError, UnicodeError) as exc:
        report["ok"] = False
        report["problems"] = [str(exc)]
        return report
    report["record"] = header.record
    report["rows"] = len(rows)
    return report
