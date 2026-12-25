"""Kosi hands a job to the helper agent made for it, and brings back what the
helper said.

Which helper, and what it is told, is decided in Kosika
(app_assets/kosi_helpers.kos), with no model. Here is only the plumbing:

* a helper runs exactly as if you had opened it in Studio: its own tools, the
  folders and sites you granted, its own model calls. Being handed a job
  grants it nothing;
* when a helper reaches something that needs your yes (writing a file,
  starting a program), it stops. Kosi shows its question as a card from the
  approval gate (kosi_gate.py, action `helper.step`), bound to that one step
  of that one run, and used once. Without a window that can show cards, the
  answer is no;
* up to three jobs run one after another. When one is refused or fails, the
  ones after it are not started, and the answer says so.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import agent_room

HELPERS_KOS = Path(__file__).parent / "app_assets" / "kosi_helpers.kos"
#: Comparing an ask with every lesson takes more calls than a small program.
CALLS = 1_000_000
POLL_SECONDS = 0.1
#: A helper on a small local model can take minutes; its own budget is the
#: real limit. This only stops Kosi from waiting for ever.
WAIT_SECONDS = 1800


def found(agents: Path) -> list[str]:
    """The helper folders that are really on this computer."""

    try:
        return sorted(p.name for p in agents.iterdir() if (p / "main.kos").is_file())
    except OSError:
        return []


def taught_lessons(lessons: list[dict[str, str]]) -> list[dict[str, str]]:
    return [{"helper": n["tool"], "ask": n["topic"]} for n in lessons]


_known: dict[str, dict[str, Any]] = {}
_known_lock = threading.Lock()


def known(here: Any, taught: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """The words of every lesson, read once for these helpers and these
    taught lessons, not again on every ask. They are kept on this computer
    too: a busy laptop took minutes to read them again after a restart."""

    from .kosi_door import kosi_home, run_kos

    about = {"text": "", "here": sorted(here), "taught": taught or []}
    key = hashlib.sha256(HELPERS_KOS.read_bytes() + json.dumps(about, sort_keys=True).encode("utf-8")).hexdigest()
    with _known_lock:
        if key not in _known:
            file = kosi_home() / "helper-lessons.json"
            try:
                kept = json.loads(file.read_text(encoding="utf-8"))
                if kept["key"] == key and isinstance(kept["known"]["known"], list):
                    _known.clear()
                    _known[key] = kept["known"]
                    return _known[key]
            except (OSError, ValueError, KeyError, TypeError):
                pass  # none kept, or for other lessons: read them now
            made = run_kos(HELPERS_KOS, "kosi_helpers_known", {"a": about}, calls=CALLS)
            if "error" in made:
                return made
            _known.clear()  # only the newest set is needed
            _known[key] = made
            try:
                file.parent.mkdir(parents=True, exist_ok=True)
                fresh = file.with_suffix(".new")
                fresh.write_text(json.dumps({"key": key, "known": made}), encoding="utf-8")
                fresh.replace(file)
            except OSError:
                pass  # only slower next time
        return _known[key]


def choose(text: str, here: Any, taught: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """{"jobs": [...], "unsure": bool, "why": text}, or {"error": ...}."""

    from .kosi_door import run_kos

    lessons = known(here, taught)
    if "error" in lessons:
        return lessons
    return run_kos(HELPERS_KOS, "kosi_helpers_pick", {"k": lessons, "a": {
        "text": text, "here": sorted(here), "taught": taught or []}}, calls=CALLS)


def jobs(text: str, here: Any, taught: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    return list(choose(text, here, taught).get("jobs") or [])


def sort_unsure(text: str, here: Any, taught: list[dict[str, str]], think: Any) -> dict[str, Any]:
    """An ask the lessons were unsure of, put to a model. Its choice counts
    only when it names a helper that is here, or Kosi (kosi_helpers.kos)."""

    from .kosi_door import run_kos

    return run_kos(HELPERS_KOS, "kosi_helpers_ask", {"a": {
        "text": text, "here": sorted(here), "taught": taught}}, calls=CALLS, models={"helper_picker": think})


# ----------------------------------------------------- a helper's question

#: How much of a long value (a file's new contents, say) a card shows.
SHOWN = 600


def _clip(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    left = len(text) - SHOWN
    return text if left <= 0 else f"{text[:SHOWN]}… ({left} more characters not shown)"


def _does(tool: str, kind: str, operation: str, arguments: dict[str, Any]) -> str:
    """One action with every argument it will be given, so nothing it would
    do is left out of the card."""

    source = {"system:files": "files", "system:shell": "programs", "system:services": "services"}.get(kind, kind)
    head = tool.replace("_", " ") + (f" ({source}: {operation})" if source or operation else "")
    return head + "".join(f"\n{name}: {_clip(value)}" for name, value in arguments.items())


def question_of(request: dict[str, Any]) -> str:
    """What a waiting run wants to do, in words, from its own request."""

    if request.get("tool") == "plan":
        listed = [f"{i}. " + _does(str(a["tool"]), str(a.get("kind", "")), str(a.get("operation", "")), a.get("arguments") or {})
                  for i, a in enumerate(request.get("plan") or [], 1)]
        warned = ["Careful: " + str(w) for w in request.get("warnings") or []]
        return "\n".join([f"do these {len(listed)} thing(s):", *listed, *warned])
    return _does(str(request.get("tool", "")), str(request.get("kind", "")), str(request.get("operation", "")), request.get("arguments") or {})


def step_of(job: Any) -> str:
    """The fingerprint of the one question a run is waiting on now: which
    question it is, and exactly what it asks to do. "" when it waits on none."""

    with job.lock:
        request, asked = job.request, job.asked
        if job.state != "waiting" or request is None or job.decision.is_set():
            return ""
    return hashlib.sha256(json.dumps([job.id, asked, request], sort_keys=True, default=str).encode("utf-8")).hexdigest()


def step_action(app: Any) -> Any:
    """The gate's action for a helper's question. Its parameters are the run
    and the fingerprint of the one step it waits on; they are checked when
    the card is made and again when you answer, so a yes never reaches
    another step."""

    from .kosi_gate import Action, GateError

    def waiting(run: Any, step: Any) -> Any:
        try:
            job = app.job(run)
        except Exception as exc:
            raise GateError("That helper is not running any more.") from exc
        if not step or step_of(job) != step:
            raise GateError("That helper is not waiting on this step any more.")
        return job

    def text(value: Any) -> str:
        if not isinstance(value, str) or not value or len(value) > 100:
            raise GateError("A helper's step is named by its run and its fingerprint.")
        return value

    def settle(params: dict[str, Any], allow: bool) -> dict[str, Any]:
        job = app.job(params["run"])
        asked = job.asked
        waiting(params["run"], params["step"])
        app.decide(job.id, allow, question=asked)
        return {"told": "The helper may do this one step." if allow else "The helper was told no."}

    def describe(params: dict[str, Any]) -> str:
        job = waiting(params["run"], params["step"])
        who = str((job.request or {}).get("handed") or job.agent_id.split("/")[0])
        return f"{who.capitalize()} wants to {question_of(job.request or {})}"

    return Action("helper.step", "Let the helper do this", {"run": text, "step": text},
                  run=lambda p: settle(p, True), deny=lambda p: settle(p, False), describe=describe)


# --------------------------------------------------------- running helpers

#: How often the window hears that a quiet helper is still at work.
BEAT_SECONDS = 15


def _told_in_room(done: dict[str, Any]) -> None:
    """The helper's own line in the agents' room, once it is done."""

    who, state, text = str(done["title"]), done["state"], " ".join(str(done.get("text") or "").split())
    if state != "done":
        agent_room.say(who, f"I did not finish. {text}"[:800], to="Kosi", kind="stuck")
        return
    proof = f"run {done['run']} in Studio's Runs" if done.get("run") else ""
    short = text if len(text) <= 300 else text[:299].rstrip() + "…"
    if not short or not agent_room.say(who, short, to="Kosi", kind="did", proof=proof)["ok"]:  # data, code or nothing: not for reading here
        agent_room.say(who, "I finished. The whole answer is in Kosi's window.", to="Kosi", kind="did", proof=proof)


class Helpers:
    """The helper agents one ask may be handed to, through a running Studio.

    emit hears {"card": ...} when a helper needs your yes, {"card_over": id}
    when that question is settled, and {"beat": true} while it works. cards
    says whether whoever listens can show a card; when not, every question
    is answered no.
    """

    def __init__(self, app: Any, emit: Callable[[dict[str, Any]], None] | None = None, cards: bool = False) -> None:
        self.app, self.emit, self.cards = app, emit or (lambda _event: None), cards and emit is not None
        self.unsure = False  # whether the last ask fitted no helper clearly

    def here(self) -> dict[str, str]:
        """Each helper folder Studio has, and its agent id."""

        return {agent.path.parent.name: agent_id for agent_id, agent in self.app.agents().items()
                if agent.path.name == "main.kos"}

    def names(self) -> list[str]:
        """What the helpers Kosi can hand a job to are called, one time each."""

        # read from the lessons' own lines: reading their words can take a
        # laptop minutes, and the window waits for this to draw Kosi
        titled = dict(re.findall(r'^\s*\{helper: "(\w+)", title: "([^"]+)", does:', HELPERS_KOS.read_text(encoding="utf-8"), re.M))
        return sorted(titled[folder] for folder in self.here() if folder in titled and folder != "kosi")

    def ask_back(self, text: str, guessing: bool = True) -> str:
        """Kosi's question when it is unsure which helper you meant, "" when
        none comes near. guessing: no word pointed to one of Kosi's own tools;
        when one did, you are only asked about something of yours."""

        from . import kosi_memory
        from .kosi_door import run_kos

        here, taught = self.here(), taught_lessons(kosi_memory.lessons())
        lessons = known(here, taught)
        if not here or "error" in lessons:
            return ""
        got = run_kos(HELPERS_KOS, "kosi_helpers_ask_back", {"k": lessons, "a": {
            "text": text, "here": sorted(here), "taught": taught}}, calls=CALLS)
        return str(got.get("text", "")) if guessing or got.get("yours") else ""

    def meant(self, text: str) -> tuple[str, str]:
        """What your answer to that question names: ("coder", "Coder"),
        ("kosi", "Kosi"), or ("", "") when it is something else."""

        from .kosi_door import run_kos

        got = run_kos(HELPERS_KOS, "kosi_helpers_meant", {"a": {"text": text, "here": sorted(self.here()), "taught": []}}, calls=CALLS)
        return str(got.get("helper", "")), str(got.get("title", ""))

    def answer(self, text: str, steps: list[dict[str, Any]], think: Any = None) -> dict[str, Any] | None:
        """Kosi's answer when the ask is a helper's work; None when it is
        Kosi's own."""

        from . import kosi_memory
        from .kosi_door import _say_plan, _step

        from .kosi_voice import CLOUD_SPOKE

        began = time.time()
        self.unsure = False
        here = self.here()
        if not here:
            return None
        taught = taught_lessons(kosi_memory.lessons())
        chosen, by = choose(text, here, taught), "what Kosi was taught"
        # Only a larger model may choose: this laptop's small one sent every
        # unsure ask the wrong way (17 of 17, 2026-12-23), so you are asked.
        if chosen.get("unsure") and getattr(think, "cloud", False):
            asked = sort_unsure(text, here, taught, think)
            if "error" not in asked and not asked.get("unsure") and getattr(think, "spoke", "") == CLOUD_SPOKE:
                chosen, by = asked, CLOUD_SPOKE + ", checked"
        if "error" in chosen:
            steps.append(_step("kosi_helpers.kos could not choose a helper (" + str(chosen["error"])[:160] + ")", began, short="Look for a helper"))
            return None
        jobs = list(chosen.get("jobs") or [])
        why = str(chosen.get("why") or "")
        if not jobs:
            if chosen.get("unsure"):
                self.unsure = True
                steps.append(_step("kosi_helpers.kos: not sure enough to hand this over (" + why + "). Name the helper to send it there", began, short="No clear helper"))
            return None
        names = [str(j["title"]) for j in jobs]
        steps.append(_step("kosi_helpers.kos: this is work for " + ", then ".join(names) + " (" + why + ")", began, short="Pick " + " + ".join(names), graph=names[0]))
        plan = {"tools": names, "steps": [f"{i}. {j['title']}: {str(j['say'])[:120]}" for i, j in enumerate(jobs, 1)],
                "on": [True] * len(jobs), "by": by, "why": why}
        _say_plan(self.emit, plan)
        told: list[dict[str, Any]] = []
        for job in jobs:
            if told and told[-1]["state"] != "done":
                told.append({**job, "state": "not started", "text": f"Not started, because {told[-1]['title']} did not finish."})
                continue
            began = time.time()
            agent_room.say("Kosi", str(job["say"])[:800], to=str(job["title"]))
            told.append({**job, **self.run(here[job["helper"]], str(job["say"]))})
            _told_in_room(told[-1])
            steps.append(_step(f"{job['title']} was asked “{str(job['say'])[:80]}” ({told[-1]['state']})", began, short="Ask " + str(job["title"]), graph=str(job["title"])))
        return {"plan": plan, "tool": names[0], "helpers": told, "steps": steps}

    def run(self, agent_id: str, say: str) -> dict[str, Any]:
        """One helper asked one thing: {"state", "text", "run"}. state is
        done, failed or refused."""

        try:
            job = self.app.start(agent_id, {"text": say})
        except Exception as exc:
            return {"state": "failed", "text": f"It could not start: {exc}", "run": ""}
        try:
            return {**self._follow(job), "run": job.id}
        except BaseException:
            # Whoever asked went away: nobody is left to say yes.
            threading.Thread(target=self._no_to_all, args=(job,), daemon=True).start()
            raise

    def _follow(self, job: Any) -> dict[str, str]:
        ends = time.monotonic() + WAIT_SECONDS
        beat = time.monotonic() + BEAT_SECONDS
        shown = card = ""
        unasked = barred = False
        while job.state in ("running", "waiting"):
            step = step_of(job)
            if card and step != shown:
                self.emit({"card_over": card})
                card = ""
            if step and step != shown:
                shown = step
                barred = self._cannot(job.request)
                card = self._ask(job, step)
                if not card:
                    unasked = True
            if job.state == "waiting":
                ends = max(ends, time.monotonic() + BEAT_SECONDS)  # your time is not the helper's
            if time.monotonic() > ends:
                threading.Thread(target=self._no_to_all, args=(job,), daemon=True).start()
                return {"state": "failed", "text": f"It was still working after {WAIT_SECONDS // 60} minutes, so Kosi stopped waiting. "
                        "Anything it asks for from now on is refused."}
            if time.monotonic() > beat:
                self.emit({"beat": True})
                beat = time.monotonic() + BEAT_SECONDS
            time.sleep(POLL_SECONDS)
        if card:
            self.emit({"card_over": card})
        if job.state == "done":
            return {"state": "done", "text": job.text}
        if job.state == "refused" and barred:
            return {"state": "refused", "text": "It needs to start a program, and that is not allowed yet. Open Studio's Permissions page, "
                    "turn on Let agents start programs, press Apply, and ask again. It will still ask you each time."}
        if job.state == "refused":
            return {"state": "refused", "text": "It needed your yes, and this window cannot show the question, so the answer was no."
                    if unasked else "It stopped there, because that step did not get your yes."}
        return {"state": "failed", "text": job.error}

    def _ask(self, job: Any, step: str) -> str:
        """Show the card for a waiting step and give its id; "" after a no
        because it cannot be shown."""

        from .kosi_gate import GateError

        asked = job.asked
        if self._cannot(job.request):
            pass  # a yes could not make it work, so it is not asked for
        elif self.cards:
            try:
                card = self.app.kosi_gate().propose("helper.step", {"run": job.id, "step": step})
            except GateError:
                pass  # no card, no yes
            else:
                self.emit({"card": card})
                return str(card["id"])
        self._no(job, asked)
        return ""

    def _cannot(self, request: dict[str, Any] | None) -> bool:
        """Whether the step starts a program while Studio may not."""

        steps = [request or {}, *((request or {}).get("plan") or [])]
        return not self.app.allow_shell and any(s.get("kind") == "system:shell" for s in steps)

    def _no(self, job: Any, asked: int | None = None) -> None:
        try:
            self.app.decide(job.id, False, question=asked)
        except Exception:
            pass  # it is not waiting any more

    def _no_to_all(self, job: Any) -> None:
        while job.state in ("running", "waiting"):
            if job.state == "waiting":
                self._no(job)
            time.sleep(POLL_SECONDS)
