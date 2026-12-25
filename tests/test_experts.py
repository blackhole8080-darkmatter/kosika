"""Kosika functions rewritten in Python and Go, and proved against Kosika."""

import copy
import shutil
import sys

import pytest

from kosika import cli, experts

LANGUAGES = [
    "python",
    pytest.param(
        "go", marks=pytest.mark.skipif(not shutil.which("go"), reason="needs Go")
    ),
]
ROOT = experts.STD.parents[1]
SHOP = ROOT / "examples" / "translate" / "shop.kos"
PARCELS = SHOP.with_name("parcels.kos")


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_program_answers_alike(language):
    code, verdicts = experts.translate_file(SHOP, language)
    assert [v.function for v in verdicts if v.proved] == [
        "line_total",
        "initials",
        "receipt",
        "cheapest",
    ], verdicts
    assert code


@pytest.mark.parametrize("language", LANGUAGES)
def test_choices_maps_sorting_try_and_promises(language):
    code, verdicts = experts.translate_file(PARCELS, language)
    assert len(verdicts) == 12
    assert all(verdict.proved for verdict in verdicts), verdicts
    assert code


AWKWARD = """
record Shelf { stock: Number{}  best: Slot?  tags: Text[]{} }
choice Slot { empty held(name: Text, count: Number) nested(inner: Slot, map: Number{}) }
fn shelf(name: Text, n: Number) -> Shelf {
  return {stock: {"a \\"b\\"": n, "c": 2}, best: if n > 2 { held(name: name, count: n) } else { null }, tags: {}}
}
fn deep(slot: Slot) -> Number recurse 8 {
  return match slot {
    case empty { 0 }
    case held(_, count) { count }
    case nested(inner, map) { deep(inner) + map.length() }
  }
}
fn some_only(slot: Slot) -> Text {
  match slot {
    case held(name, count) { if count > 2 { return name } }
    case empty { return "other" }
    case nested(inner, _) { return "other" }
  }
  return "few"
}
fn first_in(slots: Slot[]) -> Text ensures result != "b" {
  for slot in slots {
    let word = match slot { case held(name, _) { name } case empty { "" } case nested(_, map) { map.keys().first().or("") } }
    if word != "" { return word }
  }
  return "none"
}
fn alike(a: Slot, b: Slot) -> Bool { return a == b }
fn tries(texts: Text[]) -> Number[] {
  return for text in texts { try { text.to_number().value() } otherwise { try { fail "no" } otherwise why { why.length() } } }
}
fn order(shelf: Shelf) -> Text[] {
  var stock = shelf.stock
  stock["new"] = 1
  stock["c"] = 5
  return stock.remove("a").keys()
}
"""


@pytest.mark.parametrize("language", LANGUAGES)
def test_awkward_uses_of_the_same(language, tmp_path):
    path = tmp_path / "awkward.kos"
    path.write_text(AWKWARD, encoding="utf-8")
    _, verdicts = experts.translate_file(path, language)
    assert len(verdicts) == 7
    assert all(verdict.proved for verdict in verdicts), verdicts


@pytest.mark.parametrize(
    ("name", "body"),
    [
        ("number_sin", "return round(math.sin(math.radians(self)), 9)"),
        ("number_to_text", "return f'{self:.12f}'.rstrip('0').rstrip('.')"),
        ("number_to_text", "return str(self)"),
    ],
)
def test_nearly_right_phrases_are_refused(name, body):
    proofs = [experts.prove_phrase("python", name, body, seed) for seed in range(1, 5)]
    assert not all(proof.same for proof in proofs)


def test_a_yes_or_no_phrase_is_tried_on_both():
    proof = experts.prove_phrase("python", "text_is_hex_colour", "return False")
    assert not proof.same


def test_every_python_phrase_in_the_book_on_new_inputs():
    book = experts.read_book()["python"]
    assert set(book) == set(experts.MEANINGS)
    for name, entry in book.items():
        proof = experts.prove_phrase("python", name, entry["body"], seed=11)
        assert proof.same, (name, proof.problem)


@pytest.mark.skipif(not shutil.which("go"), reason="needs Go")
def test_go_phrases_in_the_book_on_new_inputs():
    book = experts.read_book()["go"]
    assert set(book) == set(experts.MEANINGS)
    for name in sorted(book)[::7]:
        proof = experts.prove_phrase("go", name, book[name]["body"], seed=11)
        assert proof.same, (name, proof.problem)


