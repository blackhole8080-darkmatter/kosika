"""Kosika's own small parts that are still Python, as work for Nexus.

Kosika should one day stand without Python. Each order below names one small
function of this repository, says in plain words what it does, and gives
inputs to try. The Python function itself is the judge: it is run here on
every input, and what it answers is the exam. So nobody types an answer by
hand, and an exam never lags behind the code it is taken from.

A round (nexus_round.py) puts these beside what it finds in open libraries.
What passes goes to std/found.kos like the rest. Making Kosika use the new
function in place of the Python one is a change people make, never a round.

To add an order: a function that takes and gives plain values and touches
nothing else, a name std does not have yet, and at least nine inputs whose
answers differ. tests/test_nexus_round.py checks every order.
"""

from __future__ import annotations

import importlib
from typing import Any

from .nexus_sources import _one_type, literal

HOME = "https://github.com/blackhole8080-darkmatter/kosika/blob/studio/kosika/"

#: name in Kosika, the Python it follows, its inputs' names, what it does, inputs to try
ORDERS: tuple[tuple[str, str, tuple[str, ...], str, tuple[tuple[Any, ...], ...]], ...] = (
    ("singular_word", "skills._stem", ("word",),
     "A word without its plural ending. A word longer than 5 letters that ends in ies gets y in place of ies. "
     "Any other word longer than 3 letters that ends in s, but not in ss, loses that s. Every other word stays as it is.",
     (("readmes",), ("readme",), ("stories",), ("glass",), ("ties",), ("bus",), ("tests",), ("",), ("queries",), ("gas",), ("classes",), ("flies",))),
    ("word_root", "memory_door.stem", ("word",),
     "A word without its common English ending, and at most its first six letters. The endings are tried in this order: "
     "ing, ers, er, ed, es, s, e. Only the first ending that fits is taken off, and only when at least 3 letters stay in front of it.",
     (("parsing",), ("parser",), ("sing",), ("parse",), ("dates",), ("used",), ("checkers",), ("agent",), ("remembered",), ("bed",), ("",), ("languages",))),
    ("named_type", "function_types.base_type", ("type_name",),
     "The type that is left when every [] and {} and ? at the end of a type's name is taken off, however many there are.",
     (("Text",), ("Text[]",), ("Number?",), ("Note[]?",), ("Bool{}",), ("Plan[][]",), ("Text{}[]?",), ("Order??",), ("In",), ("Row?[]",), ("",), ("Agent[]{}",))),
    ("column_affinity", "database.affinity_of", ("declared",),
     "SQLite's rule for a column's declared type, whatever its case. A name holding INT gives INTEGER. Else one holding CHAR, CLOB or TEXT gives TEXT. "
     "Else an empty or blank name, or one holding BLOB, gives BLOB. Else one holding REAL, FLOA or DOUB gives REAL. Anything else gives NUMERIC.",
     (("integer",), ("varchar(20)",), ("",), ("BOOLEAN",), ("double precision",), ("blob",), ("Text",), ("float",), ("BIGINT",), ("  ",), ("decimal(10,5)",), ("floating point",))),
    ("type_name_from", "mcp_tools._camel", ("name",),
     "A type's name made from any name: every character that is not a letter or a digit parts two words, each word's first letter is made upper case and "
     "its other letters stay as they are, and the words are joined with nothing between them. When no word is left it gives Tool.",
     (("read_file",), ("search",), ("get-weather now",), ("",), ("listPages",), ("__",), ("a.b.c",), ("send  mail",), ("HTTP get",), ("step 2",), ("x",), ("--dry-run",))),
    ("folder_project_name", "project._project_name", ("folder",),
     "A project's name made from a folder's name: letters are made lower case, every run of characters that are not letters or digits becomes one dash, "
     "and there is no dash at the start or the end. When nothing is left it gives project.",
     (("My App",), ("notes",), ("Kosika  Studio",), ("",), ("--x--",), ("a_b.c",), ("Shop (2)",), ("...",), ("Deadline-Noir",), (" lead",), ("A - B",), ("v1.0",))),
    ("without_hash_comment", "project._strip_comment", ("line",),
     "A line without its # comment: everything before the first # that is not inside quotes. A string starts at \" or ' and ends at the next mark of the same kind; "
     "a # inside it stays. Spaces are kept as they are.",
     (("a = 1",), ("a = 1 # one",), ('b = "#1"',), ("# all",), ('c = "x" # y',), ("d = '#' # z",), ("",), ("e = \"it's # in\"",), ("f#g#h",), ("k = '\"#' #",), ("no marks",), ('"open # end',))),
    ("brace_change", "shape_fix._depth_change", ("line",),
     "How many braces a line of code opens and leaves open: the number of { less the number of }. "
     "What stands after // is not counted, and neither is what stands between two \" marks.",
     (("fn f() {",), ("}",), ("} else {",), ("let a = 1",), ('print "{"',), ("{ { }",), ("}} // {",), ("",), ('x = "}" }',), ("{{{",), ("// {{",), ('if a == "{" {',))),
    ("closing_brace_at", "rust_adapter._match_brace", ("text", "opening"),
     "The place just after the } that closes the { standing at the place opening, counting braces inside it. Places count from 0. "
     "When that brace is never closed it gives the length of the text.",
     (("{}", 0), ("{a}", 0), ("a{b{c}d}e", 1), ("a{b{c}d}e", 3), ("{", 0), ("{{}", 0), ("{}{}", 2), ("x {y} z", 2), ("{ab", 0), ("{{}}}", 0), ("fn f() { 1 }", 7), ("{{}{}}", 0))),
    ("first_repeated", "checker._repeated_name", ("names",),
     "The names that stand in the list more than once, and of those the one that comes first in the alphabet. The list always holds such a name.",
     ((["a", "a"],), (["b", "b", "a", "a"],), (["b", "a", "b"],), (["x", "y", "z", "y"],), (["plan", "note", "note", "plan"],), (["tool", "tool", "agent", "agent"],),
      (["one", "two", "three", "two"],), (["run", "ask", "say", "run", "say"],), (["m", "n", "m", "a"],), (["out", "in", "in"],))),
    ("listed_names", "code_checks._listed", ("names",),
     "The names as they are said in a sentence: one name alone, else all with a comma and a space between them, but the word and with a space on each side before the last one.",
     ((["a"],), (["a", "b"],), (["a", "b", "c"],), (["total"],), (["red", "green", "blue", "grey"],), (["x", "y"],), (["one", "two", "three", "four", "five"],),
      (["Kosi", "Nexus"],), (["left", "right", "up"],))),
    ("secret_file", "outside._secret", ("name",),
     "Whether a file's name says that it holds a secret. Only the part after the last / counts, in lower case. It does when that part starts with .env, id_rsa, id_ed25519 or id_ecdsa, "
     "ends with .pem, .key, .pfx, .p12 or .keystore, or is exactly credentials.json, secrets.json, .npmrc, .pypirc or .netrc.",
     ((".env",), ("notes.md",), ("home/.env.local",), ("ssh/id_rsa",), ("key.txt",), ("a/server.PEM",), ("secrets.json",), ("my-secrets.json",), (".env/readme.md",), ("app.keystore",), (".npmrc",), ("monkey",))),
    ("reading_seconds", "pill.stay_seconds", ("text",),
     "How many seconds an answer stays on the screen: 3 and 0.075 more for each character of the text, but never less than 6 and never more than 45.",
     (("",), ("x" * 40,), ("x" * 48,), ("x" * 60,), ("x" * 200,), ("Yes.",), ("x" * 80,), ("ab " * 40,), ("x" * 100,), ("x" * 44,), ("x" * 120,), ("x" * 160,))),
    ("mixed_colour", "pill.mix", ("a", "b", "share"),
     "A colour between a and b, all three written as #rrggbb in lower case. Each of the three pairs of hexadecimal digits is a number from 0 to 255; "
     "the new number is a's number plus share times the difference between b's and a's, rounded to a whole number and written with two digits.",
     (("#000000", "#ffffff", 0), ("#000000", "#ffffff", 1), ("#102030", "#102030", 0.5), ("#000000", "#0a0a0a", 0.5), ("#ff0000", "#0000ff", 0.25), ("#00ffff", "#000000", 0.2),
      ("#123456", "#654321", 0.75), ("#ffffff", "#000000", 0.9), ("#0a0b0c", "#1a1b1c", 0.25), ("#336699", "#99ccff", 0.4), ("#00d4ff", "#001018", 0.6), ("#abcdef", "#fedcba", 0.1))),
    ("last_called", "source_map._leaf", ("callee",),
     "The last name in a dotted name, with every space taken out and empty parts skipped. When it holds no name at all, it is given back as it is.",
     (("a.b.c",), ("run",), ("self.go",), ("x . y",), ("a.",), ("",), ("..",), ("os.path.join",), (".hidden",), ("a..b",), ("m.n ",), (" one",))),
    ("inside_fence", "model_steps.unfenced", ("text",),
     "The lines between two fences, joined with line ends. A fence is a line whose first characters after any spaces are three backticks. "
     "When the text does not hold exactly two fences, it gives the whole text without blank space at its start and end.",
     (("plain",), ("```\na\n```",), ("say\n```kosika\nlet a = 1\nlet b = 2\n```\nbye",), ("  padded \n",), ("```\nopen",), ("",), ("```\n```",), ("x\n  ```\n  y\n  ```",),
      ("```\na\n```\n```\nb\n```",), ("one\ntwo",), ("```text\nleft\n\nright\n```\n",))),
)


def finds() -> list[dict[str, Any]]:
    """Every order as a find, its exam answered by the Python it follows."""

    found = []
    for name, follows, takes, about, inputs in ORDERS:
        module, function = follows.split(".")
        judge = getattr(importlib.import_module("." + module, __package__), function)
        values = [{"args": list(given), "gives": judge(*given)} for given in inputs]
        types = [_one_type([v["args"][i] for v in values]) for i in range(len(takes))]
        found.append({"name": name, "about": about, "takes": [{"name": n, "type": t} for n, t in zip(takes, types)],
                      "gives": _one_type([v["gives"] for v in values]),
                      "cases": [{"args": [literal(a) for a in v["args"]], "gives": literal(v["gives"])} for v in values],
                      "values": values, "link": f"{HOME}{module}.py", "licence": "MIT, Kosika's own", "own": True})
    return found
