"""A set holds each value once, in one order, and says so cheaply."""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from kosika.builtin_methods import call, resolve_for_value
from kosika.checker import CheckError, check
from kosika.model import ModelResponse, ScriptedModelProvider, scripted_response
from kosika.parser import parse
from kosika.runtime import run as run_workflow
from kosika.testing import check_tests, run_tests, to_text

# The native engine, when this machine has one, so an arriving set is proved
# to be one in both.
NATIVE = os.environ.get("KOSIKA_NATIVE") or shutil.which("kosika-native")

#: A set arrives from outside as an array: a workflow input here.
ARRIVING = """
record Seen {
  tags: Text#
}

fn same(seen: Seen) -> Seen {
  return seen
}

workflow main(seen: Seen) -> Seen {
  out = same(seen)
}
"""

#: A set arrives from outside as an array: a model's answer here.
ANSWERED = """
record Request {
  text: Text
}

record Answer {
  tags: Text#
  extra: Text#
}

model sorter {
  input: Request
  output: Answer
}

workflow main(request: Request) -> Answer {
  answer = use_model sorter(text: request.text)
}
"""

#: What the model says: two sets written as arrays, with repeats and out of
#: their one order.
ANSWER = {"tags": ["b", "a", "b"], "extra": ["y", "x", "x"]}
KEPT = {"tags": ["a", "b"], "extra": ["x", "y"]}

#: A set arrives from outside as an array: an agent's tool answer here. The
#: tool's answer is not a value a workflow sees; it is a message the agent is
#: given, so what arrived is read off the request the model was sent next.
ANSWERED_BY_A_TOOL = """
record Question {
  text: Text
}

record Found {
  text: Text
  tags: Text#
}

record Answer {
  text: Text
  did: Text[]
}

tool notes {
  source mcp "notes"
  operation: "search"
  access: observe
  input: Question
  output: Found
}

model thinker {
  input: Question
  output: Answer
}

agent helper {
  model: thinker
  can: [notes]
  max_steps: 3
}

workflow main(question: Question) -> Answer {
  answer = ask helper(question.text)
}
"""


def checked(source: str) -> str:
    """The refusal a program meets, or "" when it checks."""

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "program.kos"
        path.write_text(source, encoding="utf-8")
        program = parse(path.read_text(encoding="utf-8"))
        try:
            check(program)
            check_tests(program)
        except CheckError as fault:
            return str(fault)
    return ""


def run(source: str) -> str:
    return to_text(run_tests(parse(source)))


def passing(body: str, extra: str = "") -> str:
    return f"""
{extra}
test "sets" {{
{body}
}}
"""


