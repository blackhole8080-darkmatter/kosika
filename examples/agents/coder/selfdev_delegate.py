"""Kosika coder as a self-dev delegate: reads one request from stdin, runs the
coder's main workflow against it, and lets the changed files speak for it.

This is the command you pass to `kosika selfdev run --command` when a hosted
coding assistant is not available:

    kosika selfdev run --command "python examples/agents/coder/selfdev_delegate.py"

The coder edits files in place. After it finishes, selfdev snapshots what
changed, runs the gate (compile, import, lint, your tests), and keeps or
reverts the change byte for byte. Nothing the coder says is trusted; the tree
decides.

Exit codes:

  0  the coder finished (whether or not it wrote anything)
  2  setup failed (no program, no model, no folder)
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from kosika.app import App  # noqa: E402


def local_model() -> str:
    """The model a local server is asked for: whatever this computer has."""

    return os.environ.get("KOSIKA_CODER_MODEL", "local")


def local_url() -> str:
    """Where the local server listens."""

    return os.environ.get("KOSIKA_CODER_URL", "http://127.0.0.1:11434/v1")


def binder(program):
    """Bind every model the program declares to a local OpenAI-compatible
    server, so no hosted model is needed. ``KOSIKA_CODER_MODEL`` names the
    model that server has installed; ``KOSIKA_CODER_URL`` moves it."""
    from kosika.model import OpenAICompatibleProvider

    url = local_url()
    name = local_model()
    return {
        model.name: OpenAICompatibleProvider(
            url,
            name,
            api_key="none",
            protocol="openai",
            timeout=300,
        )
        for model in program.models
        if model.provider is None
    }


def main() -> int:
    prompt = sys.stdin.read()
    if not prompt.strip():
        print("selfdev coder: nothing on stdin, nothing to do", file=sys.stderr)
        return 0

    app = App(
        REPO / "examples" / "agents" / "coder",
        bind_models=binder,
        model_label=local_model(),
        allow_folder=REPO,
        allow_shell=True,
    )
    agents = list(app.agents())
    if not agents:
        print("selfdev coder: no agents found", file=sys.stderr)
        return 2
    agent = next((key for key in agents if key.startswith("coder/")), agents[0])

    job = app.start(agent, {"text": prompt})
    started = time.monotonic()
    while job.state in ("running", "waiting") and time.monotonic() - started < 1800:
        if job.state == "waiting":
            app.decide(job.id, True)
        time.sleep(0.5)

    if job.error:
        print(f"selfdev coder: {job.error}", file=sys.stderr)
        return 2

    print((getattr(job, "text", "") or "").strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
