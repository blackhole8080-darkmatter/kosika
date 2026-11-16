"""Kosika's models, chosen for a window nobody typed a model into.

The app must open able to run agents: an empty window that can only be looked
at is the thing this fixes. These tests hold the rule for when a router can run
at all (it is the router's own rule, not a second one), and check that starting
one in this process really answers on loopback.
"""

from __future__ import annotations

import json
import socketserver
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from kosika import virtual_defaults


def router_folder(tmp_path: Path, models: dict) -> Path:
    folder = tmp_path / "virtual_models"
    folder.mkdir()
    (folder / "learning_router.py").write_text("", encoding="utf-8")
    (folder / "router.json").write_text(
        json.dumps({"models": models, "routes": {}}), encoding="utf-8"
    )
    return folder


def test_a_copy_of_kosika_without_the_router_cannot_run_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(virtual_defaults, "folder", lambda: tmp_path / "nowhere")
    assert virtual_defaults.script() is None
    assert virtual_defaults.available() is False
    assert virtual_defaults.start() is None


def test_a_model_whose_key_is_missing_is_not_a_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = router_folder(tmp_path, {"groq": {"key": "GROQ_API_KEY"}})
    monkeypatch.setattr(virtual_defaults, "folder", lambda: folder)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert virtual_defaults.available() is False

    monkeypatch.setenv("GROQ_API_KEY", "a-key")
    assert virtual_defaults.available() is True


def test_a_model_on_this_computer_needs_no_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = router_folder(tmp_path, {"qwen": {"url": "http://127.0.0.1:11434/v1"}})
    monkeypatch.setattr(virtual_defaults, "folder", lambda: folder)
    assert virtual_defaults.available() is True


def test_a_router_with_no_config_at_all_is_no_router(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "virtual_models"
    folder.mkdir()
    (folder / "learning_router.py").write_text("", encoding="utf-8")
    monkeypatch.setattr(virtual_defaults, "folder", lambda: folder)
    assert virtual_defaults.available() is False


def test_a_router_started_in_this_process_answers_on_loopback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if not virtual_defaults.available():
        pytest.skip("this computer has no model the router could ask")

    # Port 0 is never something to connect to, so this starts a fresh router
    # instead of reusing whichever one the daily coder may have left running.
    monkeypatch.setattr(virtual_defaults, "PORT", 0)
    url = virtual_defaults.start()
    assert url is not None
    assert url.startswith("http://127.0.0.1:")
    assert url.endswith("/v1")

    request = urllib.request.Request(url + "/models")
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            assert answer.status == 200
    except urllib.error.HTTPError as refused:  # it answered, which is the point
        assert refused.code in (401, 403, 404, 405)


def test_the_port_the_daily_coder_uses_is_reused_when_it_is_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if not virtual_defaults.available():
        pytest.skip("this computer has no model the router could ask")
    # A server on the daily coder's port: the app must use it, not start a
    # second router over the same ledger.
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), socketserver.BaseRequestHandler) as there:
        monkeypatch.setattr(virtual_defaults, "PORT", there.server_address[1])
        assert virtual_defaults.up(virtual_defaults.PORT) is True
        assert virtual_defaults.start() == f"http://127.0.0.1:{there.server_address[1]}/v1"
