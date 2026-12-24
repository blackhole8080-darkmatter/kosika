"""Where Kosi's own words come from: this laptop, or a free cloud model.

Three small calls are Kosi's own: talking with you, choosing a helper when the
lessons are unsure, and choosing a tool when the word rules are. Each carries
what you typed, so where they go is yours to say.

laptop  (the default) Ollama on this computer, asked directly. Kosika's model
        router is not used: when a model here is too slow, the router passes
        the request on to a cloud service.
cloud   Groq's free model first, with this laptop's as the spare. Only after
        your yes to the card (action `chat.place` in kosi_gate.py), and only
        when GROQ_API_KEY is set here.

This is about Kosi's own calls only. A helper agent or a coder that needs a
model still uses the models Studio was started with.
"""

from __future__ import annotations

import copy
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

#: All the model calls of one ask together get this long. Studio's own limit
#: is for coding work: 120 seconds a try, so a chat could hang for minutes.
THINK_SECONDS = 60.0
#: How long the cloud may take before this laptop's model gets the rest.
CLOUD_SECONDS = 20.0
OLLAMA = "http://127.0.0.1:11434"
CLOUD_URL = "https://api.groq.com/openai/v1"
CLOUD_MODEL = "openai/gpt-oss-20b"
CLOUD_KEY = "GROQ_API_KEY"
CLOUD_SPOKE = "Groq's free cloud model"
#: Models made for talk, best first; a coding model only when none is here.
TALKERS = ("qwen3", "llama3", "gemma", "qwen2.5:", "phi", "mistral")


def _file() -> Path:
    from .kosi_door import kosi_home

    return kosi_home() / "chat-place.json"


def can_cloud() -> bool:
    return bool(os.environ.get(CLOUD_KEY, "").strip())


def place() -> str:
    """"cloud" only when you said so and its key is here; else "laptop"."""

    try:
        said = json.loads(_file().read_text(encoding="utf-8")).get("place")
    except (OSError, ValueError, AttributeError):
        said = "laptop"
    return "cloud" if said == "cloud" and can_cloud() else "laptop"


def put(where: str) -> dict[str, Any]:
    """Change it. Called only by the approval gate, after your yes."""

    if where not in ("laptop", "cloud"):
        raise ValueError("Kosi's chat goes to the laptop or to the cloud.")
    if where == "cloud" and not can_cloud():
        raise ValueError(f"{CLOUD_KEY} is not set on this computer.")
    file = _file()
    file.parent.mkdir(parents=True, exist_ok=True)
    fresh = file.with_suffix(".new")
    fresh.write_text(json.dumps({"place": where}), encoding="utf-8")
    fresh.replace(file)
    return {"told": "Kosi's chat now goes to Groq's free cloud model." if where == "cloud"
            else "Kosi's chat now stays on this laptop."}


def _once(more: dict[str, Any] | None = None) -> Any:
    """One plain request: no waiting and asking again, which Studio's own
    transport does for minutes when a service is busy."""

    def send(request: urllib.request.Request, timeout: float) -> bytes:
        if more:
            request.data = json.dumps({**json.loads(request.data), **more}).encode("utf-8")
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return answer.read()

    return send


def local_model(names: list[str]) -> str:
    """The best model here to talk with. A name with "cloud" runs elsewhere,
    even though Ollama lists it, so it never counts as this laptop's."""

    here = [n for n in names if "embed" not in n.lower() and "cloud" not in n.lower()]
    plain = [n for n in here if "coder" not in n.lower()]
    for kind in TALKERS:
        for n in plain:
            if n.lower().startswith(kind):
                return n
    return next(iter(plain), "") or next((n for n in here if n.endswith(":3b")), "") or next(iter(here), "")


def _installed() -> list[str]:
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=3) as answer:
            return [str(m["name"]) for m in json.loads(answer.read())["models"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _on_this_laptop(provider: Any) -> bool:
    """Whether a model Studio was started with surely answers here: not
    through the router, not from another address, not a cloud name in Ollama,
    and not a command that could send the words anywhere."""

    from . import ai_page

    if "cloud" in str(getattr(provider, "model", "")).lower():
        return False
    url = urllib.parse.urlsplit(str(getattr(provider, "endpoint", "")))
    return url.hostname in ("127.0.0.1", "localhost", "::1") and url.port != ai_page.ROUTER_PORT


class Hurried:
    """The models for one ask, sharing one time budget over all its calls.
    Each is asked in turn; when the time is spent the next call fails at once,
    and Kosi says so."""

    def __init__(self, *models: Any, seconds: float = THINK_SECONDS) -> None:
        self._models, self._left = [copy.copy(m) for m in models], seconds
        self.spoke = ""  # who answered last, in words

    @property
    def cloud(self) -> bool:
        """Whether a larger model than this laptop's is asked first."""

        return str(getattr(self._models[0], "endpoint", "")).startswith(CLOUD_URL)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):  # not there yet while being copied
            raise AttributeError(name)
        return getattr(self._models[0], name)

    def complete(self, request: Any) -> Any:
        from .model import ModelProviderError

        failed: Exception = ModelProviderError("the model took too long for this ask")
        for model in self._models:
            if self._left < 1:
                break
            if hasattr(model, "timeout"):
                model.timeout = min(float(model.timeout), self._left)
            began = time.monotonic()
            try:
                got = model.complete(request)
                self.spoke = CLOUD_SPOKE if str(getattr(model, "endpoint", "")).startswith(CLOUD_URL) else "this laptop's model"
                return got
            except (ModelProviderError, OSError) as exc:
                failed = exc
            finally:
                self._left -= time.monotonic() - began
        raise failed


def thinker(app: Any, program: Any) -> Any:
    """Kosi's model for one ask, from where you said; None when there is none."""

    from .model import OpenAICompatibleProvider

    models: list[Any] = []
    if place() == "cloud":
        cloud = OpenAICompatibleProvider(CLOUD_URL, CLOUD_MODEL, api_key=os.environ[CLOUD_KEY].strip(),
                                         timeout=CLOUD_SECONDS, transport=_once({"reasoning_effort": "low"}))
        cloud.think = None  # Groq refuses a request that carries it
        models.append(cloud)
    bind = getattr(app, "bind_models", None)
    bound = None
    if callable(bind):
        try:
            bound = bind(program).get("kosi_picker")
        except Exception:
            bound = None
    if bound is not None and _on_this_laptop(bound):
        bound = copy.copy(bound)
        bound._transport = _once()
        models.append(bound)
    else:
        name = local_model(_installed())
        if name:
            # qwen3 would spend the whole reply on thinking aloud
            models.append(OpenAICompatibleProvider(OLLAMA, name, timeout=THINK_SECONDS, protocol="ollama", transport=_once(),
                                                   think=False if name.startswith("qwen3") else None))
    return Hurried(*models) if models else None
