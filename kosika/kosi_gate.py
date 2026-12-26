"""Kosi's approval gate: nothing Kosi proposes runs without your yes, and the
yes is checked here, in Studio's server, not in the window.

1. Only actions on the allowlist (ACTIONS below) can be proposed. Each names
   the exact parameters it takes; anything else is refused before a card is
   shown.
2. A proposal is frozen when it is made: its parameters are copied, written
   as canonical JSON and fingerprinted (SHA-256 of action + parameters). The
   card's question comes from here, not from the window.
3. The answer must bring back the card's id AND the exact action and
   parameters the card showed. Any difference voids the card; nothing runs.
4. A yes runs the frozen action once. The card is marked used, under a lock,
   before the action starts, so a replayed or doubled yes finds it used.
5. A no, no answer, or an answer after ten minutes runs nothing.

Cards live in memory: restarting Studio forgets every waiting yes, which
fails safe. Routes: POST /api/kosi/propose and POST /api/kosi/answer.
"""

from __future__ import annotations

import copy
import hashlib
import hmac
import json
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

TTL_SECONDS = 600  # how long a card waits for an answer


class GateError(ValueError):
    """An action or answer was refused. The message is safe to show."""


@dataclass(frozen=True)
class Action:
    """One allowlisted action: its name, its label, a checker per parameter
    (returns the clean value or raises GateError), what it does in words,
    and the function that really does it."""

    name: str
    label: str
    params: dict[str, Callable[[Any], Any]]
    run: Callable[[dict[str, Any]], dict[str, Any]]
    describe: Callable[[dict[str, Any]], str]
    touches: tuple[str, ...] = ()  # what it reaches outside this computer
    deny: Callable[[dict[str, Any]], Any] | None = None  # told of a no, when something is waiting for it


@dataclass
class Card:
    id: str
    action: str
    params: dict[str, Any]
    digest: str
    ask: str
    expires: float
    state: str = "waiting"  # waiting | denied | void | expired | running | done | failed
    result: dict[str, Any] = field(default_factory=dict)


