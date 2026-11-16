"""Kosika's own models, without naming one.

`kosika studio` asks for a model, and that is right for a command: nothing
reaches a model that was not named, and a name is a grant. An app someone
double-clicks has nobody at a terminal to name one, so it would open showing
agents it can never run.

This starts Kosika's virtual model router -- the one the daily coder already
uses -- inside the app's own process, on loopback, and gives Studio its
address. The router keeps the order in its ledger: the free models first,
this computer's own after them, and the ones that answer well sooner. Studio
then knows it as `kosika-virtual`, whatever model answers behind it.

Nothing here reaches the network by itself except through models the owner's
own router.json already names, with keys already in the environment.
"""

from __future__ import annotations

import importlib.util
import json
import os
import socket
import sys
import threading
from pathlib import Path
from typing import Any

#: The name Studio knows the router by. The router answers for any name; the
#: label is what the run's report calls the model.
MODEL = "kosika-virtual"
#: The port the daily coder uses, so a router already running there is the
#: same one this would have started.
PORT = 8791


def folder() -> Path:
    """Where the router's program and its config live, beside this code."""

    return Path(__file__).resolve().parent.parent / "examples" / "virtual_models"


def script() -> Path | None:
    """The router's program, or None when this copy of Kosika has none."""

    found = folder() / "learning_router.py"
    return found if found.is_file() else None


def up(port: int = PORT) -> bool:
    """True when something is already answering on that loopback port."""

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        return False


def available() -> bool:
    """True when a router could start here and has a model to ask.

    The same rule the router itself applies: a model with a `key` in
    router.json is only usable when that key is set, and a router with no
    usable model refuses to start.
    """

    if script() is None:
        return False
    config = folder() / "router.json"
    try:
        data: Any = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, dict):
        return False
    for model in models.values():
        if not isinstance(model, dict):
            continue
        key = model.get("key")
        if not key or os.environ.get(str(key)):
            return True
    return False


def module() -> Any | None:
    """The router loaded as a module, from beside this code.

    It is not a package on purpose: `examples/` is a folder of things to read
    and run, and the daily coder starts it as a program. Loading it here keeps
    one copy of the router rather than a second one kept in step by hand.
    """

    found = script()
    if found is None:
        return None
    where = str(found.parent)
    added = where not in sys.path
    if added:
        sys.path.insert(0, where)
    try:
        spec = importlib.util.spec_from_file_location("kosika_learning_router", found)
        if spec is None or spec.loader is None:
            return None
        loaded = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = loaded
        spec.loader.exec_module(loaded)
        return loaded
    except Exception:  # a broken example must not stop the app opening
        return None
    finally:
        if added:
            try:
                sys.path.remove(where)
            except ValueError:
                pass


def start(port: int = 0) -> str | None:
    """Start the router in this process and give back its /v1 address.

    `port` 0 lets the system pick one. When a router is already running on the
    daily coder's port it is used instead, so two of them never fight over the
    same ledger. None means no model could be reached, and Studio opens as it
    did before: to look, read and test, but not to run.
    """

    if not available():
        return None
    if up(PORT):
        return f"http://127.0.0.1:{PORT}/v1"
    router = module()
    if router is None:
        return None
    keeps = Path.home() / ".kosika"
    try:
        keeps.mkdir(parents=True, exist_ok=True)
        ledger = router.Ledger(keeps / "router-ledger.json")
        server = router.make_server(
            folder() / "router.json", keeps / "virtual-router.jsonl", ledger, port
        )
    except SystemExit:  # the router's own refusal: no usable model
        return None
    except Exception:
        return None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}/v1"
