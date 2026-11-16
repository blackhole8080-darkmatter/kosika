"""A kernel for the virtual models an agent runs on.

Kosika already trains weights (``kosika train``) and grounds answers in
verified evidence (``kosika virtual-model``). This module is the layer between
them: a directory of model cards, each naming an artifact, the digest that
identifies its weights, the capabilities and tools it serves, and the cost it
measured on this machine. An agent asks for a capability; the kernel answers
with the fastest artifact that has it, or refuses.

Nothing here infers speed from hardware. A card records a measured latency or
it records none, and a card with none is never chosen as the fastest: guessing
is how waiting became normal.

A card is not a model. ``kind`` says what answers:

``ranker``
    Trained weights, scored inside this process. No GPU, no service, no
    download; the same numbers on any machine, at a cost measured here.
``lexical``
    No weights at all. The deterministic shared-word rule Kosika started with,
    so an agent can run with no model while a ranker is being trained.
``provider``
    A model that answers somewhere else: an OpenAI-compatible or Ollama
    endpoint. The card names the model and the endpoint, and names the
    environment variable holding the key -- never the key itself. What the
    kernel adds is the same thing it adds for weights: a digest-checked
    identity, a measured cost, and one place where the choice is made.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import statistics
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .model import (
    MODEL_PROTOCOLS,
    ChatMessage,
    ModelProviderError,
    ModelRequest,
    OpenAICompatibleProvider,
    Transport,
)
from .training import (
    TrainedRanker,
    TrainingConfig,
    build_training_set,
    evaluate_lexical,
    evaluate_ranker,
    load_ranker,
    split_training_set,
    train_ranker,
)
from .virtual_model import Passage, VirtualModelProvider, _NoopProvider
from .virtual_model import _rank as _lexical_rank

CARD_SCHEMA = "kosika.virtual-model-card/v1"
REGISTRY_SCHEMA = "kosika.virtual-os-registry/v1"
STALLS_SCHEMA = "kosika.vmos-stalls/v1"
#: How many cards the stall summary keeps. Trips are counted per card, so the
#: file is bounded by the number of cards someone has stalled, not by requests.
MAX_STALL_CARDS = 500
DEFAULT_ROOT = Path(".kosika/vmos")
#: How many measured calls a card's speed is a median over. One probe is an
#: anecdote; a slow cold start should not outlive the traffic that followed it.
LATENCY_WINDOW = 20
#: How far a measured p95 may sit above its median before a choice is reported
#: as stalling. Twice the typical call is a different regime, not jitter.
TAIL_SPREAD = 2.0
KINDS = ("ranker", "lexical", "provider")
PREFERENCES = ("fastest", "smartest", "steady")
MAX_CARD_BYTES = 16_384
_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_ENV = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
_SCORE_WORD = re.compile(r"[a-z0-9_]{3,}")
_SCORE_STOP = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "with",
        "this",
        "from",
        "are",
        "was",
        "not",
        "you",
        "can",
        "its",
        "has",
        "have",
        "all",
        "but",
        "how",
        "what",
        "when",
        "which",
        "they",
        "their",
        "them",
        "then",
        "than",
        "into",
        "out",
        "one",
        "two",
        "use",
        "any",
        "our",
        "your",
        "also",
        "does",
        "did",
        "will",
        "would",
        "should",
        "could",
        "may",
        "must",
    }
)
_ALLOWED = {
    "schema",
    "name",
    "kind",
    "capabilities",
    "tools",
    "weights",
    "digest",
    "latency_ms",
    "latency_samples",
    "latency_p95_ms",
    "accuracy",
    "examples",
    "context_chars",
    "note",
    "model",
    "endpoint",
    "protocol",
    "key_env",
}
#: Fields a card written before provider cards existed simply does not have.
_OPTIONAL = {
    "model",
    "endpoint",
    "protocol",
    "key_env",
    "latency_samples",
    "latency_p95_ms",
}


class VirtualOSError(ValueError):
    """A card, a weights file, or a request the kernel has to refuse."""


@dataclass(frozen=True)
class ModelCard:
    """One artifact the kernel can answer with, and what it costs."""

    name: str
    kind: str
    capabilities: tuple[str, ...]
    tools: tuple[str, ...] = ()
    weights: str | None = None
    digest: str | None = None
    model: str | None = None
    endpoint: str | None = None
    protocol: str | None = None
    key_env: str | None = None
    latency_ms: float | None = None
    latency_samples: int = 0
    latency_p95_ms: float | None = None
    accuracy: float | None = None
    examples: int = 0
    context_chars: int = 0
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": CARD_SCHEMA,
            "name": self.name,
            "kind": self.kind,
            "capabilities": list(self.capabilities),
            "tools": list(self.tools),
            "weights": self.weights,
            "digest": self.digest,
            "model": self.model,
            "endpoint": self.endpoint,
            "protocol": self.protocol,
            "key_env": self.key_env,
            "latency_ms": self.latency_ms,
            "latency_samples": self.latency_samples,
            "latency_p95_ms": self.latency_p95_ms,
            "accuracy": self.accuracy,
            "examples": self.examples,
            "context_chars": self.context_chars,
            "note": self.note,
        }

    def summary(self) -> str:
        if self.latency_ms is None:
            speed = "speed unmeasured"
        elif self.latency_samples > 1:
            speed = (
                f"{self.latency_ms:.2f} ms/question "
                f"(median of {self.latency_samples}"
            )
            if self.latency_p95_ms is not None:
                speed += f", p95 {self.latency_p95_ms:.2f}"
            speed += ")"
        else:
            speed = f"{self.latency_ms:.2f} ms/question"
        quality = (
            f"accuracy {self.accuracy:.2f}"
            if self.accuracy is not None
            else "accuracy unmeasured"
        )
        if self.kind == "provider":
            return f"{self.name} (provider {self.model}, {speed}, {quality})"
        return f"{self.name} ({self.kind}, {speed}, {quality})"


@dataclass(frozen=True)
class Decision:
    """Which model answers, and what else could have."""

    card: ModelCard
    reason: str
    alternatives: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    tail_spread: float = TAIL_SPREAD
    require_calm: bool = False


@dataclass(frozen=True)
class Adaptation:
    """What one round of self-training produced, and whether it was kept."""

    name: str
    passed: bool
    threshold: float
    accuracy: float
    lexical_accuracy: float
    held_out_examples: int
    trained_examples: int
    training_pairs: int
    latency_ms: float | None
    card: ModelCard | None


@dataclass(frozen=True)
class Answer:
    """What one model said, and how long it took to say it."""

    model: str
    text: str
    latency_ms: float


@dataclass(frozen=True)
class Score:
    """How much of the verified answers one card actually said."""

    name: str
    examples: int
    accuracy: float
    latency_ms: float | None
    recalls: tuple[float, ...]
    card: ModelCard


class VirtualOS:
    """The kernel: cards in, a verified model out, or a refusal."""

    def __init__(self, root: str | Path = DEFAULT_ROOT) -> None:
        self.root = Path(root).resolve()

    # -- settings -------------------------------------------------------

    def default_tail_spread(self) -> float:
        """The guardrail this registry asks for, or the built-in default.

        A settings file that exists but cannot be read or understood is an
        error, not a reason to fall back: silently reverting to 2x would be a
        policy change nobody asked for.
        """

        path = self.root / "registry.json"
        if not path.is_file():
            return TAIL_SPREAD
        try:
            if path.stat().st_size > MAX_CARD_BYTES:
                raise VirtualOSError("registry settings exceed 16 KB")
            payload = json.loads(path.read_text(encoding="utf-8"))
        except VirtualOSError:
            raise
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise VirtualOSError(f"cannot read registry settings: {exc}") from exc
        if not isinstance(payload, dict):
            raise VirtualOSError("registry settings must be a JSON object")
        unknown = set(payload) - {"schema", "tail_spread"}
        if unknown:
            raise VirtualOSError(
                f"unknown registry fields: {', '.join(sorted(unknown))}"
            )
        if payload.get("schema") != REGISTRY_SCHEMA:
            raise VirtualOSError(
                f"registry settings must use schema {REGISTRY_SCHEMA}"
            )
        return _spread_factor(payload.get("tail_spread", TAIL_SPREAD))

    def set_tail_spread(self, value: float) -> float:
        """Record the guardrail future resolutions in this registry use."""

        spread = _spread_factor(value)
        _write_json(
            self.root / "registry.json",
            {"schema": REGISTRY_SCHEMA, "tail_spread": spread},
        )
        return spread

    # -- cards ----------------------------------------------------------

    def scan(self) -> tuple[tuple[ModelCard, ...], tuple[str, ...]]:
        """Every usable card, and a problem for each unusable one.

        A card is not skipped because it is broken: it is reported. A kernel
        that silently drops a card would answer from a registry nobody can see.
        """

        directory = self.root / "models"
        if not directory.is_dir():
            return (), ()
        cards: list[ModelCard] = []
        problems: list[str] = []
        for path in sorted(directory.glob("*.card.json")):
            try:
                cards.append(self._load_card(path))
            except (OSError, ValueError) as exc:
                problems.append(f"{path.name}: {exc}")
        return tuple(sorted(cards, key=lambda card: card.name)), tuple(problems)

    def register(
        self,
        *,
        name: str,
        kind: str,
        capabilities: Sequence[str],
        tools: Sequence[str] = (),
        weights: str | Path | None = None,
        model: str | None = None,
        endpoint: str | None = None,
        protocol: str | None = None,
        key_env: str | None = None,
        latency_ms: float | None = None,
        latency_samples: int = 0,
        latency_p95_ms: float | None = None,
        accuracy: float | None = None,
        examples: int = 0,
        context_chars: int = 0,
        note: str = "",
        replace: bool = False,
    ) -> ModelCard:
        """Keep an artifact as a card, copying its weights under the root.

        The weights are read once, hashed, loaded, and copied here, so a card
        never points at a file someone else can change underneath it. The card
        written is the card read back: what is validated is what will be used.
        """

        name = self._identifier(name, "name")
        if kind not in KINDS:
            raise VirtualOSError(f"kind must be one of {', '.join(KINDS)}")
        capabilities = self._names(list(capabilities), "capabilities", least=1)
        tools = self._names(list(tools), "tools", least=0)
        (
            latency_ms,
            latency_samples,
            latency_p95_ms,
            accuracy,
            examples,
            context_chars,
            note,
        ) = self._numbers(
            latency_ms,
            latency_samples,
            latency_p95_ms,
            accuracy,
            examples,
            context_chars,
            note,
        )
        model = self._provider_text(kind, model, "model", 200)
        endpoint = self._provider_text(kind, endpoint, "endpoint", 500)
        protocol = self._provider_protocol(kind, protocol)
        key_env = self._provider_key(kind, key_env)
        stored: str | None = None
        digest: str | None = None
        if kind == "ranker":
            if not weights:
                raise VirtualOSError("a ranker card needs a weights file")
            owned = self._own_weights(Path(weights), name)
            try:
                load_ranker(owned)
            except (OSError, ValueError) as exc:
                raise VirtualOSError(f"weights are not a usable ranker: {exc}") from exc
            stored = owned.relative_to(self.root).as_posix()
            digest = _digest(owned)
        elif kind == "provider":
            if weights is not None:
                raise VirtualOSError("a provider card has no weights")
            if model is None or endpoint is None:
                raise VirtualOSError("a provider card needs a model and an endpoint")
            if not endpoint.startswith(("http://", "https://")):
                raise VirtualOSError("a provider endpoint must be an http(s) URL")
        elif weights is not None:
            raise VirtualOSError("a lexical card has no weights")
        card = ModelCard(
            name=name,
            kind=kind,
            capabilities=capabilities,
            tools=tools,
            weights=stored,
            digest=digest,
            model=model,
            endpoint=endpoint,
            protocol=protocol,
            key_env=key_env,
            latency_ms=latency_ms,
            latency_samples=latency_samples,
            latency_p95_ms=latency_p95_ms,
            accuracy=accuracy,
            examples=examples,
            context_chars=context_chars,
            note=note,
        )
        self._verify(card)
        target = self.root / "models" / f"{name}.card.json"
        if target.exists() and not replace:
            raise VirtualOSError(
                f"a card named {name} already exists; pass --replace to update it"
            )
        _write_json(target, card.as_dict())
        return self._load_card(target)

    # -- selection ------------------------------------------------------

    def resolve(
        self,
        capability: str,
        tools: Sequence[str] = (),
        prefer: str = "fastest",
        tail_spread: float | None = None,
        require_calm: bool = False,
    ) -> Decision:
        """The model to answer with, or a refusal naming what exists.

        ``tail_spread`` is how far a measured p95 may sit above its median
        before the choice is reported as stalling; it defaults to the module
        constant, so a caller that does not care still gets the guardrail.
        ``require_calm`` turns the warning into a filter: a card that stalls is
        not allowed to answer, and if every candidate stalls the resolution is
        refused rather than downgraded to a warning. A card with no measured
        tail is not treated as stalling -- there is no evidence against it.
        """

        capability = self._identifier(capability, "capability")
        wanted = tuple(self._identifier(tool, "tool") for tool in tools)
        if prefer not in PREFERENCES:
            raise VirtualOSError(f"prefer must be one of {', '.join(PREFERENCES)}")
        if tail_spread is None:
            tail_spread = self.default_tail_spread()
        tail_spread = _spread_factor(tail_spread)
        cards, problems = self.scan()
        if problems:
            raise VirtualOSError(
                "registry has unusable cards: " + "; ".join(problems)
            )
        if not cards:
            raise VirtualOSError(
                f"no virtual models are registered in {self.root}; "
                "run `kosika vmos adapt` to make one"
            )
        matching = [
            card
            for card in cards
            if capability in card.capabilities and set(wanted) <= set(card.tools)
        ]
        known = sorted({name for card in cards for name in card.capabilities})
        if not matching:
            raised = f" with tools {', '.join(wanted)}" if wanted else ""
            raise VirtualOSError(
                f"no virtual model serves {capability!r}{raised}; "
                f"registered capabilities: {', '.join(known) or 'none'}"
            )
        alternatives = tuple(card.name for card in matching)
        stalling: list[tuple[ModelCard, float]] = []
        if require_calm:
            calm, stalling = self._calm_split(matching, tail_spread)
            for excluded, _ in stalling:
                self._journal_stall(excluded, tail_spread)
            if not calm:
                described = ", ".join(
                    f"{card.name} {spread:.1f}x" for card, spread in stalling
                )
                raise VirtualOSError(
                    f"every candidate for {capability!r} stalls: {described} "
                    f"(limit {tail_spread:g}x); loosen --tail-spread or stop "
                    "requiring calm"
                )
            matching = calm
        if prefer == "fastest":
            measured = [card for card in matching if card.latency_ms is not None]
            if not measured:
                raise VirtualOSError(
                    "no candidate has a measured latency; run `kosika vmos bench` "
                    "or `kosika vmos adapt` before asking for the fastest"
                )
            card = min(
                measured,
                key=lambda item: (
                    item.latency_ms or 0.0,
                    -(item.accuracy or 0.0),
                    item.name,
                ),
            )
            reason = f"fastest measured ({card.latency_ms:.2f} ms/question)"
            if card.latency_samples > 1:
                reason += f", median of {card.latency_samples} calls"
                if card.latency_p95_ms is not None:
                    reason += f", p95 {card.latency_p95_ms:.2f} ms"
        elif prefer == "steady":
            measured = [
                card
                for card in matching
                if card.latency_p95_ms is not None and card.latency_samples > 1
            ]
            if not measured:
                raise VirtualOSError(
                    "no candidate has a measured tail; call a card at least "
                    "twice (or run `kosika vmos bench --card`) before asking "
                    "for the steadiest"
                )
            card = min(
                measured,
                key=lambda item: (
                    item.latency_p95_ms or 0.0,
                    item.latency_ms if item.latency_ms is not None else float("inf"),
                    -(item.accuracy or 0.0),
                    item.name,
                ),
            )
            reason = (
                f"steadiest measured tail (p95 {card.latency_p95_ms:.2f} "
                "ms/question"
            )
            if card.latency_samples > 1:
                reason += f" over {card.latency_samples} calls"
            if card.latency_ms is not None:
                reason += f", median {card.latency_ms:.2f} ms"
            reason += ")"
        else:
            measured = [card for card in matching if card.accuracy is not None]
            if not measured:
                raise VirtualOSError(
                    "no candidate has a measured accuracy; run `kosika vmos adapt` "
                    "before asking for the strongest"
                )
            card = min(
                measured,
                key=lambda item: (
                    -(item.accuracy or 0.0),
                    item.latency_ms if item.latency_ms is not None else float("inf"),
                    item.name,
                ),
            )
            reason = f"highest measured accuracy ({card.accuracy:.2f})"
        if stalling:
            reason += "; calm only, skipped " + ", ".join(
                f"{card.name} ({spread:.1f}x)" for card, spread in stalling
            )
        warnings = self._tail_warnings(card, matching, tail_spread)
        if warnings:
            self._journal_stall(card, tail_spread)
        return Decision(
            card=card,
            reason=reason,
            alternatives=alternatives,
            warnings=warnings,
            tail_spread=tail_spread,
            require_calm=require_calm,
        )

    @staticmethod
    def _tail_warnings(
        card: ModelCard, candidates: Sequence[ModelCard], limit: float
    ) -> tuple[str, ...]:
        """Say so when the chosen card's slow calls are a different regime.

        A p95 several times the median is not noise: it is a second, slower
        way the card sometimes behaves, and someone waiting on the answer
        feels it. The choice still follows the preference asked for -- a
        stalling card is sometimes the only one that serves a capability --
        but it is reported with that fact attached rather than passed off as
        smooth.
        """

        spread = _stall_spread(card)
        if spread is None or spread <= limit:
            return ()
        message = (
            f"{card.name}'s measured p95 is {spread:.1f}x its median "
            f"({card.latency_p95_ms:.2f} vs {card.latency_ms:.2f} ms), "
            f"above the {limit:g}x guardrail"
        )
        calmer: list[tuple[float, float, str]] = []
        for item in candidates:
            if item.name == card.name:
                continue
            other = _stall_spread(item)
            if other is None or item.latency_p95_ms is None:
                continue
            if other < spread:
                calmer.append((other, item.latency_p95_ms, item.name))
        if calmer:
            other_spread, other_p95, other_name = min(calmer)
            message += (
                f"; {other_name} has a calmer tail (p95 {other_p95:.2f} ms, "
                f"{other_spread:.1f}x its median)"
            )
        else:
            message += "; no other measured candidate has a calmer tail"
        return (message,)

    @staticmethod
    def _calm_split(
        candidates: Sequence[ModelCard], limit: float
    ) -> tuple[list[ModelCard], list[tuple[ModelCard, float]]]:
        """Candidates that are not stalling, and the ones that are, with spreads."""

        calm: list[ModelCard] = []
        stalling: list[tuple[ModelCard, float]] = []
        for card in candidates:
            spread = _stall_spread(card)
            if spread is not None and spread > limit:
                stalling.append((card, spread))
            else:
                calm.append(card)
        return calm, stalling

    def record(
        self,
        decision: Decision,
        capability: str,
        tools: Sequence[str] = (),
        prefer: str = "fastest",
    ) -> Path:
        """Append the choice to the dispatch journal, so it can be replayed."""

        entry = {
            "at": datetime.now(timezone.utc).isoformat(),
            "capability": capability,
            "tools": list(tools),
            "prefer": prefer,
            "model": decision.card.name,
            "kind": decision.card.kind,
            "digest": decision.card.digest,
            "latency_ms": decision.card.latency_ms,
            "latency_p95_ms": decision.card.latency_p95_ms,
            "accuracy": decision.card.accuracy,
            "reason": decision.reason,
            "warnings": list(decision.warnings),
            "tail_spread": decision.tail_spread,
            "require_calm": decision.require_calm,
        }
        path = self.root / "dispatch.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, sort_keys=True) + "\n")
        return path

    # -- running --------------------------------------------------------

    def rank(
        self,
        card: ModelCard,
        query: str,
        passages: Sequence[Passage],
    ) -> list[tuple[float, Passage]]:
        """Score passages with the model a card names.

        The digest is checked again here rather than only at scan time: the
        weights are read now, so they are the thing that must be verified now.
        """

        if card.kind == "provider":
            raise VirtualOSError(
                f"{card.name} is a provider card: it does not rank passages"
            )
        if card.kind == "lexical":
            return _lexical_rank(query, tuple(passages))
        if card.weights is None or card.digest is None:
            raise VirtualOSError(f"{card.name} has no weights to run")
        path = self.root / card.weights
        if not path.is_file() or _digest(path) != card.digest:
            raise VirtualOSError(f"weights for {card.name} changed or are missing")
        try:
            ranker = load_ranker(path)
        except (OSError, ValueError) as exc:
            raise VirtualOSError(f"weights for {card.name} are not usable: {exc}") from exc
        scored = [(ranker.score(query, passage.text), passage) for passage in passages]
        scored.sort(key=lambda item: (-item[0], item[1].source, item[1].start_line))
        return scored

    def guardrail_trips(self) -> dict[str, dict[str, Any]]:
        """How often each card has tripped the tail guardrail.

        Trips are counted, not journalled: the file keeps one small entry per
        card, so a server that resolves for months reads the same bytes as on
        its first day. A card with no trips has no entry.
        """

        trips: dict[str, dict[str, Any]] = {}
        for name, entry in self._read_stalls().items():
            count = entry.get("count")
            if not isinstance(count, int) or isinstance(count, bool) or count < 1:
                continue
            spread = entry.get("last_spread")
            moment = entry.get("last_at")
            trips[name] = {
                "count": count,
                "last_spread": (
                    float(spread)
                    if isinstance(spread, (int, float))
                    and not isinstance(spread, bool)
                    and math.isfinite(spread)
                    else None
                ),
                "last_at": moment if isinstance(moment, str) else None,
            }
        return trips

    def _read_stalls(self) -> dict[str, dict[str, Any]]:
        """The stall summary, refusing a file that cannot be understood."""

        path = self.root / "stalls.json"
        if not path.is_file():
            return {}
        try:
            if path.stat().st_size > MAX_CARD_BYTES:
                raise VirtualOSError("stall summary is larger than a card")
            payload = json.loads(path.read_text(encoding="utf-8"))
        except VirtualOSError:
            raise
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise VirtualOSError(f"cannot read the stall summary: {exc}") from exc
        if not isinstance(payload, dict):
            raise VirtualOSError("stall summary must be a JSON object")
        if payload.get("schema") != STALLS_SCHEMA:
            raise VirtualOSError(
                f"stall summary must use schema {STALLS_SCHEMA}"
            )
        cards = payload.get("cards")
        if not isinstance(cards, dict):
            raise VirtualOSError("stall summary must map cards to counts")
        return {
            name: entry
            for name, entry in cards.items()
            if isinstance(name, str) and isinstance(entry, dict)
        }

    def _journal_stall(self, card: ModelCard, limit: float) -> Path:
        """Count one guardrail trip for this card.

        No prompt and no answer text, for the same reason the latency ledger
        keeps none: the count is about the model's behavior, not the question.
        The summary is rewritten atomically, so a reader never sees half a
        count, and it holds at most ``MAX_STALL_CARDS`` cards.
        """

        if card.latency_ms is None or card.latency_p95_ms is None:
            raise VirtualOSError("cannot journal a trip for an unmeasured card")
        stalls = self._read_stalls()
        previous = stalls.get(card.name, {}).get("count")
        count = (
            previous + 1
            if isinstance(previous, int) and not isinstance(previous, bool)
            else 1
        )
        spread = round(card.latency_p95_ms / card.latency_ms, 3)
        stalls[card.name] = {
            "provider_model": card.model,
            "median_ms": card.latency_ms,
            "p95_ms": card.latency_p95_ms,
            "spread": spread,
            "limit": limit,
            "count": count,
            "last_spread": spread,
            "last_at": datetime.now(timezone.utc).isoformat(),
        }
        if len(stalls) > MAX_STALL_CARDS:
            newest = sorted(
                stalls.items(),
                key=lambda item: str(item[1].get("last_at") or ""),
                reverse=True,
            )
            stalls = dict(newest[:MAX_STALL_CARDS])
        path = self.root / "stalls.json"
        _write_json(
            path, {"schema": STALLS_SCHEMA, "cards": stalls}
        )
        return path

    def answer(
        self,
        card: ModelCard,
        prompt: str,
        *,
        transport: Transport | None = None,
        timeout: float = 60.0,
        record: bool = False,
    ) -> Answer:
        """Ask a provider card its one question, and time the answer.

        The key is read from the environment variable the card names, here and
        only here: a card can be copied, inspected, and committed without
        carrying a secret. A card that names a variable which is not set is
        refused rather than sent unauthenticated.
        """

        if card.kind != "provider":
            raise VirtualOSError(
                f"{card.name} is a {card.kind} card: it ranks passages, "
                "it does not answer"
            )
        if not isinstance(prompt, str) or not prompt.strip():
            raise VirtualOSError("a prompt is required")
        provider = self.provider_for(card, transport=transport, timeout=timeout)
        start = time.perf_counter()
        try:
            response = provider.complete(
                ModelRequest(messages=(ChatMessage(role="user", content=prompt),))
            )
        except (ModelProviderError, OSError, TypeError, ValueError) as exc:
            raise VirtualOSError(f"{card.name} did not answer: {exc}") from exc
        elapsed = (time.perf_counter() - start) * 1000.0
        answer = Answer(
            model=card.model or "",
            text=response.content or "",
            latency_ms=max(elapsed, 0.001),
        )
        self._journal_latency(card, answer.latency_ms)
        card = self._settle_latency(card)
        if record:
            self._journal_call(card, prompt, answer)
        return answer

    def provider_for(
        self,
        card: ModelCard,
        *,
        transport: Transport | None = None,
        timeout: float = 60.0,
        think: bool | None = False,
    ) -> OpenAICompatibleProvider:
        """The endpoint a card names, built with the key from its environment.

        A run, a served gateway, and a probe all come through here, so they
        read the same card the same way and none of them needs to know how a
        card holds a secret. The key is looked up when the provider is built;
        a card that names a variable which is unset is refused rather than
        sent unauthenticated.
        """

        if card.kind != "provider":
            raise VirtualOSError(
                f"{card.name} is a {card.kind} card: it has no endpoint to call"
            )
        if (
            not isinstance(timeout, (int, float))
            or isinstance(timeout, bool)
            or timeout <= 0
        ):
            raise VirtualOSError("timeout must be a positive number of seconds")
        if card.key_env is not None and not os.environ.get(card.key_env):
            raise VirtualOSError(
                f"{card.name} names {card.key_env} for its key, which is not set"
            )
        return OpenAICompatibleProvider(
            card.endpoint or "",
            card.model or "",
            api_key=os.environ.get(card.key_env) if card.key_env else None,
            protocol=card.protocol or "openai",
            timeout=float(timeout),
            transport=transport,
            think=think,
        )

    def probe(
        self,
        name: str,
        prompt: str,
        *,
        transport: Transport | None = None,
        timeout: float = 60.0,
    ) -> tuple[Answer, ModelCard]:
        """Ask one card a real question and roll its speed into the ledger.

        The answer's own milliseconds are returned, and the card comes back
        holding the median of every call measured so far, so one probe moves a
        speed estimate instead of replacing it.
        """

        card = self._card(name)
        answer = self.answer(
            card, prompt, transport=transport, timeout=timeout, record=True
        )
        return answer, self._card(name)

    def score(
        self,
        name: str,
        examples: Sequence[tuple[str, str]],
        *,
        transport: Transport | None = None,
        timeout: float = 60.0,
        limit: int | None = None,
        record: bool = True,
    ) -> Score:
        """Ask one card the questions a person already answered.

        Accuracy is a recall measure: for each verified answer, the share of
        its content words the model actually said, averaged over the questions.
        A card cannot score above the words a person verified, an empty answer
        scores zero, and a paraphrase that reuses none of them scores zero too
        -- the number understates intelligence, which is the safe direction for
        a claim the kernel will later choose on. The measurement and the cost it
        took are written to the card and to ``scores.jsonl`` so either can be
        replayed rather than trusted.
        """

        card = self._card(name)
        if card.kind != "provider":
            raise VirtualOSError(
                f"{card.name} is a {card.kind} card: it ranks passages, "
                "it does not answer questions"
            )
        asked = list(examples)
        if not asked:
            raise VirtualOSError("scoring needs at least one verified question")
        if len(asked) > 64:
            raise VirtualOSError("scoring asks at most 64 questions at a time")
        if limit is not None:
            if type(limit) is not int or limit < 1:
                raise VirtualOSError("limit must be a positive whole number")
            asked = asked[:limit]
        recalls: list[float] = []
        latencies: list[float] = []
        results: list[dict[str, Any]] = []
        for question, expected in asked:
            if not isinstance(question, str) or not question.strip():
                raise VirtualOSError("every scored question needs text")
            if not isinstance(expected, str) or not expected.strip():
                raise VirtualOSError("every scored question needs its verified answer")
            wanted = _terms(expected)
            if not wanted:
                raise VirtualOSError(
                    f"the verified answer to {question.strip()[:60]!r} has no "
                    "content words to score against"
                )
            answer = self.answer(
                card, question, transport=transport, timeout=timeout
            )
            got = _terms(answer.text)
            recall = len(wanted & got) / len(wanted)
            recalls.append(recall)
            latencies.append(answer.latency_ms)
            results.append(
                {
                    "question_chars": len(question),
                    "recall": recall,
                    "latency_ms": answer.latency_ms,
                    "answer_chars": len(answer.text),
                }
            )
        accuracy = sum(recalls) / len(recalls)
        measured = max(statistics.median(latencies), 0.001)
        card = self._card(card.name)
        if record:
            self._journal_score(card, accuracy, measured, results)
        card = self._reregister(
            card,
            accuracy=accuracy,
            examples=len(asked),
        )
        return Score(
            name=card.name,
            examples=len(asked),
            accuracy=accuracy,
            latency_ms=(
                card.latency_ms if card.latency_ms is not None else measured
            ),
            recalls=tuple(recalls),
            card=card,
        )

    def _card(self, name: str) -> ModelCard:
        cards, problems = self.scan()
        if problems:
            raise VirtualOSError("registry has unusable cards: " + "; ".join(problems))
        card = next((item for item in cards if item.name == name), None)
        if card is None:
            raise VirtualOSError(
                f"no card named {name!r} is registered in {self.root}"
            )
        return card

    def _journal_score(
        self,
        card: ModelCard,
        accuracy: float,
        latency_ms: float,
        results: Sequence[dict[str, Any]],
    ) -> Path:
        entry = {
            "at": datetime.now(timezone.utc).isoformat(),
            "model": card.name,
            "provider_model": card.model,
            "examples": len(results),
            "accuracy": accuracy,
            "latency_ms": latency_ms,
            "rolling_latency_ms": card.latency_ms,
            "rolling_p95_ms": card.latency_p95_ms,
            "results": list(results),
        }
        path = self.root / "scores.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, sort_keys=True) + "\n")
        return path

    def _reregister(
        self,
        card: ModelCard,
        *,
        latency_ms: float | None = None,
        latency_samples: int | None = None,
        latency_p95_ms: float | None = None,
        accuracy: float | None = None,
        examples: int | None = None,
    ) -> ModelCard:
        return self.register(
            name=card.name,
            kind=card.kind,
            capabilities=card.capabilities,
            tools=card.tools,
            weights=(self.root / card.weights) if card.weights else None,
            model=card.model,
            endpoint=card.endpoint,
            protocol=card.protocol,
            key_env=card.key_env,
            latency_ms=card.latency_ms if latency_ms is None else latency_ms,
            latency_samples=(
                card.latency_samples
                if latency_samples is None
                else latency_samples
            ),
            latency_p95_ms=(
                card.latency_p95_ms
                if latency_p95_ms is None
                else latency_p95_ms
            ),
            accuracy=card.accuracy if accuracy is None else accuracy,
            examples=card.examples if examples is None else examples,
            context_chars=card.context_chars,
            note=card.note,
            replace=True,
        )

    def measured_latencies(self, card: ModelCard) -> tuple[float, ...]:
        """The most recent measured millisecond counts for this card's model.

        Only measurements are read. A number typed into a card by hand is a
        claim, and a claim is not evidence, so it never becomes a sample. A
        sample measured against a different provider model is dropped too:
        pointing a card at a new model starts its history over rather than
        lending the old model's speed to the new one.
        """

        path = self.root / "latency.jsonl"
        if not path.is_file():
            return ()
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise VirtualOSError(
                f"cannot read the latency ledger: {exc}"
            ) from exc
        samples: list[float] = []
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict):
                continue
            if entry.get("model") != card.name:
                continue
            if entry.get("provider_model") != card.model:
                continue
            value = entry.get("latency_ms")
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or value <= 0
            ):
                continue
            samples.append(float(value))
        return tuple(samples[-LATENCY_WINDOW:])

    def _journal_latency(self, card: ModelCard, latency_ms: float) -> Path:
        """Append one measured call to the latency ledger, and nothing else.

        No prompt and no answer text is kept here: this file exists to answer
        "how fast is it, really", not "what was asked". The call journal stays
        opt-in behind ``record``.
        """

        entry = {
            "at": datetime.now(timezone.utc).isoformat(),
            "model": card.name,
            "provider_model": card.model,
            "latency_ms": latency_ms,
        }
        path = self.root / "latency.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, sort_keys=True) + "\n")
        return path

    def _settle_latency(self, card: ModelCard) -> ModelCard:
        """Set the card's speed to the median of what has actually been measured.

        The p95 of the same window is kept beside it: a median hides the slow
        calls, and a slow tail is the part someone waiting on the answer feels.
        Selection still orders by the median; the tail is visible next to it.
        """

        current = self._card(card.name)
        samples = self.measured_latencies(current)
        if not samples:
            return current
        median = max(statistics.median(samples), 0.001)
        p95 = _p95(samples)
        if (
            current.latency_ms == median
            and current.latency_samples == len(samples)
            and current.latency_p95_ms == p95
        ):
            return current
        return self._reregister(
            current,
            latency_ms=median,
            latency_samples=len(samples),
            latency_p95_ms=p95,
        )

    def _journal_call(self, card: ModelCard, prompt: str, answer: Answer) -> Path:
        entry = {
            "at": datetime.now(timezone.utc).isoformat(),
            "model": card.name,
            "provider_model": card.model,
            "latency_ms": answer.latency_ms,
            "prompt_chars": len(prompt),
            "answer_chars": len(answer.text),
        }
        path = self.root / "calls.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, sort_keys=True) + "\n")
        return path

    # -- self-training --------------------------------------------------

    def adapt(
        self,
        profile: str | Path,
        name: str,
        capabilities: Sequence[str],
        tools: Sequence[str] = (),
        *,
        holdout: int = 1,
        min_accuracy: float = 0.8,
        min_train_examples: int = 2,
        config: TrainingConfig | None = None,
        note: str = "",
        replace: bool = True,
        samples: int = 3,
    ) -> Adaptation:
        """Train weights from verified examples and keep them only if gated.

        The gate is the point. Weights fitted here are an artifact Kosika made
        for itself, so they are held to examples they were not trained on and
        refused otherwise; a profile that cannot clear the threshold keeps
        whatever answered before.
        """

        name = self._identifier(name, "name")
        capabilities = self._names(list(capabilities), "capabilities", least=1)
        tools = self._names(list(tools), "tools", least=0)
        if not isinstance(min_accuracy, (int, float)) or isinstance(
            min_accuracy, bool
        ):
            raise VirtualOSError("min_accuracy must be a number from 0 to 1")
        if not 0.0 <= float(min_accuracy) <= 1.0:
            raise VirtualOSError("min_accuracy must be from 0 to 1")
        settings = config or TrainingConfig()
        training = build_training_set(profile, settings)
        fit, held_out = split_training_set(
            training, holdout, settings.seed, min_train_examples
        )
        model = train_ranker(fit, settings)
        scored = evaluate_ranker(model, held_out.pairs)
        lexical = evaluate_lexical(held_out.pairs)
        held_out_examples = len({pair.example for pair in held_out.pairs})
        trained_examples = len({pair.example for pair in fit.pairs})
        if scored["accuracy"] < min_accuracy:
            return Adaptation(
                name=name,
                passed=False,
                threshold=float(min_accuracy),
                accuracy=scored["accuracy"],
                lexical_accuracy=lexical["accuracy"],
                held_out_examples=held_out_examples,
                trained_examples=trained_examples,
                training_pairs=len(fit.pairs),
                latency_ms=None,
                card=None,
            )
        specialist = VirtualModelProvider(_NoopProvider(), profile)
        queries = [example.task for example in specialist.examples][:3]
        latency = _measure(model, specialist.passages, queries, samples)
        directory = self.root / "weights"
        directory.mkdir(parents=True, exist_ok=True)
        written = model.save(directory / f"{name}.ranker.json")
        card = self.register(
            name=name,
            kind="ranker",
            capabilities=capabilities,
            tools=tools,
            weights=written,
            latency_ms=latency,
            accuracy=scored["accuracy"],
            examples=len(specialist.examples),
            context_chars=specialist.max_context_chars,
            note=note,
            replace=replace,
        )
        return Adaptation(
            name=name,
            passed=True,
            threshold=float(min_accuracy),
            accuracy=scored["accuracy"],
            lexical_accuracy=lexical["accuracy"],
            held_out_examples=held_out_examples,
            trained_examples=trained_examples,
            training_pairs=len(fit.pairs),
            latency_ms=latency,
            card=card,
        )

    # -- validation -----------------------------------------------------

    def _load_card(self, path: Path) -> ModelCard:
        try:
            if path.stat().st_size > MAX_CARD_BYTES:
                raise VirtualOSError("model card exceeds 16 KB")
            payload = json.loads(path.read_text(encoding="utf-8"))
        except VirtualOSError:
            raise
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise VirtualOSError(f"cannot read model card: {exc}") from exc
        if not isinstance(payload, dict):
            raise VirtualOSError("model card must be a JSON object")
        unknown = set(payload) - _ALLOWED
        if unknown:
            raise VirtualOSError(f"unknown fields: {', '.join(sorted(unknown))}")
        missing = (_ALLOWED - _OPTIONAL) - set(payload)
        if missing:
            raise VirtualOSError(f"missing fields: {', '.join(sorted(missing))}")
        if payload.get("schema") != CARD_SCHEMA:
            raise VirtualOSError(f"card must use schema {CARD_SCHEMA}")
        name = self._identifier(payload.get("name"), "name")
        kind = payload.get("kind")
        if kind not in KINDS:
            raise VirtualOSError(f"kind must be one of {', '.join(KINDS)}")
        capabilities = self._names(payload.get("capabilities"), "capabilities", least=1)
        tools = self._names(payload.get("tools"), "tools", least=0)
        weights = payload.get("weights")
        digest = payload.get("digest")
        if kind == "ranker":
            if not isinstance(weights, str) or not weights:
                raise VirtualOSError("a ranker card needs a weights path")
            normalized = Path(weights)
            if normalized.is_absolute() or ".." in normalized.parts:
                raise VirtualOSError("weights path must stay inside the model root")
            if not isinstance(digest, str) or not _DIGEST.match(digest):
                raise VirtualOSError("a ranker card needs the sha256 of its weights")
            weights = normalized.as_posix()
        else:
            if weights is not None or digest is not None:
                raise VirtualOSError("a lexical card has no weights to identify")
        model = self._provider_text(kind, payload.get("model"), "model", 200)
        endpoint = self._provider_text(
            kind, payload.get("endpoint"), "endpoint", 500
        )
        protocol = self._provider_protocol(kind, payload.get("protocol"))
        key_env = self._provider_key(kind, payload.get("key_env"))
        if kind == "provider":
            if model is None or endpoint is None:
                raise VirtualOSError("a provider card needs a model and an endpoint")
            if not endpoint.startswith(("http://", "https://")):
                raise VirtualOSError("a provider endpoint must be an http(s) URL")
        (
            latency_ms,
            latency_samples,
            latency_p95_ms,
            accuracy,
            examples,
            context_chars,
            note,
        ) = self._numbers(
            payload.get("latency_ms"),
            payload.get("latency_samples"),
            payload.get("latency_p95_ms"),
            payload.get("accuracy"),
            payload.get("examples"),
            payload.get("context_chars"),
            payload.get("note"),
        )
        card = ModelCard(
            name=name,
            kind=kind,
            capabilities=capabilities,
            tools=tools,
            weights=weights,
            digest=digest,
            model=model,
            endpoint=endpoint,
            protocol=protocol,
            key_env=key_env,
            latency_ms=latency_ms,
            latency_samples=latency_samples,
            latency_p95_ms=latency_p95_ms,
            accuracy=accuracy,
            examples=examples,
            context_chars=context_chars,
            note=note,
        )
        self._verify(card)
        return card

    def _verify(self, card: ModelCard) -> None:
        if card.kind != "ranker":
            return
        path = (self.root / (card.weights or "")).resolve()
        try:
            path.relative_to(self.root)
        except ValueError:
            raise VirtualOSError("weights must live inside the model root") from None
        if not path.is_file():
            raise VirtualOSError(f"weights are missing: {card.weights}")
        if _digest(path) != card.digest:
            raise VirtualOSError(f"weights do not match their digest: {card.weights}")

    def _own_weights(self, weights: Path, name: str) -> Path:
        directory = self.root / "weights"
        source = weights.resolve()
        if source.parent == directory.resolve() and source.name == f"{name}.ranker.json":
            return source
        try:
            data = source.read_bytes()
        except OSError as exc:
            raise VirtualOSError(f"cannot read weights: {exc}") from exc
        target = directory / f"{name}.ranker.json"
        _write_bytes(target, data)
        return target

    @staticmethod
    def _provider_text(
        kind: Any, value: Any, what: str, limit: int
    ) -> str | None:
        if kind != "provider":
            if value is not None:
                raise VirtualOSError(f"only a provider card has a {what}")
            return None
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise VirtualOSError(
                f"{what} must be text of at most {limit} characters"
            )
        return value.strip()

    @staticmethod
    def _provider_protocol(kind: Any, value: Any) -> str | None:
        if kind != "provider":
            if value is not None:
                raise VirtualOSError("only a provider card has a protocol")
            return None
        protocol = value or "openai"
        if protocol not in MODEL_PROTOCOLS:
            raise VirtualOSError(
                f"protocol must be one of {', '.join(MODEL_PROTOCOLS)}"
            )
        return protocol

    @staticmethod
    def _provider_key(kind: Any, value: Any) -> str | None:
        if kind != "provider":
            if value is not None:
                raise VirtualOSError("only a provider card names a key variable")
            return None
        if value is None:
            return None
        if not isinstance(value, str) or not _ENV.match(value):
            raise VirtualOSError(
                "key_env must be an uppercase environment variable name"
            )
        return value

    @staticmethod
    def _identifier(value: Any, what: str) -> str:
        if not isinstance(value, str) or not _NAME.match(value):
            raise VirtualOSError(
                f"{what} must be lowercase letters, digits, '.', '_' or '-', "
                "starting with a letter or digit, up to 64 characters"
            )
        return value

    @staticmethod
    def _names(value: Any, what: str, *, least: int) -> tuple[str, ...]:
        if not isinstance(value, list) or not least <= len(value) <= 32:
            raise VirtualOSError(f"{what} must be a list of {least} to 32 names")
        names = tuple(VirtualOS._identifier(item, what) for item in value)
        if len(set(names)) != len(names):
            raise VirtualOSError(f"{what} names must be unique")
        return names

    @staticmethod
    def _numbers(
        latency_ms: Any,
        latency_samples: Any,
        latency_p95_ms: Any,
        accuracy: Any,
        examples: Any,
        context_chars: Any,
        note: Any,
    ) -> tuple[float | None, int, float | None, float | None, int, int, str]:
        if latency_ms is not None and (
            isinstance(latency_ms, bool)
            or not isinstance(latency_ms, (int, float))
            or latency_ms <= 0
        ):
            raise VirtualOSError("latency_ms must be a positive measurement or null")
        if latency_samples is None:
            latency_samples = 0
        if type(latency_samples) is not int or latency_samples < 0:
            raise VirtualOSError(
                "latency_samples must be a whole number, not negative"
            )
        if latency_p95_ms is not None and (
            isinstance(latency_p95_ms, bool)
            or not isinstance(latency_p95_ms, (int, float))
            or latency_p95_ms <= 0
        ):
            raise VirtualOSError(
                "latency_p95_ms must be a positive measurement or null"
            )
        if accuracy is not None and (
            isinstance(accuracy, bool)
            or not isinstance(accuracy, (int, float))
            or not 0.0 <= accuracy <= 1.0
        ):
            raise VirtualOSError("accuracy must be from 0 to 1 or null")
        if type(examples) is not int or examples < 0:
            raise VirtualOSError("examples must be a whole number, not negative")
        if type(context_chars) is not int or not 0 <= context_chars <= 1_000_000:
            raise VirtualOSError("context_chars must be from 0 to 1000000")
        if not isinstance(note, str) or len(note) > 500:
            raise VirtualOSError("note must be at most 500 characters")
        return (
            None if latency_ms is None else float(latency_ms),
            latency_samples,
            None if latency_p95_ms is None else float(latency_p95_ms),
            None if accuracy is None else float(accuracy),
            examples,
            context_chars,
            note,
        )


def _stall_spread(card: ModelCard) -> float | None:
    """How far a card's measured p95 sits above its median, or None.

    One call is not a tail: a single sample makes the p95 the call itself, and
    a card that has not been measured through a window cannot be called calm
    or stalling on that basis.
    """

    if (
        card.latency_ms is None
        or card.latency_p95_ms is None
        or card.latency_samples < 2
        or card.latency_ms <= 0
    ):
        return None
    return card.latency_p95_ms / card.latency_ms


def _spread_factor(value: Any) -> float:
    """Validate how far a p95 may sit above its median.

    A factor below 1 cannot happen -- a p95 is never under its median -- and
    would warn about every card, so it is refused instead of obeyed.
    """

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 1.0
    ):
        raise VirtualOSError("tail_spread must be a finite number of at least 1")
    return float(value)


def _p95(samples: Sequence[float]) -> float | None:
    """The nearest-rank 95th percentile of a measured window.

    Nearest rank, not an interpolated quantile: interpolating a handful of
    calls would invent a slowdown nobody measured. On a short window this
    lands on the slowest call, which is the honest answer -- a tail seen once
    is still a tail, and a card that hides it is a card that lies.
    """

    if not samples:
        return None
    ordered = sorted(samples)
    rank = (95 * len(ordered) + 99) // 100  # ceil(0.95 * n)
    return ordered[rank - 1]


def _terms(text: str) -> set[str]:
    """The content words a recall score is computed over.

    Short words and the most common glue words are dropped because any answer
    contains them: counting them would hand a card accuracy it did not earn.
    """

    return {
        word
        for word in _SCORE_WORD.findall(text.lower())
        if word not in _SCORE_STOP
    }


def measure(profile: str | Path, samples: int = 5) -> dict[str, Any]:
    """Time both rules on one profile's real passages, on this machine.

    The number recorded on a card comes from here or from ``adapt``; nothing
    estimates it. A slow machine gets an honest number rather than a claim
    borrowed from a faster one.
    """

    _sample_count(samples)
    specialist = VirtualModelProvider(_NoopProvider(), profile)
    if not specialist.passages:
        raise VirtualOSError("this profile has no source passages to rank")
    queries = [example.task for example in specialist.examples][:8]
    if not queries:
        queries = [specialist.passages[0].text.splitlines()[0][:200]]
    found: dict[str, Any] = {
        "passages": len(specialist.passages),
        "queries": len(queries),
        "samples": samples,
        "lexical_ms": None,
        "ranker_ms": None,
    }
    rounds: list[float] = []
    for _ in range(samples):
        start = time.perf_counter()
        for query in queries:
            _lexical_rank(query, specialist.passages)
        rounds.append((time.perf_counter() - start) * 1000.0 / len(queries))
    found["lexical_ms"] = max(statistics.median(rounds), 0.001)
    if specialist.ranker is not None:
        found["ranker_ms"] = _measure(
            specialist.ranker, specialist.passages, queries, samples
        )
    return found


def _measure(
    ranker: TrainedRanker,
    passages: Sequence[Passage],
    queries: Sequence[str],
    samples: int,
) -> float:
    _sample_count(samples)
    if not passages or not queries:
        raise VirtualOSError("a measurement needs passages and one question")
    rounds: list[float] = []
    for _ in range(samples):
        start = time.perf_counter()
        for query in queries:
            for passage in passages:
                ranker.score(query, passage.text)
        rounds.append((time.perf_counter() - start) * 1000.0 / len(queries))
    return max(statistics.median(rounds), 0.001)


def _sample_count(samples: int) -> None:
    if type(samples) is not int or not 1 <= samples <= 25:
        raise VirtualOSError("samples must be a whole number from 1 to 25")


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = tempfile.NamedTemporaryFile(
        dir=target.parent, prefix=f".{target.name}.", suffix=".tmp", delete=False
    )
    try:
        with temporary:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary.name, target)
    except BaseException:
        Path(temporary.name).unlink(missing_ok=True)
        raise


def _write_json(target: Path, payload: dict[str, Any]) -> None:
    _write_bytes(
        target,
        (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )


__all__ = [
    "CARD_SCHEMA",
    "DEFAULT_ROOT",
    "REGISTRY_SCHEMA",
    "KINDS",
    "LATENCY_WINDOW",
    "PREFERENCES",
    "TAIL_SPREAD",
    "Adaptation",
    "Answer",
    "Decision",
    "ModelCard",
    "Score",
    "VirtualOS",
    "VirtualOSError",
    "measure",
]
