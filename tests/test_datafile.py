"""The checked data file: a schema line, then rows that must fit it."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kosika import cli
from kosika.datafile import (
    DATA_SCHEMA,
    DataFileError,
    Header,
    header_for,
    read,
    verify,
    write,
)
from kosika.parser import parse

PROGRAM = """
record Note { id: Number title: Text done: Bool }
record In { }
record Out { ok: Bool }
fn build() -> Out { return { ok: true } }
workflow main(input: In) -> Out { out = build() }
"""


class DataFileTests(unittest.TestCase):
    def setUp(self):
        self.program = parse(PROGRAM)
        self.header = header_for(self.program, "Note")
        self.rows = [
            {"id": 1, "title": "Buy milk", "done": True},
            {"id": 2, "title": "Read the trace", "done": False},
        ]
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.file = Path(self._dir.name) / "notes.kosd"

    def seed(self, *rows):
        """A file whose header is right and whose rows are as given, unchecked."""

        lines = [self.header.line(), *[json.dumps(row) for row in rows]]
        self.file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.file

    def test_the_first_line_names_the_version_the_record_and_the_schema(self):
        value = json.loads(self.header.line())
        self.assertEqual(value["kosika"], DATA_SCHEMA)
        self.assertEqual(value["record"], "Note")
        self.assertEqual(sorted(value["schema"]["required"]), ["done", "id", "title"])

    def test_a_written_file_reads_back_the_same_rows(self):
        self.assertEqual(write(self.file, self.header, self.rows), 2)
        header, rows = read(self.file, schema=self.header.schema)
        self.assertEqual(header.record, "Note")
        self.assertEqual(rows, self.rows)

    def test_a_row_that_does_not_fit_names_its_line(self):
        self.seed(self.rows[0], {"id": 3, "title": "No done field"})
        with self.assertRaises(DataFileError) as caught:
            read(self.file)
        self.assertIn("line 3", str(caught.exception))
        self.assertIn("done", str(caught.exception))

    def test_an_extra_field_is_refused(self):
        self.seed({"id": 1, "title": "x", "done": True, "extra": 1})
        with self.assertRaises(DataFileError) as caught:
            read(self.file)
        self.assertIn("line 2", str(caught.exception))

    def test_a_wrong_type_is_refused(self):
        self.seed({"id": "one", "title": "x", "done": True})
        with self.assertRaises(DataFileError):
            read(self.file)

    def test_a_schema_line_that_drifted_from_the_program_is_refused(self):
        drifted = Header(
            record="Note",
            schema=dict(self.header.schema, properties={}, required=[]),
        )
        write(self.file, drifted, [])
        with self.assertRaises(DataFileError) as caught:
            read(self.file, schema=self.header.schema)
        self.assertIn("disagrees", str(caught.exception))

    def test_the_header_must_name_the_record_that_was_asked_for(self):
        write(self.file, self.header, self.rows)
        with self.assertRaises(DataFileError) as caught:
            read(self.file, record="Other")
        self.assertIn("Other", str(caught.exception))

    def test_a_file_that_starts_with_a_row_is_refused(self):
        self.file.write_text(json.dumps(self.rows[0]) + "\n", encoding="utf-8")
        with self.assertRaises(DataFileError) as caught:
            read(self.file)
        self.assertIn("first line", str(caught.exception))

    def test_an_empty_file_is_refused(self):
        self.file.write_text("", encoding="utf-8")
        with self.assertRaises(DataFileError):
            read(self.file)

    def test_a_blank_line_is_not_a_row(self):
        self.file.write_text(
            self.header.line() + "\n\n" + json.dumps(self.rows[0]) + "\n",
            encoding="utf-8",
        )
        with self.assertRaises(DataFileError) as caught:
            read(self.file)
        self.assertIn("blank line", str(caught.exception))

    def test_text_is_written_as_utf8_rather_than_escaped(self):
        write(self.file, self.header, [{"id": 1, "title": "café", "done": False}])
        self.assertIn("café", self.file.read_text(encoding="utf-8"))
        _, rows = read(self.file)
        self.assertEqual(rows[0]["title"], "café")

    def test_a_refused_row_writes_nothing_at_all(self):
        with self.assertRaises(DataFileError):
            write(self.file, self.header, [self.rows[0], {"id": "nope"}])
        self.assertFalse(self.file.exists())

    def test_verify_reports_instead_of_raising(self):
        self.seed({"id": 1, "title": "x"})
        report = verify(self.file)
        self.assertFalse(report["ok"])
        self.assertIn("line 2", report["problems"][0])

        write(self.file, self.header, self.rows)
        report = verify(self.file, schema=self.header.schema, record="Note")
        self.assertTrue(report["ok"])
        self.assertEqual(report["rows"], 2)
        self.assertEqual(report["record"], "Note")


class DataCommandTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        root = Path(self._dir.name)
        self.program = root / "main.kos"
        self.program.write_text(PROGRAM, encoding="utf-8")
        self.file = root / "notes.kosd"
        header = header_for(parse(PROGRAM), "Note")
        write(
            self.file,
            header,
            [{"id": 1, "title": "Buy milk", "done": True}],
        )

    def tell(self, argv):
        output, errors = io.StringIO(), io.StringIO()
        with (
            patch("sys.argv", ["kosika", *argv]),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(errors),
        ):
            code = cli.main()
        return code, output.getvalue(), errors.getvalue()

    def test_a_file_that_fits_its_program_passes(self):
        code, out, _ = self.tell(
            [
                "data",
                "check",
                str(self.file),
                "--program",
                str(self.program),
                "--record",
                "Note",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("OK:", out)
        self.assertIn("1 rows of Note", out)

    def test_a_doctored_row_is_refused_and_named(self):
        self.file.write_text(
            self.file.read_text(encoding="utf-8")
            + json.dumps({"id": 2, "title": "no done field"})
            + "\n",
            encoding="utf-8",
        )
        code, _, err = self.tell(["data", "check", str(self.file)])
        self.assertEqual(code, 2)
        self.assertIn("line 3", err)

    def test_json_output_is_machine_readable(self):
        code, out, _ = self.tell(["data", "check", str(self.file), "--json"])
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertTrue(report["ok"])
        self.assertEqual(report["rows"], 1)

    def test_a_program_without_a_record_is_refused(self):
        code, _, err = self.tell(
            ["data", "check", str(self.file), "--program", str(self.program)]
        )
        self.assertEqual(code, 2)
        self.assertIn("--record", err)

    def test_a_record_the_program_does_not_declare_is_refused(self):
        code, _, err = self.tell(
            [
                "data",
                "check",
                str(self.file),
                "--program",
                str(self.program),
                "--record",
                "Other",
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("Other", err)


if __name__ == "__main__":
    unittest.main()