def canonical(action: Any, params: Any) -> str:
    return json.dumps({"action": action, "params": params}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Gate:
    def __init__(self, actions: list[Action], *, ttl: float = TTL_SECONDS,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.actions = {a.name: a for a in actions}
        self.ttl = ttl
        self.clock = clock
        self.lock = threading.Lock()
        self.cards: dict[str, Card] = {}
        self.log: list[tuple[str, str, str]] = []  # (card id, action, what happened)

    def propose(self, name: Any, params: Any) -> dict[str, Any]:
        """Freeze an allowlisted action with its parameters and return the
        card to answer. Nothing runs here."""
        action = self.actions.get(name) if isinstance(name, str) else None
        if action is None:
            raise GateError(f"Kosi cannot do {str(name)[:60]!r}: it is not on the list of actions Kosi may ask for.")
        if not isinstance(params, dict):
            raise GateError("The parameters must be a set of named values.")
        extra, missing = set(params) - set(action.params), set(action.params) - set(params)
        if extra:
            raise GateError(f"{action.label} does not take: {', '.join(sorted(map(str, extra)))}.")
        if missing:
            raise GateError(f"{action.label} needs: {', '.join(sorted(missing))}.")
        clean = copy.deepcopy({k: check(params[k]) for k, check in action.params.items()})
        card = Card(id=secrets.token_urlsafe(18), action=name, params=clean,
                    digest=fingerprint(canonical(name, clean)), ask=action.describe(clean),
                    expires=self.clock() + self.ttl)
        with self.lock:
            self._sweep()
            self.cards[card.id] = card
        return self.shown(card)

    def shown(self, card: Card) -> dict[str, Any]:
        action = self.actions[card.action]
        return {"id": card.id, "action": card.action, "label": action.label, "params": copy.deepcopy(card.params),
                "ask": card.ask, "touches": list(action.touches), "digest": card.digest,
                "expires_in": max(0, round(card.expires - self.clock())), "state": card.state}

    def answer(self, cid: Any, yes: Any, action: Any, params: Any) -> dict[str, Any]:
        """Your answer to one card. `action` and `params` are what the card
        showed; they must match the frozen card exactly. Returns
        {"ran", "state", "result"}; raises GateError when refused."""
        if not isinstance(cid, str) or not isinstance(yes, bool):
            raise GateError("An answer needs the card's id and a plain yes or no.")
        with self.lock:
            card = self.cards.get(cid)
            if card is None:
                self.log.append((cid[:40], "", "refused: no such card"))
                raise GateError("There is no card waiting with that id. Ask Kosi again.")
            if card.state != "waiting":
                self.log.append((card.id, card.action, f"refused: already {card.state}"))
                raise GateError(f"That card was already answered ({card.state}). A yes is used once.")
            if self.clock() > card.expires:
                card.state = "expired"
                self.log.append((card.id, card.action, "refused: expired"))
                raise GateError("That card waited too long and expired. Ask Kosi again.")
            try:
                seen = canonical(action, params) if isinstance(action, str) and isinstance(params, dict) else ""
            except (TypeError, ValueError):
                seen = ""
            if not hmac.compare_digest(fingerprint(seen), card.digest):
                card.state = "void"
                self.log.append((card.id, card.action, "refused: action or parameters changed"))
                raise GateError("The action or its parameters changed after the card was shown, so nothing ran. Ask Kosi again.")
            if not yes:
                card.state = "denied"
                self.log.append((card.id, card.action, "denied"))
            else:
                card.state = "running"  # used before it runs
                self.log.append((card.id, card.action, "approved"))
            run, frozen = self.actions[card.action].run, copy.deepcopy(card.params)
        if not yes:
            deny = self.actions[card.action].deny
            if deny is not None:
                try:
                    deny(frozen)
                except Exception:  # it stopped waiting by itself: still a no
                    pass
            return {"ran": False, "state": "denied", "result": {}}
        try:
            result = run(frozen)
        except Exception as exc:  # the action failed; the yes is still spent
            with self.lock:
                card.state, card.result = "failed", {"error": str(exc)[-400:]}
                self.log.append((card.id, card.action, "failed"))
            return {"ran": True, "state": "failed", "result": card.result}
        with self.lock:
            card.state, card.result = "done", result if isinstance(result, dict) else {"told": str(result)}
            self.log.append((card.id, card.action, "done"))
        return {"ran": True, "state": "done", "result": card.result}

    def waiting(self) -> list[dict[str, Any]]:
        with self.lock:
            self._sweep()
            return [self.shown(c) for c in self.cards.values() if c.state == "waiting"]

    def _sweep(self) -> None:
        now = self.clock()
        for cid in list(self.cards):
            card = self.cards[cid]
            if card.state == "waiting" and now > card.expires:
                card.state = "expired"
            if card.state != "waiting" and now > card.expires + self.ttl:
                del self.cards[cid]


# -- Studio's actions -------------------------------------------------------

KEEP_ASK = "Keep pushes this change to its own branch and opens a pull request into studio for your review. Nothing is merged."
KEEP_ALL_ASK = "Keep all puts these changes on one branch and opens one pull request into studio for your review. Nothing is merged."
START_ASK = "Start sends coders to work on the open requests in the to-do list, using your models. They change nothing in Kosika until you Keep."
SWEEP_ASK = ("It runs in the background for about 5 minutes and changes nothing; the Proposals "
             "part then ranks what fails or is untested.")
NETWORK_ASK = ("It runs tools/own-network.py: ipconfig, arp, a ping of your own subnet and the Wi-Fi "
               "list, read only. Never other networks, never passwords. Windows only.")


def _waiting_runs() -> set[str]:
    from . import coders

    try:
        return {run["run"] for run in coders.waiting()}
    except Exception:  # no work folder yet: nothing waits
        return set()


def _one_waiting_run(waiting: Callable[[], set[str]]) -> Callable[[Any], str]:
    def check(value: Any) -> str:
        if not isinstance(value, str) or value not in waiting():
            raise GateError("That run is not waiting for Keep.")
        return value
    return check


def _waiting_list(waiting: Callable[[], set[str]]) -> Callable[[Any], list[str]]:
    def check(value: Any) -> list[str]:
        if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
            raise GateError("Name the runs to keep as a list.")
        if len(set(value)) != len(value) or not set(value) <= waiting():
            raise GateError("Some of those runs are not waiting for Keep.")
        return sorted(value)
    return check


def _size(value: Any) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 4:
        raise GateError("Start takes 1 to 4 coders.")
    return value


def _local_models() -> set[str]:
    from .kosi_scores import _models

    return set(_models(None))


def _one_local_model(models: Callable[[], set[str]]) -> Callable[[Any], str]:
    def check(value: Any) -> str:
        if not isinstance(value, str) or value not in models():
            raise GateError("That model is not installed in Ollama on this computer.")
        return value
    return check


def _flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise GateError("quick is true or false.")
    return value


SCORES_ASK = ("A scorecard runs Kosika's own benchmarks on this model: about 10 minutes quick, an hour or more in full, "
              "with the laptop busy. It uses Ollama on this computer only and changes no code.")


def _cloud(value: Any) -> str:
    """Only turning the cloud on needs a card; the laptop never does."""

    from .kosi_voice import CLOUD_KEY, can_cloud

    if value != "cloud":
        raise GateError("This card only turns the cloud on.")
    if not can_cloud():
        raise GateError(f"The free cloud model needs {CLOUD_KEY}, and it is not set for Studio on this computer.")
    return "cloud"


def studio_actions(app: Any, waiting: Callable[[], set[str]] = _waiting_runs,
                   models: Callable[[], set[str]] = _local_models,
                   score: Callable[[str, bool], dict[str, Any]] | None = None) -> list[Action]:
    """What Kosi may ask to do in Studio today. Each runs the same App method
    the old pages call, with the frozen parameters only. Keep all names the
    exact runs on the card, so a change that passes after the card was shown
    is not kept with them."""
    from . import kosi_voice
    from .kosi_helpers import step_action
    from .kosi_jobs import gate_actions as job_actions
    from . import app_build
    from .study_site import build_action

    return [
        Action("coders.keep", "Keep", {"run": _one_waiting_run(waiting)},
               run=lambda p: app.keep_coder_run({"run": p["run"]}),
               describe=lambda p: f"Keep run {p['run']}? " + KEEP_ASK, touches=("github.com",)),
        Action("coders.keep_all", "Keep all", {"runs": _waiting_list(waiting)},
               run=lambda p: app.keep_all_coder_runs({"runs": list(p["runs"])}),
               describe=lambda p: f"Keep these {len(p['runs'])} runs: {', '.join(p['runs'])}? " + KEEP_ALL_ASK,
               touches=("github.com",)),
        Action("coders.start", "Start coders", {"size": _size},
               run=lambda p: app.start_coders({"size": p["size"]}),
               describe=lambda p: f"Start {p['size']} coders? " + START_ASK,
               touches=("your models (local Ollama, or free cloud models you set up)",)),
        Action("scores.run", "Run a scorecard", {"model": _one_local_model(models), "quick": _flag},
               run=lambda p: (score or _start_scores)(p["model"], p["quick"]),
               describe=lambda p: f"Run a {'quick ' if p['quick'] else 'full '}scorecard on {p['model']}? " + SCORES_ASK,
               touches=("Ollama on this computer",)),
        step_action(app),
        build_action(),
        app_build.build_action(),
        *job_actions(),
        Action("chat.place", "Use the cloud", {"place": _cloud},
               run=lambda p: kosi_voice.put(p["place"]),
               describe=lambda p: "Let Kosi's and Nexus's chat use Groq's free cloud model from now on? It answers faster. What you type to them, "
                                  "and the last few lines of the talk, go to Groq over the internet. You can turn it off at any time.",
               touches=("api.groq.com",)),
        Action("tests.sweep", "Run every agent's tests", {},
               run=lambda p: app.start_test_sweep(),
               describe=lambda p: "Run every agent's tests in kosika-agents, one program at a time? " + SWEEP_ASK),
        Action("network.read", "Read my network now", {},
               run=lambda p: _read_network(),
               describe=lambda p: "Read your own network now? " + NETWORK_ASK,
               touches=("your own network (this computer's subnet only)",)),
    ]


def _read_network() -> dict[str, Any]:
    from .netmap_page import read_now

    got = read_now()
    return got if got.get("ok") else {**got, "error": got.get("said") or "The network could not be read."}


def _start_scores(model: str, quick: bool) -> dict[str, Any]:
    from .kosi_scores import start

    return start(model, quick)
