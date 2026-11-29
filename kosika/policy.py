"""G12: which tool calls may run without asking.

The language already has the coarse rule — a tool declared ``access: execute``
is approved before it runs — but a declaration is a claim, not a fact. A tool
named ``tell_phone`` or one whose operation is ``"send"`` can be declared
``observe`` and then send without a person ever seeing it.

This module reads the claim and the act. If a tool's name or operation is a
risky verb, the checker refuses a declaration weaker than ``execute``, so the
approval gate that already exists is the one that applies. Reading stays free:
``search``, ``read``, ``list`` and the rest need no approval, and a tool whose
intent cannot be classified is left to its declared access.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: Acts a person should see before they happen. A tool whose name or operation
#: contains one of these must be declared ``access: execute``.
RISKY_VERBS = frozenset(
    {
        "send",
        "submit",
        "post",
        "publish",
        "pay",
        "buy",
        "purchase",
        "charge",
        "transfer",
        "refund",
        "delete",
        "remove",
        "move",
        "rename",
        "chmod",
        "exec",
        "shell",
        "write",
        "save",
        "create",
        "update",
        "push",
        "merge",
        "drop",
        "kill",
        "upload",
        "install",
        "deploy",
        "email",
        "mail",
    }
)

#: Acts that only look. They never need approval on their own account.
READ_VERBS = frozenset(
    {
        "read",
        "list",
        "search",
        "get",
        "view",
        "open",
        "look",
        "stat",
        "find",
        "head",
        "tail",
        "cat",
        "browse",
        "navigate",
        "fetch",
        "query",
        "show",
        "load",
        "inspect",
        "check",
        "ask",
        "answer",
        "think",
    }
)

#: Words that say nothing about risk on their own: ``send_note`` and
#: ``read_note`` are told apart by the verb, not by the noun.
NEUTRAL_WORDS = frozenset(
    {"a", "an", "and", "the", "to", "of", "my", "me", "file", "files", "note", "notes",
     "doc", "docs", "page", "pages", "url", "text", "phone", "mail", "message", "data"}
)


#: Verbs that are free when they go to the notification channel the person
#: named at the start of the run (``kosika run --notify URL``). Sending there
#: is the thing they asked for, not a side effect they never saw.
NOTIFY_VERBS = frozenset({"send", "notify", "email", "mail"})

#: Sources that are Kosika's own state rather than the world: a board an agent
#: posts to, a memory it keeps. Writing there changes nothing outside the run
#: and is visible in its trace, so it does not ask. A file, a site, a shell or
#: another agent still does.
INTERNAL_SOURCES = ("board:", "memory:", "system:notify", "system:board")


@dataclass(frozen=True)
class Ruling:
    """What a call is understood to do, and the word that said so."""

    action: str  # "read" | "risky" | "unknown"
    verb: str | None
    reason: str


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in re.split(r"[^A-Za-z]+", text) if token]


def action_of(
    name: str, operation: str | None = None, source: str | None = None
) -> Ruling:
    """Classify a tool by its name, its operation and where it reaches.

    A risky word wins over a reading word: ``read_and_delete`` deletes. An
    unknown tool is ``unknown``, which leaves the declared access to decide.
    """
    tokens = _tokens(name) + _tokens(operation or "")
    internal = (source or "").startswith(INTERNAL_SOURCES)
    for token in tokens:
        if token in RISKY_VERBS:
            if internal and token in NOTIFY_VERBS:
                return Ruling(
                    "read",
                    token,
                    "only reaches the notification channel the person named",
                )
            if internal:
                return Ruling(
                    "read",
                    token,
                    "only changes Kosika's own state, not the world",
                )
            return Ruling("risky", token, f"does something that asks first ({token})")
    for token in tokens:
        if token in READ_VERBS:
            return Ruling("read", token, f"only reads ({token})")
    return Ruling("unknown", None, "cannot be classified by name")


def requires_execute(
    name: str, operation: str | None = None, source: str | None = None
) -> bool:
    """Whether a tool must be declared ``access: execute``."""
    return action_of(name, operation, source).action == "risky"
