"""The panel: a request, the work it did, the conflict as two readings, and
every change allowed from the page."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from kosika.coder_cli import Refused
from kosika.coder_panel import REFUSED, Panel


class FakeCoder:
    """What the panel needs of a session, and nothing else."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.index = None
        self.provider = None
        self.done: list[str] = []
        self.last_conflict_parts: dict[str, Any] | None = None
        self.approve: Any = lambda request: True
        self.seen: list[str] = []
        self.gate = threading.Event()

    def ask(self, task: str) -> str:
        self.seen.append(task)
        self.gate.wait(5)
        self.done.append(f"read_file {task}.kos")
        if self.last_conflict_parts is not None:
            return "stopped"
        return "I read the file."


@contextmanager
def running(panel: Panel) -> Iterator[str]:
    server = panel.server(port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def get(url: str, path: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url + path, timeout=5) as reply:
            return reply.status, reply.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def post(url: str, path: str, body: dict[str, Any]) -> tuple[int, Any]:
    request = urllib.request.Request(
        url + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def state(url: str, token: str) -> dict[str, Any]:
    code, text = get(url, f"/api/state?token={token}")
    assert code == 200, text
    return json.loads(text)


def until(url: str, token: str, ready: Any, seconds: float = 5.0) -> dict[str, Any]:
    """The state, once it is what the test is waiting for."""

    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = state(url, token)
        if ready(found):
            return found
        time.sleep(0.02)
    raise AssertionError(f"the panel never reached that state: {state(url, token)}")


def test_the_page_is_only_for_the_address_that_printed(tmp_path: Path) -> None:
    panel = Panel(FakeCoder(tmp_path))
    with running(panel) as url:
        assert get(url, "/")[0] == 403
        code, page = get(url, f"/?token={panel.token}")
        assert code == 200
        assert "kosika coder" in page
        assert "What should change?" in page


def test_a_request_is_shown_with_the_steps_it_took(tmp_path: Path) -> None:
    coder = FakeCoder(tmp_path)
    coder.gate.set()
    panel = Panel(coder)
    with running(panel) as url:
        code, _ = post(url, f"/api/ask?token={panel.token}", {"text": "tidy totals"})
        assert code == 200
        found = until(url, panel.token, lambda s: s["turns"][-1]["said"] is not None)
        turn = found["turns"][-1]
        assert turn["asked"] == "tidy totals"
        assert turn["said"] == "I read the file."
        assert turn["steps"] == ["read_file tidy totals.kos"]
        assert found["running"] is False


def test_an_empty_request_is_refused(tmp_path: Path) -> None:
    panel = Panel(FakeCoder(tmp_path))
    with running(panel) as url:
        code, said = post(url, f"/api/ask?token={panel.token}", {"text": "  "})
        assert code == 409
        assert "say what should change" in said["error"]


def test_the_conflict_is_two_readings_and_no_change(tmp_path: Path) -> None:
    coder = FakeCoder(tmp_path)
    coder.gate.set()
    coder.last_conflict_parts = {
        "path": "totals.kos",
        "declaration": "fn line_total",
        "comment": "adds a row's line total, before discount",
        "request": "apply the discount before the total",
        "written": [],
    }
    panel = Panel(coder)
    with running(panel) as url:
        post(url, f"/api/ask?token={panel.token}", {"text": "apply the discount"})
        found = until(
            url, panel.token, lambda s: s["turns"][-1]["conflict"] is not None
        )
        conflict = found["turns"][-1]["conflict"]
        assert conflict["comment"] == "adds a row's line total, before discount"
        assert conflict["request"] == "apply the discount before the total"
        assert conflict["path"] == "totals.kos"
        _, page = get(url, f"/?token={panel.token}")
        assert "the code says" in page
        assert "you asked" in page


def write_turn(coder: FakeCoder, panel: Panel, ran: list[str]) -> None:
    """A turn that asks before writing, as the coder's own does."""

    def ask(task: str) -> str:
        # The shape the runtime really asks with: one plan, one action.
        allowed = coder.approve(
            {
                "tool": "$plan",
                "arguments": {
                    "agent": "coder",
                    "actions": [
                        {
                            "tool": "write_file",
                            "arguments": {"path": "a.kos", "text": "x"},
                        }
                    ],
                },
            }
        )
        if not allowed:
            raise Refused
        ran.append("a.kos")
        return "wrote a.kos"

    coder.ask = ask  # type: ignore[method-assign]
    coder.approve = panel.approve


def test_a_write_runs_only_once_the_page_allows_it(tmp_path: Path) -> None:
    coder = FakeCoder(tmp_path)
    panel = Panel(coder)
    ran: list[str] = []
    write_turn(coder, panel, ran)
    with running(panel) as url:
        post(url, f"/api/ask?token={panel.token}", {"text": "write a.kos"})
        waiting = until(url, panel.token, lambda s: s["pending"] is not None)
        # No `$plan` on the page: the rows already say what would run.
        assert waiting["pending"]["tool"] == ""
        assert waiting["pending"]["rows"][0].startswith("coder wants to carry out")
        assert any("a.kos" in row for row in waiting["pending"]["rows"])
        assert ran == []

        code, _ = post(url, f"/api/allow?token={panel.token}", {"allow": True})
        assert code == 200
        found = until(url, panel.token, lambda s: s["turns"][-1]["said"] is not None)
        assert found["turns"][-1]["said"] == "wrote a.kos"
        assert found["pending"] is None
        assert ran == ["a.kos"]


def test_a_denied_write_is_said_plainly_and_runs_nothing(tmp_path: Path) -> None:
    coder = FakeCoder(tmp_path)
    panel = Panel(coder)
    ran: list[str] = []
    write_turn(coder, panel, ran)
    with running(panel) as url:
        post(url, f"/api/ask?token={panel.token}", {"text": "write a.kos"})
        until(url, panel.token, lambda s: s["pending"] is not None)
        post(url, f"/api/allow?token={panel.token}", {"allow": False})
        found = until(url, panel.token, lambda s: s["turns"][-1]["said"] is not None)
        turn = found["turns"][-1]
        assert turn["said"] == REFUSED
        assert turn["error"] is None
        assert found["pending"] is None
        assert ran == []


def test_only_one_request_runs_at_a_time(tmp_path: Path) -> None:
    coder = FakeCoder(tmp_path)  # its gate is shut, so the first turn stays open
    panel = Panel(coder)
    with running(panel) as url:
        assert post(url, f"/api/ask?token={panel.token}", {"text": "first"})[0] == 200
        until(url, panel.token, lambda s: s["running"])
        code, said = post(url, f"/api/ask?token={panel.token}", {"text": "second"})
        assert code == 409
        assert "still running" in said["error"]
        coder.gate.set()
        until(url, panel.token, lambda s: s["running"] is False)


def test_an_approval_that_was_never_asked_for_is_refused(tmp_path: Path) -> None:
    panel = Panel(FakeCoder(tmp_path))
    with running(panel) as url:
        code, said = post(url, f"/api/allow?token={panel.token}", {"allow": True})
        assert code == 409
        assert "nothing is waiting" in said["error"]
