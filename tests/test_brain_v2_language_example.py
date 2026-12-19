"""Golden vectors independently generated with indic-transliteration 2.7.4."""
import json
import unicodedata
from pathlib import Path

from kosika.modules import load_program
from kosika.runtime import run

ROOT = Path(__file__).resolve().parents[1] / "examples"
VECTORS = ROOT / "brain_v2" / "language" / "oracle.json"


def invoke(program, direction, text):
    return run(program, "use_language", None, inputs={"a": {"id": "kosika.brain.language/v1",
        "task": {"direction": direction, "text": text}}})["outcome"]


def test_language_matches_external_golden_vectors_both_directions():
    program = load_program(ROOT / "brain_v2.kos")
    vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert len(vectors) >= 70
    for pair in vectors:
        a, b = pair["iast"], pair["devanagari"]
        forward, reverse = invoke(program, "iast_to_devanagari", a), invoke(program, "devanagari_to_iast", b)
        assert (forward["state"], forward["rendered"], forward["reverse"]) == ("checked", b, a), pair
        assert (reverse["state"], reverse["rendered"], reverse["reverse"]) == ("checked", a, b), pair


def test_language_does_not_silently_normalize_or_guess():
    program = load_program(ROOT / "brain_v2.kos")
    for text in [unicodedata.normalize("NFD", "śāntiḥ"), "yoga!", "YOGA", "saṃskuृतam"]:
        result = invoke(program, "iast_to_devanagari", text)
        assert result["state"] == "unsupported" and result["rendered"] == "" and result["reverse"] == ""
