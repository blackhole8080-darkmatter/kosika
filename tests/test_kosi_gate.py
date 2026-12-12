"""Kosi's approval gate (kosika/kosi_gate.py), on its own and through
Studio's real server: one yes runs the exact action once; a no, no answer,
changed parameters and a replayed yes run nothing."""

from __future__ import annotations

import http.client
import json
import threading
import time
from pathlib import Path

import pytest

from kosika import kosi_gate
from kosika.app import App, make_server
from kosika.kosi_gate import Action, Gate, GateError


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def echo_gate(delay: float = 0.0, **kw):
    calls: list[dict] = []

    def run(params):
        calls.append(params)
        time.sleep(delay)  # a slow action leaves room for a second yes
        return {"told": "ran " + params["text"]}

    def text(v):
        if not isinstance(v, str):
            raise GateError("text")
        return v

    return Gate([Action("t.echo", "Echo", {"text": text}, run=run, describe=lambda p: "Echo " + p["text"])], **kw), calls


# -- the one positive test -------------------------------------------------

def test_the_exact_approved_action_runs_exactly_once():
    gate, calls = echo_gate()
    card = gate.propose("t.echo", {"text": "hello"})
    assert calls == [] and card["ask"] == "Echo hello"  # proposing runs nothing
    done = gate.answer(card["id"], True, card["action"], card["params"])
    assert (done["ran"], done["state"], done["result"]) == (True, "done", {"told": "ran hello"})
    assert calls == [{"text": "hello"}]


