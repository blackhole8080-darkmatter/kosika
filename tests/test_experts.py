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
    source = tmp_path / "try.kos"
    source.write_text(
        "fn half(n: Number) -> Number {\n"
        "  return try { 1 / n } otherwise { 0 }\n"
        "}\n"
        "fn twice(n: Number) -> Number { return n * 2 }\n",
        encoding="utf-8",
    )
    code, (half, twice) = experts.translate_file(source, "python")
    assert half.reason == "not covered yet: a try"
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