class SetTests(unittest.TestCase):
    def test_a_set_holds_each_value_once_in_one_order(self) -> None:
        source = passing(
            '  expect #{3, 1, 2, 1}.items() == [1, 2, 3]\n'
            '  expect #{"b", "a", "b"}.items() == ["a", "b"]\n'
            "  expect #{true, false, true}.items() == [false, true]"
        )
        self.assertEqual(checked(source), "")
        self.assertEqual(run(source), "PASS  sets\n1 passed, 0 failed")

    def test_has_add_remove_union_and_intersect(self) -> None:
        source = passing(
            '  expect #{"a"}.has("a")\n'
            '  expect not #{"a"}.has("b")\n'
            '  expect #{"a"}.add("b").items() == ["a", "b"]\n'
            '  expect #{"a", "b"}.remove("a").items() == ["b"]\n'
            '  expect #{"a"}.add("a").length() == 1\n'
            '  expect #{"a", "b"}.union(#{"b", "c"}).items() == ["a", "b", "c"]\n'
            '  expect #{"a", "b"}.intersect(#{"b", "c"}).items() == ["b"]'
        )
        self.assertEqual(checked(source), "")
        self.assertIn("1 passed, 0 failed", run(source))

    def test_a_set_can_be_a_record_field_and_a_result(self) -> None:
        source = passing(
            '  expect #{"a"}.length() == 1\n'
            '  expect tag("x", ["b", "a", "b"]).tags.items() == ["a", "b"]\n'
            '  expect tag("x", []).tags.length() == 0\n'
            '  expect all_tags("new").has("new")',
            extra="""
record Tagged {
  name: Text
  tags: Text#
}

fn tag(name: Text, tags: Text[]) -> Tagged {
  var kept: Text# = #{}
  for tag in tags { kept = kept.add(tag) }
  return {name: name, tags: kept}
}

fn all_tags(name: Text) -> Text# ensures result.has(name) {
  return #{name}
}
""",
        )
        self.assertEqual(checked(source), "")
        self.assertIn("1 passed, 0 failed", run(source))

    def test_membership_is_right_for_a_set_that_arrived_out_of_order(self) -> None:
        # A set from a workflow input is made a set as it enters; membership
        # is right about it either way.
        source = """
record Request {
  tags: Text#
}

record Answer {
  has_alpha: Bool
  has_gamma: Bool
  has_omega: Bool
}

fn report(tags: Text#) -> Answer {
  return {
    has_alpha: tags.has("alpha")
    has_gamma: tags.has("gamma")
    has_omega: tags.has("omega")
  }
}

workflow main(request: Request) -> Answer {
  answer = report(request.tags)
}
"""
        program = parse(source)
        check(program)
        result = run_workflow(
            program,
            "main",
            None,
            inputs={"request": {"tags": ["gamma", "alpha", "beta", "alpha"]}},
        )
        self.assertEqual(
            result,
            {"has_alpha": True, "has_gamma": True, "has_omega": False},
        )

    def test_membership_ignores_the_order_at_the_method_level(self) -> None:
        arrived = ["gamma", "alpha", "beta", "alpha"]
        has = resolve_for_value(arrived, "has")
        self.assertTrue(call(has, arrived, {"item": "alpha"}))
        self.assertTrue(call(has, arrived, {"item": "gamma"}))
        self.assertFalse(call(has, arrived, {"item": "omega"}))

    def test_a_set_from_a_workflow_input_is_put_in_its_one_order(self) -> None:
        program = parse(ARRIVING)
        check(program)
        result = run_workflow(
            program, "main", None, inputs={"seen": {"tags": ["b", "a", "b"]}}
        )
        self.assertEqual(result, {"tags": ["a", "b"]})

    def test_a_set_from_a_model_answer_is_put_in_its_one_order(self) -> None:
        program = parse(ANSWERED)
        check(program)
        result = run_workflow(
            program,
            "main",
            None,
            inputs={"request": {"text": "sort these"}},
            model_bindings={
                "sorter": ScriptedModelProvider(
                    [ModelResponse(content=json.dumps(ANSWER))]
                )
            },
        )
        self.assertEqual(result, KEPT)

    def test_a_set_from_an_agents_tool_answer_is_put_in_its_one_order(
        self,
    ) -> None:
        program = parse(ANSWERED_BY_A_TOOL)
        check(program)
        thinker = ScriptedModelProvider(
            [
                scripted_response({"$call": "notes", "$with": {"text": "x"}}),
                scripted_response({"text": "hi", "did": []}, number=2),
            ]
        )
        result = run_workflow(
            program,
            "main",
            None,
            inputs={"question": {"text": "find the notes"}},
            model_bindings={"thinker": thinker},
            tool_bindings={
                "notes": lambda _tool, _arguments: {
                    "text": "found",
                    "tags": ["b", "a", "b"],
                }
            },
        )
        # The tool was asked and the model asked again: both scripted answers
        # were used, and a read-only tool is not a change.
        self.assertEqual(result, {"text": "hi", "did": []})
        self.assertEqual(len(thinker.requests), 2)
        # The agent was asked again with the tool's answer as a message: that
        # message is where the answer arrived, and it holds one of each tag.
        self.assertEqual(
            json.loads(thinker.requests[1].messages[-1].content),
            {"text": "found", "tags": ["a", "b"]},
        )

    @unittest.skipUnless(NATIVE, "no native engine on this machine")
    def test_the_native_engine_puts_an_input_set_in_its_one_order(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / "arriving.kos"
            program.write_text(ARRIVING, encoding="utf-8")
            given = Path(folder) / "seen.json"
            given.write_text(
                json.dumps({"seen": {"tags": ["b", "a", "b"]}}), encoding="utf-8"
            )
            ran = subprocess.run(
                [NATIVE, "run", str(program), "--input", str(given)],
                cwd=folder,
                capture_output=True,
                text=True,
            )
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(
            ast.literal_eval(ran.stdout.splitlines()[0]), {"tags": ["a", "b"]}
        )

    @unittest.skipUnless(NATIVE, "no native engine on this machine")
    def test_the_native_engine_puts_a_model_set_in_its_one_order(self) -> None:
        class Sorted(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802 - the http.server name
                self.rfile.read(int(self.headers["Content-Length"]))
                answer = {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(ANSWER),
                            },
                            "finish_reason": "stop",
                        }
                    ]
                }
                data = json.dumps(answer).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_: object) -> None:
                pass

        server = HTTPServer(("127.0.0.1", 0), Sorted)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as folder:
                program = Path(folder) / "answered.kos"
                program.write_text(ANSWERED, encoding="utf-8")
                given = Path(folder) / "request.json"
                given.write_text(
                    json.dumps({"request": {"text": "sort these"}}), encoding="utf-8"
                )
                ran = subprocess.run(
                    [
                        NATIVE,
                        "run",
                        str(program),
                        "--input",
                        str(given),
                        "--model",
                        "gpt",
                        "--model-url",
                        f"http://127.0.0.1:{server.server_address[1]}/v1",
                    ],
                    cwd=folder,
                    capture_output=True,
                    text=True,
                )
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(ast.literal_eval(ran.stdout.splitlines()[0]), KEPT)

    def test_a_set_of_numbers_orders_by_value_not_by_text(self) -> None:
        source = passing("  expect #{10, 2, 1}.items() == [1, 2, 10]")
        self.assertEqual(checked(source), "")
        self.assertIn("1 passed, 0 failed", run(source))

    def test_a_set_of_records_is_refused(self) -> None:
        source = """
record Point {
  x: Number
}

fn points(p: Point) -> Point# {
  return #{p}
}
"""
        self.assertEqual(
            checked(source),
            "A set holds Text, Number, or Bool values, not 'Point'",
        )

    def test_items_of_different_types_are_refused(self) -> None:
        source = 'fn mixed() -> Text# { return #{"a", 1} }'
        self.assertIn(
            "Step 'function mixed' set item expects 'Text', got 'Number'",
            checked(source),
        )

    def test_an_empty_set_needs_a_type_from_around_it(self) -> None:
        source = passing("  expect #{}.length() == 0")
        self.assertIn(
            "Step 'test sets' cannot infer the type of a set literal",
            checked(source),
        )

    def test_a_set_is_not_compared_with_an_array(self) -> None:
        source = """
fn one() -> Text# { return #{"a"} }
fn items() -> Text[] { return ["a"] }

test "sets" {
  expect one() == items()
}
"""
        self.assertIn(
            "operator '==' requires matching types, got 'Text#' and 'Text[]'",
            checked(source),
        )

    @unittest.skipUnless(NATIVE, "no native engine on this machine")
    def test_a_set_with_a_wrong_typed_element_is_refused_in_both_engines(
        self,
    ) -> None:
        program = parse(ARRIVING)
        check(program)
        with self.assertRaises(ValueError) as refused:
            run_workflow(program, "main", None, inputs={"seen": {"tags": ["a", 3]}})
        said = str(refused.exception)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "arriving.kos"
            source.write_text(ARRIVING, encoding="utf-8")
            given = Path(folder) / "seen.json"
            given.write_text(json.dumps({"seen": {"tags": ["a", 3]}}), encoding="utf-8")
            ran = subprocess.run(
                [NATIVE, "run", str(source), "--input", str(given)],
                cwd=folder,
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn(said, ran.stderr)


if __name__ == "__main__":
    unittest.main()