def test_many_yes_at_once_still_run_it_once():
    gate, calls = echo_gate(delay=0.2)
    card = gate.propose("t.echo", {"text": "race"})
    start, wins = threading.Barrier(20), []

    def go():
        start.wait()
        try:
            wins.append(gate.answer(card["id"], True, "t.echo", {"text": "race"}))
        except GateError:
            pass

    threads = [threading.Thread(target=go) for _ in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(calls) == 1 and len(wins) == 1


# -- the four negatives ----------------------------------------------------

def test_a_denied_action_never_runs():
    gate, calls = echo_gate()
    card = gate.propose("t.echo", {"text": "no"})
    assert gate.answer(card["id"], False, card["action"], card["params"])["ran"] is False
    with pytest.raises(GateError):  # a yes after the no
        gate.answer(card["id"], True, card["action"], card["params"])
    assert calls == []


def test_an_action_with_no_answer_never_runs():
    clock = Clock()
    gate, calls = echo_gate(ttl=60, clock=clock)
    card = gate.propose("t.echo", {"text": "waiting"})
    assert [c["id"] for c in gate.waiting()] == [card["id"]]
    clock.now += 61
    assert gate.waiting() == []
    with pytest.raises(GateError):
        gate.answer(card["id"], True, card["action"], card["params"])
    assert calls == []


def test_parameters_changed_after_the_yes_never_run():
    gate, calls = echo_gate()
    card = gate.propose("t.echo", {"text": "safe"})
    with pytest.raises(GateError):
        gate.answer(card["id"], True, card["action"], {"text": "something else"})
    with pytest.raises(GateError):  # the card is void now, even with the old parameters
        gate.answer(card["id"], True, card["action"], card["params"])
    with pytest.raises(GateError):
        gate.answer(gate.propose("t.echo", {"text": "x"})["id"], True, "t.other", {"text": "x"})
    assert calls == []


def test_a_replayed_yes_never_runs_twice():
    gate, calls = echo_gate()
    card = gate.propose("t.echo", {"text": "once"})
    gate.answer(card["id"], True, card["action"], card["params"])
    with pytest.raises(GateError):
        gate.answer(card["id"], True, card["action"], card["params"])
    assert len(calls) == 1


# -- more edges ------------------------------------------------------------

def test_frozen_parameters_do_not_follow_later_edits():
    gate, calls = echo_gate()
    mine = {"text": "first"}
    card = gate.propose("t.echo", mine)
    mine["text"], card["params"]["text"] = "second", "third"
    gate.answer(card["id"], True, "t.echo", {"text": "first"})
    assert calls == [{"text": "first"}]


def test_off_list_actions_and_loose_answers_are_refused():
    gate, calls = echo_gate()
    for name, params in (("shell.run", {"cmd": "x"}), ("t.echo", {"text": "x", "cmd": "y"}), ("t.echo", {}), (None, {})):
        with pytest.raises(GateError):
            gate.propose(name, params)
    card = gate.propose("t.echo", {"text": "x"})
    for cid, yes in (("made-up", True), (card["id"], "yes"), (card["id"], 1), (None, True)):
        with pytest.raises(GateError):
            gate.answer(cid, yes, "t.echo", {"text": "x"})
    assert calls == []


def test_a_failed_action_spends_its_yes():
    def boom(params):
        raise RuntimeError("no network")

    gate = Gate([Action("t.fail", "Fail", {}, run=boom, describe=lambda p: "")])
    card = gate.propose("t.fail", {})
    assert gate.answer(card["id"], True, "t.fail", {})["state"] == "failed"
    with pytest.raises(GateError):
        gate.answer(card["id"], True, "t.fail", {})


class FakeApp:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def keep_coder_run(self, body):
        self.calls.append(("keep", body))
        return {"run": body["run"], "url": "https://github.com/x/pull/1"}

    def keep_all_coder_runs(self, body):
        self.calls.append(("keep_all", body))
        return {"kept": body["runs"]}

    def start_coders(self, body):
        self.calls.append(("start", body))
        return {"started": body["size"]}


def test_studio_actions_check_their_parameters():
    app = FakeApp()
    gate = Gate(kosi_gate.studio_actions(app, waiting=lambda: {"r1", "r2", "r3"}))
    for name, params in (("coders.keep", {"run": "r9"}), ("coders.keep_all", {"runs": ["r1", "r9"]}),
                         ("coders.keep_all", {"runs": []}), ("coders.start", {"size": 9}),
                         ("coders.start", {"size": True})):
        with pytest.raises(GateError):
            gate.propose(name, params)
    card = gate.propose("coders.keep_all", {"runs": ["r2", "r1"]})
    assert card["params"] == {"runs": ["r1", "r2"]} and "r1, r2" in card["ask"] and card["touches"] == ["github.com"]
    gate.answer(card["id"], True, card["action"], card["params"])
    assert app.calls == [("keep_all", {"runs": ["r1", "r2"]})]  # exactly the runs on the card, not r3


# -- through Studio's real server -----------------------------------------

@pytest.fixture()
def studio(tmp_path: Path):
    app = App(tmp_path)
    fake = FakeApp()
    app._kosi_gate = Gate(kosi_gate.studio_actions(fake, waiting=lambda: {"r1"}))
    server = make_server(app)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield app, fake, server.server_address[1]
    server.shutdown()
    server.server_close()


def post(port: int, path: str, body: dict, token: str, **headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Content-Type": "application/json", "X-Kosika-Token": token, **headers}
    c.request("POST", path, json.dumps(body), h)
    r = c.getresponse()
    return r.status, json.loads(r.read() or b"{}")


def test_studio_runs_a_yes_once_and_refuses_the_rest(studio):
    app, fake, port = studio
    status, card = post(port, "/api/kosi/propose", {"action": "coders.keep", "params": {"run": "r1"}}, app.token)
    assert status == 200 and fake.calls == []
    answer = {"id": card["id"], "yes": True, "action": card["action"], "params": card["params"]}
    status, done = post(port, "/api/kosi/answer", answer, app.token)
    assert (status, done["ran"], done["result"]["url"]) == (200, True, "https://github.com/x/pull/1")
    assert post(port, "/api/kosi/answer", answer, app.token)[0] == 409  # replay
    status, card = post(port, "/api/kosi/propose", {"action": "coders.keep", "params": {"run": "r1"}}, app.token)
    changed = {"id": card["id"], "yes": True, "action": "coders.keep", "params": {"run": "r2"}}
    assert post(port, "/api/kosi/answer", changed, app.token)[0] == 409
    assert post(port, "/api/kosi/propose", {"action": "services.stop", "params": {}}, app.token)[0] == 422
    assert post(port, "/api/kosi/answer", answer, "wrong-token")[0] == 403
    assert fake.calls == [("keep", {"run": "r1"})]


# -- every path that starts coders or keeps a change waits for a yes --------
#
# The real Studio, with Kosika's coders module replaced by fakes that only
# write down what was asked of them: no coder starts and no pull request
# opens, whatever the test does.

class FakeCoders:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def start(self, size, work=None):
        self.calls.append(("start", size))
        return {"started": size}

    def keep(self, name):
        self.calls.append(("keep", name))
        return {"run": name, "url": "https://example.invalid/pull/1"}

    def keep_all(self, names=None):
        self.calls.append(("keep_all", names))
        return {"kept": names}

    def waiting(self):
        return [{"run": "r1"}, {"run": "r2"}]

    def status(self):
        return {}


@pytest.fixture()
def real_studio(tmp_path: Path, monkeypatch):
    from kosika import coders, morning

    monkeypatch.setenv("KOSIKA_BRAIN_MEMORY", str(tmp_path / "brain"))  # asks are kept: keep them here
    monkeypatch.setenv("KOSIKA_KOSI_HOME", str(tmp_path / "kosi"))
    fake = FakeCoders()
    for name in ("start", "keep", "keep_all", "waiting", "status"):
        monkeypatch.setattr(coders, name, getattr(fake, name))
    monkeypatch.setattr(morning, "approvals", lambda: tmp_path / "approvals")
    monkeypatch.setattr(morning, "plan", lambda work=None: {"steps": [{"go": "start"}]})
    app = App(tmp_path)
    server = make_server(app)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield app, fake, server.server_address[1]
    server.shutdown()
    server.server_close()


def test_the_old_routes_start_and_keep_nothing(real_studio):
    app, fake, port = real_studio
    for path, body in (("/api/coders/start", {"size": 4}), ("/api/coders/keep", {"run": "r1"}),
                       ("/api/coders/keep-all", {}), ("/api/coders/keep-all", {"runs": ["r1", "r2"]})):
        status, said = post(port, path, body, app.token)
        assert status == 428 and "Kosi asks first" in said.get("error", ""), (path, status, said)
    assert fake.calls == []


def test_looks_good_on_the_morning_plan_only_asks_to_start(real_studio):
    app, fake, port = real_studio
    status, said = post(port, "/api/morning/approve", {"by": "test"}, app.token)
    assert status == 200 and said["started"] == 0
    card = said["card"]
    assert (card["action"], card["params"], card["state"]) == ("coders.start", {"size": 3}, "waiting")
    assert fake.calls == []  # Looks good alone started nothing
    no = {"id": card["id"], "yes": False, "action": card["action"], "params": card["params"]}
    assert post(port, "/api/kosi/answer", no, app.token)[1]["ran"] is False
    assert post(port, "/api/kosi/answer", {**no, "yes": True}, app.token)[0] == 409  # a no is final
    assert fake.calls == []
    card = post(port, "/api/morning/approve", {"by": "test"}, app.token)[1]["card"]
    yes = {"id": card["id"], "yes": True, "action": card["action"], "params": card["params"]}
    assert post(port, "/api/kosi/answer", yes, app.token)[1]["ran"] is True
    assert post(port, "/api/kosi/answer", yes, app.token)[0] == 409  # used once
    assert fake.calls == [("start", 3)]


def test_keep_and_keep_all_run_once_on_a_yes_and_never_otherwise(real_studio):
    app, fake, port = real_studio
    def card(action, params):
        status, c = post(port, "/api/kosi/propose", {"action": action, "params": params}, app.token)
        assert status == 200, c
        return {"id": c["id"], "action": c["action"], "params": c["params"]}
    keep = card("coders.keep", {"run": "r1"})
    assert post(port, "/api/kosi/answer", {**keep, "yes": False}, app.token)[1]["ran"] is False
    every = card("coders.keep_all", {"runs": ["r2", "r1"]})
    assert post(port, "/api/kosi/answer", {**every, "yes": True, "params": {"runs": ["r1"]}}, app.token)[0] == 409
    assert fake.calls == []  # a no and a changed card run nothing
    keep = card("coders.keep", {"run": "r2"})
    assert post(port, "/api/kosi/answer", {**keep, "yes": True}, app.token)[1]["ran"] is True
    assert post(port, "/api/kosi/answer", {**keep, "yes": True}, app.token)[0] == 409
    every = card("coders.keep_all", {"runs": ["r2", "r1"]})
    assert post(port, "/api/kosi/answer", {**every, "yes": True}, app.token)[1]["ran"] is True
    assert fake.calls == [("keep", "r2"), ("keep_all", ["r1", "r2"])]


def test_only_the_gate_reaches_start_keep_and_keep_all():
    """Read Kosika's own code: coders.start/keep/keep_all are called only in
    the three App methods, and those only by the gate's actions."""
    import re

    root = Path(__file__).resolve().parents[1] / "kosika"
    direct = re.compile(r"\bcoders\.(start|keep|keep_all)\(")
    through = re.compile(r"\.(start_coders|keep_coder_run|keep_all_coder_runs)\(")
    found_direct, found_through = [], []
    for path in sorted(root.rglob("*.py")):
        if path.name == "coders.py":
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if direct.search(line):
                found_direct.append((path.name, line.strip()))
            if through.search(line) and not line.strip().startswith("def "):
                found_through.append(path.name)
    assert sorted(found_direct) == [("app.py", "return coders.keep(name)"),
                                    ("app.py", "return coders.keep_all(names)"),
                                    ("app.py", "started = coders.start(size)")]
    assert found_through == ["kosi_gate.py"] * 3


# -- an ask that names actions: cards in order, nothing runs on the ask ------

def test_an_ask_names_actions_in_order_and_runs_none_of_them(real_studio):
    app, fake, port = real_studio
    status, answer = post(port, "/api/kosi/ask", {"text": "start 2 coders then keep all that passed"}, app.token)
    assert status == 200
    assert answer["actions"] == [{"label": "Start coders", "action": "coders.start", "params": {"size": 2}},
                                 {"label": "Keep all", "action": "coders.keep_all", "params": {"runs": ["r1", "r2"]}}]
    assert answer["studio"]["view"] == "coders" and answer["plan"]["tools"] == ["Studio"]
    assert fake.calls == []  # asking is not doing
    # as the window does it: one card, a yes, then the next card
    for a in answer["actions"]:
        status, c = post(port, "/api/kosi/propose", {"action": a["action"], "params": a["params"]}, app.token)
        assert status == 200
        assert post(port, "/api/kosi/answer", {"id": c["id"], "yes": True, "action": c["action"], "params": c["params"]}, app.token)[1]["ran"]
    assert fake.calls == [("start", 2), ("keep_all", ["r1", "r2"])]


def test_only_whole_asks_of_known_actions_become_cards():
    from kosika.kosi_door import actions_wanted

    waiting, models = (lambda: {"r1"}), (lambda: {"qwen2.5-coder:3b"})
    assert actions_wanted("start coders and draw a cat", waiting, models) == []  # one clause is not an action
    assert actions_wanted("start the engine", waiting, models) == []
    assert actions_wanted("keep all", lambda: set(), models) == []  # nothing waits: nothing to ask
    assert actions_wanted("run a quick scorecard", waiting, lambda: set()) == []  # no model to run on
    assert actions_wanted("Start two coders, then keep everything.", waiting, models)[0]["params"] == {"size": 2}
    assert actions_wanted("run a full scorecard on gemma3:4b", waiting, models)[0]["params"] == {"model": "gemma3:4b", "quick": False}