@pytest.mark.parametrize(
    ("language", "name", "body", "because"),
    [
        ("python", "number_floor", "return int(self)", "must give"),
        (
            "python",
            "list_append",
            "self.append(item)\nreturn self",
            "changed the values",
        ),
        ("python", "text_split", "return self.split()", "must give"),
        ("python", "text_take", "return self[:int(count)]", "must fail"),
        ("python", "text_length", "while True:\n    pass", "did not finish"),
        ("go", "text_length", "return float64(len(self))", "must give"),
        ("go", "list_append", "return append(self, item)", "must give"),
        ("go", "text_length", "return len(self)", "does not compile"),
    ],
)
def test_a_wrong_phrase_is_refused(language, name, body, because):
    if language == "go" and not shutil.which("go"):
        pytest.skip("needs Go")
    proof = experts.prove_phrase(language, name, body)
    assert not proof.same
    assert because in proof.problem


@pytest.mark.parametrize(
    ("language", "body"),
    [
        ("python", "import os\nreturn os.getcwd()"),
        ("python", "return open('/etc/passwd').read()"),
        ("python", "x = open\nreturn x('/etc/passwd').read()"),
        ("python", "return self.__class__"),
        ("python", "return '{0.__class__}'.format(self)"),
        ("python", "return eval(self)"),
        ("python", "return self.is_integer()"),
        ("python", "return 1\n\nopen('x')"),
        ("go", "os.Exit(1)\nreturn self"),
        ("go", 'return self\n}\nfunc init() {\n    println("x")'),
        ("go", "go func() {}()\nreturn self"),
    ],
)
def test_a_phrase_may_only_use_its_values(language, body):
    assert experts.unsafe(language, body, ["self"])


def test_a_wrong_translation_is_left_out():
    book = copy.deepcopy(experts.read_book())
    book["python"]["text_upper"]["body"] = "return self.lower()"
    code, verdicts = experts.translate_file(SHOP, "python", book=book)
    by_name = {verdict.function: verdict for verdict in verdicts}
    assert not by_name["initials"].proved
    assert "must give" in by_name["initials"].reason
    assert not by_name["receipt"].proved
    assert by_name["line_total"].proved
    assert "def initials" not in code


def test_what_is_not_covered_says_so(tmp_path):
    source = tmp_path / "held.kos"
    source.write_text(
        "fn half(n: Number) -> Number {\n"
        "  let cut = fn(m: Number) -> Number { m / 2 }\n"
        "  return cut(m: n)\n"
        "}\n"
        "fn twice(n: Number) -> Number { return n * 2 }\n",
        encoding="utf-8",
    )
    code, (half, twice) = experts.translate_file(source, "python")
    assert half.reason == "not covered yet: a function held in a name"
    assert twice.proved
    assert "half" not in code


def test_a_teacher_is_told_what_was_wrong():
    asked = []
    answers = [
        "```python\ndef number_floor(self):\n    return int(self)\n```",
        "```python\ndef number_floor(self):\n    return math.floor(self)\n```",
    ]

    def teacher(question):
        asked.append(question)
        return answers[len(asked) - 1]

    lesson = experts.teach("python", "number_floor", teacher)
    assert (lesson.body, lesson.tries) == ("return math.floor(self)", 2)
    assert "Your last answer was wrong" in asked[1]
    # Most of the inputs it is marked on were never shown to it.
    assert asked[0].count(" gives ") <= 5 < lesson.proof.answered


def test_the_command(monkeypatch, capsys, tmp_path):
    made = tmp_path / "shop.py"
    words = [
        "kosika",
        "translate",
        str(SHOP),
        "--function",
        "initials",
        "--output",
        str(made),
    ]
    monkeypatch.setattr(sys, "argv", words)
    assert cli.main() == 0
    assert "proved   initials" in capsys.readouterr().err
    scope: dict = {}
    exec(made.read_text(encoding="utf-8"), scope)
    assert scope["initials"]("ada lovelace") == "AL"


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_book_never_writes_minus_nothing(language):
    body = experts.read_book()[language]["number_to_fixed"]["body"]
    assert experts.prove_phrase(language, "number_to_fixed", body).same
    # A phrase that keeps the sign is found out.
    plain = {
        "python": 'return f"{float(self):.{int(digits)}f}"',
        "go": "return strconv.FormatFloat(self, 'f', int(digits), 64)",
    }[language]
    assert '"-0' in experts.prove_phrase(language, "number_to_fixed", plain).problem
