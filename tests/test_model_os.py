"""A model operating system picks a slot per call and can answer from memory."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kosika.model import (
    ChatMessage,
    ModelProviderError,
    ModelRequest,
    ModelResponse,
    ModelTool,
    ModelUsage,
)
from kosika.model_os import AnswerStore, ModelOS, Slot, remembered
from kosika.modules import load_program

ROOT = Path(__file__).parents[1]
CODER = ROOT / "examples" / "agents" / "coder" / "main.kos"


class Counting:
    def __init__(self, content: str = '{"ok": true}') -> None:
        self.requests: list[ModelRequest] = []
        self.content = content

    def complete(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        return ModelResponse(content=self.content, usage=ModelUsage(total_tokens=3))


class Broken:
    def __init__(self) -> None:
        self.calls = 0

    def complete(self, request: ModelRequest) -> ModelResponse:
        self.calls += 1
        raise ModelProviderError("the model provider is out of credit")


def ask(
    *,
    tools: bool = False,
    json_object: bool = False,
    temperature: float = 0,
    model: str | None = None,
) -> ModelRequest:
    return ModelRequest(
        messages=(ChatMessage(role="user", content="do it"),),
        tools=(ModelTool("write", "write a file", {}),) if tools else (),
        temperature=temperature,
        json_object=json_object,
        model=model,
    )


class ChoiceTests(unittest.TestCase):
    def test_the_fastest_slot_that_can_take_the_request_answers(self) -> None:
        slow = Counting()
        fast = Counting()
        system = ModelOS(
            [
                Slot("slow", slow, frozenset({"json"}), speed=1),
                Slot("fast", fast, frozenset({"json"}), speed=9),
            ]
        )
        system.complete(ask(json_object=True))
        self.assertEqual(len(fast.requests), 1)
        self.assertEqual(len(slow.requests), 0)

    def test_a_request_with_tools_skips_a_faster_slot_that_has_none(self) -> None:
        plain = Counting()
        tools = Counting()
        system = ModelOS(
            [
                Slot("plain", plain, frozenset({"json"}), speed=50),
                Slot("tools", tools, frozenset({"json", "tools"}), speed=1),
            ]
        )
        system.complete(ask(tools=True, json_object=True))
        self.assertEqual(len(tools.requests), 1)
        self.assertEqual(len(plain.requests), 0)

    def test_a_named_model_chooses_its_own_slot(self) -> None:
        first = Counting()
        second = Counting()
        system = ModelOS(
            [
                Slot("engineer", first, frozenset({"json"}), speed=9),
                Slot("scribe", second, frozenset({"json"}), speed=1),
            ]
        )
        chosen = system.pick(
            ModelRequest(messages=(ChatMessage(role="user", content="x"),), model="scribe")
        )
        self.assertEqual(chosen.name, "scribe")

    def test_a_named_slot_without_required_tools_is_refused(self) -> None:
        provider = Counting()
        system = ModelOS([Slot("scribe", provider, frozenset({"json"}), speed=9)])

        with self.assertRaisesRegex(ModelProviderError, "missing capability: tools"):
            system.complete(ask(tools=True, json_object=True, model="scribe"))

        self.assertEqual(provider.requests, [])

    def test_no_capable_slot_is_refused_without_falling_back(self) -> None:
        provider = Counting()
        system = ModelOS([Slot("plain", provider, frozenset({"json"}), speed=50)])

        with self.assertRaisesRegex(ModelProviderError, "unavailable capability: tools"):
            system.complete(ask(tools=True, json_object=True))

        self.assertEqual(provider.requests, [])

    def test_unclassified_slot_cannot_beat_a_capable_slot(self) -> None:
        unknown, capable = Counting(), Counting()
        system = ModelOS(
            [
                Slot("unclassified", unknown, speed=100),
                Slot("tools", capable, frozenset({"json", "tools"}), speed=1),
            ]
        )

        system.complete(ask(tools=True, json_object=True))

        self.assertEqual(unknown.requests, [])
        self.assertEqual(len(capable.requests), 1)

    def test_one_system_answers_every_declared_model(self) -> None:
        system = ModelOS([Slot("one", Counting())])
        bound = system.binder(["engineer", "scribe"])
        self.assertEqual(set(bound), {"engineer", "scribe"})
        self.assertTrue(all(provider is system for provider in bound.values()))

    def test_the_coder_agent_takes_the_system_as_all_of_its_models(self) -> None:
        program = load_program(CODER)
        declared = {model.name for model in program.models}
        self.assertIn("scribe", declared)
        system = ModelOS(
            [Slot("os", Counting(), frozenset({"json", "tools", "long"}))]
        )
        bound = system.binder(model.name for model in program.models)
        self.assertEqual(set(bound), declared)
        self.assertTrue(all(provider is system for provider in bound.values()))


class FailoverTests(unittest.TestCase):
    def test_a_refusal_moves_to_the_next_slot(self) -> None:
        broken = Broken()
        working = Counting()
        system = ModelOS(
            [
                Slot("remote", broken, frozenset({"json"}), speed=9),
                Slot("local", working, frozenset({"json"}), speed=1),
            ]
        )
        got = system.complete(ask(json_object=True))
        self.assertEqual(got.content, '{"ok": true}')
        self.assertEqual(broken.calls, 1)
        self.assertEqual(len(working.requests), 1)
        self.assertEqual(system.failovers, 1)

    def test_every_slot_refusing_raises_the_last_reason(self) -> None:
        system = ModelOS([Slot("only", Broken(), frozenset({"json"}))])
        with self.assertRaisesRegex(ModelProviderError, "out of credit"):
            system.complete(ask(json_object=True))


class RememberedTests(unittest.TestCase):
    def folder(self) -> Path:
        return Path(tempfile.mkdtemp(prefix="kosika-os-"))

    def test_each_declared_model_keeps_its_own_provider(self) -> None:
        reader, writer = Counting(), Counting()
        bound = remembered({"reader": reader, "writer": writer}, self.folder())
        bound["reader"].complete(ask(json_object=True))
        self.assertEqual(len(reader.requests), 1)
        self.assertEqual(len(writer.requests), 0)

    def test_the_second_identical_question_costs_no_call(self) -> None:
        writer = Counting()
        bound = remembered({"writer": writer}, self.folder())
        bound["writer"].complete(ask(json_object=True))
        bound["writer"].complete(ask(json_object=True))
        self.assertEqual(len(writer.requests), 1)
        self.assertEqual(bound["writer"].hits, 1)


class MemoryTests(unittest.TestCase):
    def system(self) -> tuple[ModelOS, Counting]:
        provider = Counting()
        store = AnswerStore(Path(tempfile.mkdtemp(prefix="kosika-os-")))
        return ModelOS([Slot("one", provider, frozenset({"json"}))], store=store), provider

    def test_the_same_question_is_answered_without_a_model(self) -> None:
        system, provider = self.system()
        first = system.complete(ask(json_object=True))
        second = system.complete(ask(json_object=True))
        self.assertEqual(first.content, second.content)
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(system.hits, 1)

    def test_another_question_still_asks_a_model(self) -> None:
        system, provider = self.system()
        system.complete(ask(json_object=True))
        other = ModelRequest(
            messages=(ChatMessage(role="user", content="something else"),),
            temperature=0,
            json_object=True,
        )
        system.complete(other)
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(system.hits, 0)

    def test_a_warm_question_is_not_kept(self) -> None:
        system, provider = self.system()
        system.complete(ask(json_object=True, temperature=0.7))
        system.complete(ask(json_object=True, temperature=0.7))
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(system.hits, 0)

    def test_a_refusal_is_never_kept(self) -> None:
        store = AnswerStore(Path(tempfile.mkdtemp(prefix="kosika-os-")))
        system = ModelOS([Slot("one", Broken(), frozenset({"json"}))], store=store)
        with self.assertRaises(ModelProviderError):
            system.complete(ask(json_object=True))
        self.assertEqual(system.hits, 0)
