"""A small model operating system: named slots, chosen per call, with memory.

An agent program names a model; it does not know which service answers. This
module is the piece between them. A `Slot` is one service that can answer, with
what it can do and how fast it is. `ModelOS` reads each request, gives it to the
fastest slot that declares everything the request needs, tries the next slot
when a provider refuses, and remembers an answer it has already been given so
the same question at temperature zero costs nothing the second time.

What this is not: a way to make a small model think like a large one. Weights
need compute per token. The speed here comes from not calling a model, calling
a cheaper one for the steps that need less, and never calling twice for the
same question. Nothing else in software is free.

The coder agent connects through the same door as any provider: `binder` gives
every declared model the one `ModelOS`, so `App.bind_models` accepts it whole
and the agent's program does not change.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .model import ModelProvider, ModelProviderError, ModelRequest, ModelResponse

#: Answers kept for one store; the oldest go first.
MAX_ANSWERS = 2_000


def _tags(request: ModelRequest) -> frozenset[str]:
    """What a request needs a slot to be able to do.

    A field is asked for only when the request carries it: a step with no tools
    may go to a model that cannot take any, and the fastest such model is often
    the smallest.
    """

    needs = set()
    if request.tools:
        needs.add("tools")
    if request.json_object or request.schema is not None:
        needs.add("json")
    if request.max_output_tokens is not None and request.max_output_tokens > 4_000:
        needs.add("long")
    return frozenset(needs)


def _key(request: ModelRequest) -> str:
    """The identity of a request, for answering it without a model.

    Everything that can change an answer is in it, and nothing else. Which
    service would answer is not: the caller of `complete` puts the chosen
    slot's name in front, because two services may answer one question
    differently and each answer belongs to the service that gave it.
    """

    identity = {
        "messages": [
            {
                "role": message.role,
                "content": message.content,
                "name": message.name,
                "tool_call_id": message.tool_call_id,
                "tool_calls": [
                    {"id": call.id, "name": call.name, "arguments": call.arguments}
                    for call in message.tool_calls
                ],
            }
            for message in request.messages
        ],
        "tools": [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_schema,
            }
            for tool in request.tools
        ],
        "temperature": request.temperature,
        "max_output_tokens": request.max_output_tokens,
        "top_p": request.top_p,
        "frequency_penalty": request.frequency_penalty,
        "presence_penalty": request.presence_penalty,
        "stop": list(request.stop),
        "json_object": request.json_object,
        "schema": request.schema,
        "focus": request.focus,
    }
    rendered = json.dumps(identity, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Slot:
    """One service that can answer, and what it is good for."""

    name: str
    provider: ModelProvider
    #: None means a legacy/unclassified provider. Once a registry declares
    #: capabilities, unclassified slots cannot satisfy capability requests.
    #: Pass an empty frozenset to explicitly declare that the slot has none.
    does: frozenset[str] | None = None
    #: Higher is faster. Equal speeds keep the order they were declared in.
    speed: int = 0

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A slot needs a name")
        if self.does is not None:
            object.__setattr__(self, "does", frozenset(self.does))


class AnswerStore:
    """Answers already given, kept in one file the person can read or delete."""

    def __init__(self, folder: str | Path, *, limit: int = MAX_ANSWERS) -> None:
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "answers.jsonl"
        self.limit = limit
        self._lock = threading.Lock()
        self._answers: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return
        for line in lines[-self.limit :]:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if (
                isinstance(entry, dict)
                and isinstance(entry.get("key"), str)
                and isinstance(entry.get("content"), str)
            ):
                self._answers[entry["key"]] = entry["content"]

    def recall(self, key: str) -> str | None:
        with self._lock:
            return self._answers.get(key)

    def remember(self, key: str, content: str) -> None:
        with self._lock:
            self._answers[key] = content
            try:
                with self.path.open("a", encoding="utf-8") as stream:
                    stream.write(
                        json.dumps({"key": key, "content": content}, ensure_ascii=False)
                        + "\n"
                    )
            except OSError:
                # A store that cannot be written still answers this run.
                return
            if len(self._answers) > self.limit:
                for old in list(self._answers)[: len(self._answers) - self.limit]:
                    self._answers.pop(old, None)


@dataclass
class ModelOS:
    """Named slots, one chosen per call, with a store of answers already given."""

    slots: Sequence[Slot]
    store: AnswerStore | None = None
    calls: int = 0
    hits: int = 0
    failovers: int = 0

    def __post_init__(self) -> None:
        if not self.slots:
            raise ValueError("A model operating system needs at least one slot")
        names = [slot.name for slot in self.slots]
        if len(set(names)) != len(names):
            raise ValueError("Every slot needs its own name")

    def needs(self, request: ModelRequest) -> frozenset[str]:
        """What a request asks of a slot."""

        return _tags(request)

    def pick(self, request: ModelRequest) -> Slot:
        """The named slot, or fastest capable slot; refuse an unsafe fit."""

        wanted = self.needs(request)
        has_declared_capabilities = any(slot.does is not None for slot in self.slots)
        if request.model:
            named = next(
                (slot for slot in self.slots if slot.name == request.model), None
            )
            if named is not None:
                if named.does is None and has_declared_capabilities and wanted:
                    raise ModelProviderError(
                        f"Model slot {named.name!r} has no declared capabilities; "
                        "cannot verify it can satisfy this request"
                    )
                missing = wanted - (named.does or frozenset())
                if missing:
                    raise ModelProviderError(
                        f"Model slot {named.name!r} cannot satisfy request; "
                        f"missing capability: {', '.join(sorted(missing))}"
                    )
                return named
        fits = [
            slot
            for slot in self.slots
            if wanted <= (slot.does or frozenset())
            or (slot.does is None and not has_declared_capabilities)
        ]
        if not fits:
            available = frozenset.union(
                *(slot.does or frozenset() for slot in self.slots)
            )
            missing_names = sorted(wanted - available)
            if missing_names:
                detail = f"; unavailable capability: {', '.join(missing_names)}"
            else:
                detail = "; no slot declares the required capability combination"
            raise ModelProviderError(f"No model slot can satisfy request{detail}")
        return sorted(fits, key=lambda slot: -slot.speed)[0]

    def _order(self, request: ModelRequest) -> list[Slot]:
        first = self.pick(request)
        wanted = self.needs(request)
        has_declared_capabilities = any(slot.does is not None for slot in self.slots)
        rest = [
            slot
            for slot in self.slots
            if slot is not first
            and (
                (slot.does is None and (not wanted or not has_declared_capabilities))
                or (slot.does is not None and wanted <= slot.does)
            )
        ]
        return [first, *rest]

    def _storable(self, request: ModelRequest, response: ModelResponse) -> bool:
        """Whether an answer may be given again without asking a model.

        Only a deterministic request whose answer arrived whole is kept, and a
        JSON answer must still be JSON: a refusal or a truncated reply is never
        something to hand the next caller.
        """

        if request.temperature not in (None, 0):
            return False
        if response.finish_reason != "stop" or not response.content:
            return False
        if request.json_object or request.schema is not None:
            try:
                json.loads(response.content)
            except ValueError:
                return False
        return True

    def complete(self, request: ModelRequest) -> ModelResponse:
        order = self._order(request)
        key = None
        if self.store is not None:
            key = f"{order[0].name}:{_key(request)}"
            kept = self.store.recall(key)
            if kept is not None and self._storable(
                request, ModelResponse(content=kept)
            ):
                self.hits += 1
                return ModelResponse(content=kept, finish_reason="stop")
        failure: ModelProviderError | None = None
        for index, slot in enumerate(order):
            try:
                response = slot.provider.complete(request)
            except ModelProviderError as exc:
                failure = exc
                if index + 1 < len(order):
                    self.failovers += 1
                continue
            self.calls += 1
            if key is not None and self.store is not None:
                if self._storable(request, response) and response.content:
                    self.store.remember(key, response.content)
            return response
        if failure is None:
            raise ModelProviderError("No slot could take this request")
        raise failure

    def binder(self, models: Iterable[str]) -> dict[str, ModelProvider]:
        """Every declared model of a program, answered by this one system."""

        return {name: self for name in models}


def remembered(
    bindings: Mapping[str, ModelProvider], folder: str | Path
) -> dict[str, ModelOS]:
    """The bindings a program already has, each keeping the answers it gives.

    One slot each, so which service answers cannot change: the runtime asks
    for a binding by the model's declared name, and this gives back exactly
    the provider that name had, now with a store behind it. What changes is
    the second identical question at temperature zero, which costs no call.
    """

    store = AnswerStore(folder)
    return {
        name: ModelOS([Slot(name, provider)], store=store)
        for name, provider in bindings.items()
    }
