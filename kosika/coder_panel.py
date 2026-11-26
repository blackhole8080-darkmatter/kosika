"""The coder as a page: one box to ask in, the work shown as it happens, and
the conflict it stops on shown as two readings.

The terminal is where the coder was first used, and it is still the same
session here: the page drives `Coder.ask` and nothing else, so a request typed
in the browser takes the same gate, the same journal and the same approval as
one typed at the prompt. The only thing the page adds is a place to look --
every tool call as it is made, every file it changed, and, when a request
contradicts what the code says it does, both readings side by side, so the
person decides and the model is never asked to.

Every action still waits for a person: the approval the terminal would have
asked for opens as a card in the page, and the turn blocks until it is
answered.
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
from dataclasses import asdict, dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .coder_cli import Refused, show_plan

#: How long an action waits for its answer before it is treated as refused.
APPROVAL_WAIT = 900.0
MAX_BODY = 64 * 1024
#: Turns kept for the page. The session itself keeps every one of them.
SHOWN = 40
#: What a declined action says: the turn ended, and nothing was written.
REFUSED = "Not allowed, so nothing was written."


class PanelError(ValueError):
    """The page asked for something that cannot be done now, said plainly."""


@dataclass
class Turn:
    """One request, what it did, and what came back."""

    asked: str
    said: str | None = None
    error: str | None = None
    steps: list[str] = field(default_factory=list)
    conflict: dict[str, Any] | None = None


class Panel:
    """The state one page shows, and the one turn it may run at a time."""

    def __init__(self, coder: Any, *, auto: bool = False) -> None:
        self.coder = coder
        self.auto = auto
        self.token = secrets.token_urlsafe(24)
        self.turns: list[Turn] = []
        self.running = False
        self._lock = threading.Lock()
        self._pending: dict[str, Any] | None = None
        self._decision: bool | None = None
        self._answered = threading.Event()

    # -- the page's three verbs ----------------------------------------

    def ask(self, text: str) -> dict[str, Any]:
        """Start one turn. It runs off the page, so the page can watch it."""

        asked = " ".join(str(text).split())
        if not asked:
            raise PanelError("say what should change")
        with self._lock:
            if self.running:
                raise PanelError("the last request is still running")
            turn = Turn(asked=asked)
            self.turns.append(turn)
            self.running = True
        threading.Thread(target=self._work, args=(turn,), daemon=True).start()
        return {"ok": True}

    def allow(self, allow: bool) -> dict[str, Any]:
        """Answer the action the turn is waiting on."""

        with self._lock:
            if self._pending is None:
                raise PanelError("nothing is waiting to be allowed")
            self._decision = allow is True
        self._answered.set()
        return {"ok": True, "allow": allow is True}

    def state(self) -> dict[str, Any]:
        with self._lock:
            turns = [asdict(turn) for turn in self.turns[-SHOWN:]]
            running = self.running
            pending = dict(self._pending) if self._pending is not None else None
        index = getattr(self.coder, "index", None)
        return {
            "folder": str(getattr(self.coder, "folder", "")),
            "files": len(index.files) if index is not None else 0,
            "model": _model_name(self.coder),
            "running": running,
            "pending": pending,
            "turns": turns,
        }

    # -- the approval the coder asks for -------------------------------

    def approve(self, request: dict[str, Any]) -> bool:
        """What the terminal would have asked, asked in the page instead."""

        if self.auto:
            return True
        with self._lock:
            tool = str(request.get("tool", ""))
            self._pending = {
                # A plan is already described by its rows; its internal name
                # is not something to show the person answering.
                "tool": "" if tool == "$plan" else tool,
                "rows": show_plan(request),
            }
            self._decision = None
            self._answered.clear()
        self._answered.wait(APPROVAL_WAIT)
        with self._lock:
            decision = self._decision is True
            self._pending = None
            self._decision = None
        return decision

    # -- one turn, off the page ----------------------------------------

    def _work(self, turn: Turn) -> None:
        before = len(getattr(self.coder, "done", []))
        try:
            turn.said = self.coder.ask(turn.asked)
        except Refused:
            turn.said = REFUSED
        except Exception as exc:  # a turn that failed says why, in the page
            turn.error = str(exc) or exc.__class__.__name__
        finally:
            # `done` holds only the calls that changed something, so this is
            # the whole record of the turn: what ran, and what it changed.
            turn.steps = list(getattr(self.coder, "done", [])[before:])
            turn.conflict = getattr(self.coder, "last_conflict_parts", None)
            with self._lock:
                self.running = False

    # -- the server -----------------------------------------------------

    def server(self, port: int = 0, host: str = "127.0.0.1") -> ThreadingHTTPServer:
        panel = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "kosika-coder-panel"

            def log_message(self, *args: Any) -> None:
                # The page is the record; a line per poll would be noise.
                pass

            def do_GET(self) -> None:  # noqa: N802 - the name http.server calls
                self._route("GET")

            def do_POST(self) -> None:  # noqa: N802 - the name http.server calls
                self._route("POST")

            def _allowed(self, query: dict[str, list[str]]) -> bool:
                given = (
                    self.headers.get("X-Kosika-Token")
                    or (query.get("token") or [""])[0]
                )
                return hmac.compare_digest(given, panel.token)

            def _route(self, method: str) -> None:
                url = urlsplit(self.path)
                query = parse_qs(url.query)
                if not self._allowed(query):
                    self._json(403, {"error": "Open the address this printed."})
                    return
                try:
                    if method == "GET" and url.path == "/":
                        self._send(
                            200, PAGE.encode("utf-8"), "text/html; charset=utf-8"
                        )
                    elif method == "GET" and url.path == "/api/state":
                        self._json(200, panel.state())
                    elif method == "POST" and url.path == "/api/ask":
                        self._json(200, panel.ask(str(self._body().get("text", ""))))
                    elif method == "POST" and url.path == "/api/allow":
                        self._json(200, panel.allow(self._body().get("allow") is True))
                    else:
                        self._json(404, {"error": "There is no such page."})
                except PanelError as exc:
                    self._json(409, {"error": str(exc)})
                except (ValueError, OSError) as exc:
                    self._json(400, {"error": str(exc)})

            def _body(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= MAX_BODY:
                    raise PanelError("the request is empty or too large")
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise PanelError("the request must be an object")
                return body

            def _json(self, code: int, data: Any) -> None:
                self._send(
                    code,
                    json.dumps(data).encode("utf-8"),
                    "application/json; charset=utf-8",
                )

            def _send(self, code: int, body: bytes, kind: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

        return _PanelServer((host, port), Handler)


class _PanelServer(ThreadingHTTPServer):
    """One panel per port: a second one fails to bind instead of sharing."""

    allow_reuse_address = False


def _model_name(coder: Any) -> str | None:
    """Which model is answering, as the page should name it."""

    provider = getattr(coder, "provider", None)
    if provider is None:
        return None
    for field_name in ("name", "model"):
        found = getattr(provider, field_name, None)
        if isinstance(found, str) and found:
            return found
    return provider.__class__.__name__


def serve(coder: Any, port: int = 0, auto: bool = False) -> int:
    """Open the panel for this session and stay with it until Ctrl-C."""

    panel = Panel(coder, auto=auto)
    # The page asks; this session's approvals now wait for the page.
    coder.approve = panel.approve
    server = panel.server(port=port)
    address = f"http://127.0.0.1:{server.server_address[1]}/?token={panel.token}"
    # Flushed, so the address is there to read even when this is redirected.
    print(f"kosika coder: {Path(getattr(coder, 'folder', '.')).resolve()}", flush=True)
    print(f"  open {address}", flush=True)
    print("  every change asks first, in the page. Ctrl-C to leave.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>kosika coder</title>
<style>
:root{
  --bg:#0f1113;--panel:#161a1d;--line:#262c31;--ink:#e8eaec;--soft:#9aa3ab;
  --faint:#6b747c;--bad:#e0726b;--accent:#c7a76a;
  --mono:ui-monospace,SFMono-Regular,Menlo,monospace;
  --sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,sans-serif;
}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 var(--sans);
  display:flex;flex-direction:column}
header{display:flex;align-items:center;gap:14px;padding:12px 20px;
  border-bottom:1px solid var(--line);font-size:13px}
header b{font-weight:600;letter-spacing:.02em}
header .where{font:12px var(--mono);color:var(--faint);overflow:hidden;
  text-overflow:ellipsis;white-space:nowrap}
header .model{margin-left:auto;font:12px var(--mono);color:var(--soft);flex:none}
#log{flex:1;overflow:auto;padding:26px 20px 8px}
.col{max-width:780px;margin:0 auto}
#log .col{display:flex;flex-direction:column;gap:22px}
.turn{display:flex;flex-direction:column;gap:10px}
.you{display:flex;gap:10px;align-items:baseline}
.you .tag{font:11px var(--mono);color:var(--faint);text-transform:uppercase;
  letter-spacing:.08em;flex:none;width:52px}
.you .text{font-size:15px;white-space:pre-wrap}
.steps{display:flex;flex-direction:column;gap:3px;margin-left:62px}
.step{font:12px var(--mono);color:var(--faint);white-space:pre-wrap}
.said{margin-left:62px;white-space:pre-wrap}
.error{margin-left:62px;color:var(--bad);white-space:pre-wrap}
.conflict,.pending{margin-left:62px;border:1px solid var(--line);border-radius:12px;
  overflow:hidden;background:var(--panel)}
.pending{border-color:color-mix(in srgb,var(--accent) 45%,var(--line));padding:14px}
.conflict .head{padding:10px 14px;border-bottom:1px solid var(--line);
  font:12px var(--mono);color:var(--accent)}
.conflict .two{display:grid;grid-template-columns:1fr 1fr}
.conflict .side{padding:14px}
.conflict .side+.side{border-left:1px solid var(--line)}
.k{font:11px var(--mono);color:var(--faint);text-transform:uppercase;
  letter-spacing:.08em;margin-bottom:6px}
.conflict .v{font-size:14px;white-space:pre-wrap}
.conflict .foot{padding:10px 14px;border-top:1px solid var(--line);
  font:12px var(--mono);color:var(--soft)}
.pending .rows{font:12px/1.7 var(--mono);white-space:pre-wrap;max-height:220px;
  overflow:auto;margin-top:8px}
.pending .ask{display:flex;gap:8px;margin-top:12px}
button{font:13px var(--sans);border-radius:8px;border:1px solid var(--line);
  background:#1d2226;color:var(--ink);padding:7px 14px;cursor:pointer}
button.go{background:var(--ink);color:#0f1113;border-color:var(--ink);font-weight:600}
button.bad{color:var(--bad)}
button:disabled{opacity:.45;cursor:default}
footer{position:sticky;bottom:0;padding:10px 20px 18px;
  background:linear-gradient(to top,var(--bg) 65%,transparent)}
form{display:flex;gap:8px;align-items:flex-end;border:1px solid var(--line);
  background:var(--panel);border-radius:14px;padding:8px 8px 8px 14px}
textarea{flex:1;min-height:24px;max-height:200px;resize:none;border:0;
  background:transparent;color:var(--ink);font:15px/1.5 var(--sans);outline:none;
  padding:6px 0}
#status{min-height:16px;margin-top:6px;font:12px var(--mono);color:var(--faint)}
.empty{color:var(--soft);max-width:560px;margin:40px auto;text-align:center;
  font-size:14px;line-height:1.8}
.empty code{font:12px var(--mono);color:var(--ink)}
</style>
</head>
<body>
<header>
  <b>kosika coder</b>
  <span class="where" id="where"></span>
  <span class="model" id="model"></span>
</header>
<main id="log"><div class="col" id="col"></div></main>
<footer><div class="col">
  <form id="form">
    <textarea id="ask" rows="1" aria-label="Your request"
      placeholder="What should change?"></textarea>
    <button type="submit" class="go" id="send">Send</button>
  </form>
  <div id="status"></div>
</div></footer>
<script>
const TOKEN = new URLSearchParams(location.search).get("token") || "";
const log = document.getElementById("log");
const col = document.getElementById("col");
const where = document.getElementById("where");
const model = document.getElementById("model");
const form = document.getElementById("form");
const ask = document.getElementById("ask");
const send = document.getElementById("send");
const status = document.getElementById("status");

function h(tag, props, ...kids) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...kids.filter(kid => kid !== null && kid !== undefined && kid !== ""));
  return node;
}

async function api(path, body) {
  const url = path + (path.includes("?") ? "&" : "?") + "token=" + encodeURIComponent(TOKEN);
  const options = body === undefined ? {} : {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-Kosika-Token": TOKEN},
    body: JSON.stringify(body)
  };
  const reply = await fetch(url, options);
  const data = await reply.json().catch(() => ({error: reply.statusText}));
  if (!reply.ok) throw new Error(data.error || reply.statusText);
  return data;
}

function conflictCard(c) {
  const changed = (c.written || []).length
    ? " · already changed: " + c.written.join(", ") : "";
  return h("div", {class: "conflict"},
    h("div", {class: "head"}, "stopped: the request contradicts what the code says it does"),
    h("div", {class: "two"},
      h("div", {class: "side"}, h("div", {class: "k"}, "the code says"),
        h("div", {class: "v"}, c.comment)),
      h("div", {class: "side"}, h("div", {class: "k"}, "you asked"),
        h("div", {class: "v"}, c.request))),
    h("div", {class: "foot"}, c.path + " was not changed" + changed));
}

function turnEl(turn) {
  const parts = [h("div", {class: "you"},
    h("span", {class: "tag"}, "you"),
    h("span", {class: "text"}, turn.asked))];
  if (turn.steps.length) {
    parts.push(h("div", {class: "steps"}, ...turn.steps.map(step =>
      h("div", {class: "step"}, step))));
  }
  if (turn.conflict) parts.push(conflictCard(turn.conflict));
  else if (turn.error) parts.push(h("div", {class: "error"}, turn.error));
  else if (turn.said) parts.push(h("div", {class: "said"}, turn.said));
  return h("section", {class: "turn"}, ...parts);
}

function emptyState() {
  return h("div", {class: "empty"},
    h("div", null, "Send a request. The writer reads the ", h("code", null, "// element:"),
      " or ", h("code", null, "# element:"),
      " line above the declaration it is changing, and stops with both readings when they disagree."),
    h("div", {style: "margin-top:10px;color:var(--faint);font:12px var(--mono)"},
      "nothing is written until you allow it"));
}

function pendingCard(pending) {
  return h("div", {class: "pending"},
    h("div", {class: "k"}, pending.tool ? "allow " + pending.tool + "?" : "allow this?"),
    h("div", {class: "rows"}, pending.rows.join("\\n")),
    h("div", {class: "ask"},
      h("button", {class: "go", onclick: () => decide(true)}, "Allow"),
      h("button", {class: "bad", onclick: () => decide(false)}, "Deny")));
}

async function decide(allow) {
  try { await api("/api/allow", {allow}); } catch (error) { status.textContent = String(error.message || error); }
  await refresh(true);
}

let last = "";
function draw(state) {
  where.textContent = state.folder + " · " + state.files +
    (state.files === 1 ? " file" : " files");
  model.textContent = state.model ? "model: " + state.model : "no model";
  const pinned = log.scrollHeight - log.scrollTop - log.clientHeight < 90;
  const turns = state.turns;
  col.replaceChildren(...(turns.length ? turns.map(turnEl) : [emptyState()]));
  if (state.pending) col.append(pendingCard(state.pending));
  if (pinned) log.scrollTop = log.scrollHeight;
  send.disabled = state.running;
  const now = turns.length ? turns[turns.length - 1] : null;
  if (state.pending) status.textContent = "waiting for you to allow or deny.";
  else if (state.running) {
    const count = now ? now.steps.length : 0;
    status.textContent = "working" + (count ? " · " + count + " step(s) so far" : "…");
  } else status.textContent = "";
}

async function refresh(force) {
  try {
    const state = await api("/api/state");
    const text = JSON.stringify(state);
    if (force || text !== last) { last = text; draw(state); }
  } catch (error) { status.textContent = String(error.message || error); }
}

form.onsubmit = async event => {
  event.preventDefault();
  const text = ask.value.trim();
  if (!text) return;
  ask.value = "";
  resize();
  try { await api("/api/ask", {text}); } catch (error) { status.textContent = String(error.message || error); }
  await refresh(true);
};

ask.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); form.requestSubmit(); }
});
function resize() { ask.style.height = "auto"; ask.style.height = Math.min(ask.scrollHeight, 200) + "px"; }
ask.addEventListener("input", resize);

setInterval(refresh, 600);
refresh();
ask.focus();
</script>
</body>
</html>
"""
