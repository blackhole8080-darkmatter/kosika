"""Kosika AI front door: a tiny local server for the page. Python standard library only.

Run from the repo root:   py -3.12 examples/front_door/front_door_server.py
Then open http://127.0.0.1:8765 in Chrome. Nothing leaves your computer.

Every request you type is routed by examples/front_door/front_door.kos, run by
the Kosika CLI. This file only passes text in and the answer back.
"""
import ast, json, os, subprocess, sys, tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PROGRAM = os.path.join(HERE, "front_door.kos")
MEMORY = os.path.join(ROOT, "front_door_memory")
os.makedirs(MEMORY, exist_ok=True)


def kosika(workflow, payload):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(payload, f)
        path = f.name
    try:
        env = dict(os.environ, PYTHONPATH=ROOT)
        out = subprocess.run([sys.executable, "-m", "kosika.cli", "run", PROGRAM, "--workflow", workflow,
                              "--input", path, "--memory", MEMORY], capture_output=True, text=True, env=env, cwd=ROOT, timeout=120)
    finally:
        os.unlink(path)
    for line in out.stdout.splitlines():
        if line.startswith("{"):
            return ast.literal_eval(line)
    return {"error": (out.stderr or out.stdout)[-400:]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, kind="application/json"):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/route":
            self.send(json.dumps(kosika("front_route", {"ask": {"text": q.get("q", [""])[0]}})))
        elif u.path == "/teach":
            self.send(json.dumps(kosika("front_teach", {"l": {"text": q.get("q", [""])[0], "tool": q.get("tool", [""])[0]}})))
        else:
            with open(os.path.join(HERE, "front_door.html"), encoding="utf-8") as f:
                self.send(f.read(), "text/html")


if __name__ == "__main__":
    print("Kosika AI front door on http://127.0.0.1:8765  (Ctrl+C to stop)")
    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
