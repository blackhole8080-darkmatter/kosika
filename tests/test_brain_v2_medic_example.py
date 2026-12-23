"""Independent expected classification and evidence-line checks for mixed logs."""
import json
from pathlib import Path
from random import Random

from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1] / "examples"

SAMPLES = [
    ("E   ModuleNotFoundError: no package", "missing_module"),
    ("ImportError: name not found", "import_error"),
    ("PermissionError: file wasn't readable", "permission_denied"),
    ("subprocess.TimeoutExpired: test exceeded allowed time", "test_timeout"),
    ("E   assert 4 == 5", "assertion_failed"),
    ("Check failed: field type mismatch", "kosika_check_failed"),
    ("--- FAIL: TestWidget (0.00s)", "go_test_failed"),
    ("    raise AssertionError: shown as code, not a result", None),
    ("assert 4 == 5", None),
    ("AssertionErrorCount: 0", None),
    ("note: log contains PermissionError: in prose", None),
    ("note: this report may be incomplete", None),
]


def test_shuffled_evidence_keeps_classifications_and_line_numbers():
    rng = Random(267)
    program = load_program(ROOT / "brain_v2.kos")
    for i in range(48):
        case = rng.sample(SAMPLES, rng.randint(1, len(SAMPLES)))
        status = i % 2
        rows = [x[0] for x in case]
        expected = [(j, sample[1], sample[0]) for j, sample in enumerate(case, 1) if sample[1]]
        outcome = run(program, "use_test_medic", None, inputs={"a": {
            "id": "kosika.brain.test-medic/v1", "report": {"suite": "oracle", "exit_code": status, "lines": rows}}})["outcome"]
        assert [(f["line"], f["cause"], f["evidence"]) for f in outcome["findings"]] == expected
        assert all(x["proposal_status"] == "unverified next step" for x in outcome["findings"])
        assert outcome["state"] == {(True, 0): "inconsistent", (True, 1): "signals_found",
                                    (False, 0): "no_signals", (False, 1): "unclassified_failure"}[(bool(expected), status)]


def test_real_short_pytest_excerpt_has_a_checked_line_not_a_proven_fix():
    program = load_program(ROOT / "brain_v2.kos")
    inputs = json.loads((ROOT / "brain_v2" / "medic" / "held-out.json").read_text())
    report = run(program, "use_test_medic", None, inputs=inputs)
    finding, = report["outcome"]["findings"]
    assert report["source"] == "supplied_log" and finding["cause"] == "assertion_failed"
    assert finding["line"] == 1 and finding["proposal_status"] == "unverified next step"


def test_oversized_multiline_or_terminal_control_records_are_not_rendered():
    program = load_program(ROOT / "brain_v2.kos")
    for lines in (["x"] * 41, ["x" * 321], ["a\nb"], ["\x1b[31mAssertionError: x"]):
        answer = run(program, "use_test_medic", None, inputs={"a": {
            "id": "kosika.brain.test-medic/v1", "report": {"suite": "oracle", "exit_code": 1, "lines": lines}}})
        assert answer["source"] == "not_run" and answer["outcome"]["state"] == "invalid_input"
        assert not answer["outcome"]["findings"]
