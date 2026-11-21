from __future__ import annotations

import copy
import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from kosika import cli
from kosika.mayaos import Maya
from kosika.model_artifacts import MAX_BYTES, KosikaArtifactStore
from kosika.modules import load_program
from kosika.run_results import write_run_result_json
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/virtual_models/tiny_char_model.kos"
FIXTURE = ROOT / "examples/virtual_models/tiny_char_model.artifact.json"


class ArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = KosikaArtifactStore(self.root)
        self.artifact = json.loads(FIXTURE.read_text(encoding="utf-8"))["result"]
        self.export = self.root / "export.json"
        self.write_export(self.artifact)

    def write_export(self, artifact: dict) -> None:
        write_run_result_json(
            self.export, load_program(SOURCE), "main", {"input": {}}, artifact
        )

    def register(self) -> str:
        return self.store.register("tiny", self.export, SOURCE)

    def test_library_supports_a_developers_own_main_workflow(self) -> None:
        entry = self.root / "custom.kos"
        entry.write_text(
            'import "std/tiny_char_model.kos"\n'
            "workflow main(input: ModelArtifact) -> ModelArtifact {\n"
            "  result = tl_validate_artifact(input)\n}\n",
            encoding="utf-8",
        )
        result = run(load_program(entry), "main", None, inputs={"input": self.artifact})
        self.assertEqual(result, self.artifact)

    def test_registration_loading_sampling_and_redacted_maya_inventory(self) -> None:
        digest = self.register()
        self.assertEqual(self.store.load("tiny"), self.artifact)
        self.assertEqual(self.store.sample("tiny"), {"generated": "abababab"})
        maya = Maya(models_root=self.root, settings=self.root / "maya.json")
        inventory = maya.model_inventory()
        self.assertEqual(inventory["problem_count"], 0)
        self.assertEqual(inventory["models"][0]["digest"], digest)
        self.assertEqual(inventory["models"][0]["kind"], "kosika-artifact")
        rendered = json.dumps(inventory)
        for private in ("weights", "biases", str(self.root), "source_program_hash"):
            self.assertNotIn(private, rendered)

    def test_export_tampering_and_source_identity_fail_before_storage(self) -> None:
        for change in ("result", "program_hash", "duplicate", "nonfinite"):
            with self.subTest(change=change):
                self.write_export(self.artifact)
                text = self.export.read_text(encoding="utf-8")
                payload = json.loads(text)
                if change == "result":
                    payload["result"]["model"]["seed"] = 90
                    text = json.dumps(payload)
                elif change == "program_hash":
                    payload["program_hash"] = "0" * 64
                    text = json.dumps(payload)
                elif change == "nonfinite":
                    payload["result"]["model"]["seed"] = float("inf")
                    text = json.dumps(payload)
                else:
                    text = text.replace(
                        '"schema":', '"schema":"duplicate","schema":', 1
                    )
                self.export.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.register()
                self.assertFalse((self.store.root / "tiny/active.json").exists())

    def test_kosika_refuses_invalid_policy_evidence_even_with_new_export_hash(
        self,
    ) -> None:
        original = self.register()
        cases = []
        for field, wrong in (("artifact_schema", "wrong"),):
            bad = copy.deepcopy(self.artifact)
            bad[field] = wrong
            cases.append(bad)
        for field, changed in (
            ("passed", False),
            ("parameter_count", 43),
            ("generated", "wrong"),
            ("final_loss", 99),
        ):
            bad = copy.deepcopy(self.artifact)
            bad["evaluation"][field] = changed
            cases.append(bad)
        for field, value in (
            ("schema", "wrong"),
            ("alphabet", ["a", "a"]),
            ("rounds", 0),
        ):
            bad = copy.deepcopy(self.artifact)
            bad["model"][field] = value
            cases.append(bad)
        for index, bad in enumerate(cases):
            with self.subTest(index=index):
                self.write_export(bad)
                with self.assertRaises((ValueError, RuntimeError)):
                    self.register()
                self.assertEqual(self.store.active_digest("tiny"), original)

    def test_kosika_rejects_malformed_weights_and_unreproducible_sample(self) -> None:
        for change in ("row", "layers", "large", "zero", "boolean", "extra"):
            with self.subTest(change=change):
                bad = copy.deepcopy(self.artifact)
                layer = bad["model"]["net"]["layers"][0]
                if change == "row":
                    layer["weights"][0].pop()
                elif change == "layers":
                    bad["model"]["net"]["layers"].pop()
                elif change == "large":
                    layer["weights"][0][0] = 1001
                elif change == "boolean":
                    layer["weights"][0][0] = True
                elif change == "extra":
                    bad["model"]["surprise"] = 1
                else:
                    for item in bad["model"]["net"]["layers"]:
                        item["weights"] = [[0 for _ in row] for row in item["weights"]]
                        item["biases"] = [0 for _ in item["biases"]]
                self.write_export(bad)
                with self.assertRaises((ValueError, RuntimeError)):
                    self.register()

    def test_immutable_revision_tampering_is_refused_by_load_and_inventory(
        self,
    ) -> None:
        digest = self.register()
        revision = self.store.root / "tiny/revisions" / f"{digest}.json"
        revision.write_bytes(revision.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.store.load("tiny")
        models, problems = self.store.inventory()
        self.assertEqual(models, [])
        self.assertEqual(problems, 1)
        code, output, _ = self.call_cli("list-kosika")
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(output)["problem_count"], 1)

    def test_explicit_rollback_revalidates_existing_revision(self) -> None:
        first = self.register()
        changed = copy.deepcopy(self.artifact)
        changed["evaluation"]["note"] = "second revision for rollback test"
        self.write_export(changed)
        second = self.register()
        self.assertNotEqual(first, second)
        self.assertEqual(self.store.load("tiny"), changed)
        self.store.activate("tiny", first)
        self.assertEqual(self.store.load("tiny"), self.artifact)
        with self.assertRaises(OSError):
            self.store.activate("tiny", "0" * 64)
        self.assertEqual(self.store.active_digest("tiny"), first)

    def test_policy_pin_is_checked_even_when_snapshot_hash_is_recomputed(self) -> None:
        digest = self.register()
        path = self.store.root / "tiny/revisions" / f"{digest}.json"
        snapshot = json.loads(path.read_bytes())
        snapshot["policy_hash"] = "0" * 64
        data = json.dumps(snapshot).encode()
        modified = hashlib.sha256(data).hexdigest()
        (path.parent / f"{modified}.json").write_bytes(data)
        with self.assertRaisesRegex(ValueError, "pinned Kosika policy"):
            self.store.activate("tiny", modified)
        self.assertEqual(self.store.active_digest("tiny"), digest)

    def test_size_names_and_sampling_are_bounded(self) -> None:
        self.register()
        for prefix, tokens in (("a", -1), ("a", 129), ("a" * 129, 1), ("z", 1)):
            with self.subTest(prefix=prefix, tokens=tokens):
                with self.assertRaises((ValueError, RuntimeError)):
                    self.store.sample("tiny", prefix, tokens)
        for name in ("../outside", "..", "/tmp", "A"):
            with self.subTest(name=name):
                with self.assertRaises((ValueError, OSError)):
                    self.store.register(name, self.export, SOURCE)
        self.export.write_bytes(b" " * (MAX_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "256 KiB"):
            self.register()

    def call_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with (
            patch("sys.argv", ["kosika", "vmos", *args, "--root", str(self.root)]),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            code = cli.main()
        return code, out.getvalue(), err.getvalue()

    def test_local_cli_import_sample_list_and_rollback(self) -> None:
        code, output, error = self.call_cli(
            "import-kosika",
            "--name",
            "tiny",
            "--artifact",
            str(self.export),
            "--source",
            str(SOURCE),
        )
        self.assertEqual(code, 0, error)
        digest = json.loads(output)["digest"]
        code, output, error = self.call_cli("sample-kosika", "--name", "tiny")
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(output), {"generated": "abababab"})
        code, output, error = self.call_cli("list-kosika")
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(output)["models"][0]["digest"], digest)
        code, _, error = self.call_cli(
            "rollback-kosika", "--name", "tiny", "--digest", digest
        )
        self.assertEqual(code, 0, error)
        code, _, error = self.call_cli(
            "sample-kosika", "--name", "tiny", "--tokens", "999"
        )
        self.assertEqual(code, 2)
        self.assertIn("failed safely", error)
