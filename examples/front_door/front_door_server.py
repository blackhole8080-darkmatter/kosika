"""Kosika AI front door: a tiny local server for the page. Python standard library only.

Run from the repo root:   py -3.12 examples/front_door/front_door_server.py
Then open http://127.0.0.1:8765 in Chrome. Nothing leaves your computer.

Every request you type is routed by examples/front_door/front_door.kos, run by
the Kosika CLI. This file only passes text in and the answer back.
"""
import ast, json, os, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PROGRAM = os.path.join(HERE, "front_door.kos")
KOSI_ORB = os.path.join(HERE, "kosi_orb.kos")
DESIGNS = os.path.join(HERE, "front_designs.kos")
CODE = os.path.join(HERE, "front_code.kos")
CAPS = os.path.join(HERE, "front_caps.kos")
PERFORMER = os.path.join(HERE, "front_performer.kos")
DANCE = os.path.join(HERE, "front_dance.kos")
ANATOMY = os.path.join(HERE, "front_anatomy.kos")
# Research lives in the sibling kosika-agents repo (agents/research_mode/main.kos).
# Override with KOSIKA_AGENTS if it sits somewhere else.
AGENTS = os.environ.get("KOSIKA_AGENTS", os.path.join(os.path.dirname(ROOT), "kosika-agents"))
RESEARCH = os.path.join(AGENTS, "agents", "research_mode", "main.kos")
RESEARCH_NOTES = os.path.join(HERE, "research_notes")
os.makedirs(RESEARCH_NOTES, exist_ok=True)
RESEARCH_SITES = ["www.bing.com", "en.wikipedia.org", "export.arxiv.org", "news.google.com"]
_kosi_cache = []
MEMORY = os.path.join(ROOT, "front_door_memory")
os.makedirs(MEMORY, exist_ok=True)


def kosika(workflow, payload, program=None, timeout=120):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(payload, f)
        path = f.name
    try:
        env = dict(os.environ, PYTHONPATH=ROOT)
        out = subprocess.run([sys.executable, "-m", "kosika.cli", "run", program or PROGRAM, "--workflow", workflow,
                              "--input", path, "--memory", MEMORY, "--max-function-calls", "1000000"], capture_output=True, text=True, env=env, cwd=ROOT, timeout=timeout)
    finally:
        os.unlink(path)
    for line in out.stdout.splitlines():
        if line.startswith("{"):
            return ast.literal_eval(line)
    return {"error": (out.stderr or out.stdout)[-400:]}


def kosika_args(workflow, payload, program, extra, timeout=120):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(payload, f)
        path = f.name
    try:
        env = dict(os.environ, PYTHONPATH=ROOT)
        out = subprocess.run([sys.executable, "-m", "kosika.cli", "run", program, "--workflow", workflow,
                              "--input", path, "--max-function-calls", "1000000"] + extra,
                             capture_output=True, text=True, env=env, cwd=ROOT, timeout=timeout)
    finally:
        os.unlink(path)
    for line in out.stdout.splitlines():
        if line.startswith("{"):
            return ast.literal_eval(line)
    return {"error": (out.stderr or out.stdout)[-400:]}


def research(text):
    payload = {"msg": {"text": text}}
    if not os.path.exists(RESEARCH):
        return {"error": "research_mode not found at " + RESEARCH}
    ans = kosika_args("main", payload, RESEARCH,
                      ["--memory", RESEARCH_NOTES] + [f for site in RESEARCH_SITES for f in ("--allow-site", site)],
                      timeout=60)
    if "error" in ans:
        ans = kosika_args("main", payload, RESEARCH,
                          ["--memory", RESEARCH_NOTES, "--allow-folder", RESEARCH_NOTES], timeout=60)
    return ans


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
        elif u.path == "/ask":
            text = q.get("q", [""])[0]
            steps = []
            t0 = time.time()
            plan = kosika("front_plan", {"ask": {"text": text}})
            steps.append({"label": "front_plan (front_door.kos): asked the Brain, split the ask, picked tools (" + str(plan.get("why", "")) + ")", "ms": int((time.time() - t0) * 1000), "bars": [0, 0, 0]})
            ans = {"plan": plan, "tool": (plan.get("tools") or ["Research"])[0]}
            for tool in (plan.get("tools") or ["Research"])[:3]:
                if tool == "Designs":
                    t0 = time.time()
                    ans["design"] = kosika("front_design", {"d": {"text": text}}, DESIGNS)
                    steps.append({"label": "front_designs.kos placed every point of the " + str(ans["design"].get("name", "?")) + " pattern", "ms": int((time.time() - t0) * 1000), "graph": "Designs"})
                elif tool == "Code helper":
                    t0 = time.time()
                    ans["code"] = kosika("front_code", {"c": {"text": text}}, CODE)
                    steps.append({"label": "front_code.kos " + ("assembled the " + str(ans["code"].get("name", "?")) + " program (compiles, passes its test)" if ans["code"].get("code") else "has no program for this ask, so it wrote none"), "ms": int((time.time() - t0) * 1000), "graph": "Code helper"})
                elif tool == "Performer":
                    low = text.lower()
                    if any(w in low for w in ("character", "human", "figure", "person", " man", "woman")):
                        t0 = time.time()
                        mod, wf = (ANATOMY, "kosi_anatomy") if any(m in low for m in ("stretch", "yoga", "vinyasa", "asana", "walk", "raise", "reach", "hand", "wave")) else (PERFORMER, "performer")
                        ans["perform"] = kosika(wf, {"ask": {"text": text}}, mod, timeout=300)
                        pf = ans["perform"]
                        if "error" not in pf:
                            who = "front_anatomy.kos assembled the 32-bone body (anatomy3d) and rendered " if mod == ANATOMY else "front_performer.kos choreographed and rendered "
                            steps.append({"label": who + str(len(pf.get("frames", []))) + " frames (motion3d + designs_3d, no model)", "ms": int((time.time() - t0) * 1000), "graph": "Performer"})
                    else:
                        t0 = time.time()
                        ans["dance"] = kosika("kosi_dance", {"d": {"text": text}}, DANCE)
                        steps.append({"label": "front_dance.kos choreographed the cell's own dance: shape order, " + str(ans["dance"].get("beats", "?")) + " beats, golden-ratio fire wave, spin profile", "ms": int((time.time() - t0) * 1000), "graph": "Performer"})
                elif tool == "Capabilities":
                    t0 = time.time()
                    ans["caps"] = kosika("front_caps", {"c": {"text": text}}, CAPS)
                    steps.append({"label": "front_caps.kos read the real capability catalog (" + str(ans["caps"].get("on_count", "?")) + " of " + str(ans["caps"].get("total", "?")) + " connected)", "ms": int((time.time() - t0) * 1000), "graph": "Capabilities"})
                else:
                    t0 = time.time()
                    ans["research"] = research(text)
                    r = ans["research"]
                    if "error" not in r:
                        steps.append({"label": "research_mode read " + str(r.get("read", "")).split(":")[0].lower() + ", judged every claim, saved notes (mode " + str(r.get("mode", "?")) + ")", "ms": int((time.time() - t0) * 1000), "graph": "Research"})
            ans["steps"] = steps
            self.send(json.dumps(ans))
        elif u.path == "/dance":
            self.send(json.dumps(kosika("kosi_dance", {"d": {"text": q.get("q", ["dance"])[0]}}, DANCE)))
        elif u.path == "/perform":
            self.send(json.dumps(kosika("performer", {"ask": {"text": q.get("q", ["dance"])[0]}}, PERFORMER, timeout=180)))
        elif u.path == "/kosika.wasm":
            wf = os.path.join(ROOT, "kosika.wasm")
            if os.path.exists(wf):
                with open(wf, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/wasm")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_error(404)
        elif u.path == "/wasm_exec.js":
            with open(os.path.join(HERE, "wasm_exec.js"), encoding="utf-8") as f:
                self.send(f.read(), "text/javascript")
        elif u.path == "/kosi.json":
            while not _kosi_cache:
                time.sleep(0.5)
            self.send(json.dumps(_kosi_cache[0]))
        elif u.path == "/kosi":
            with open(os.path.join(HERE, "kosi_kosika.html"), encoding="utf-8") as f:
                self.send(f.read(), "text/html")
        else:
            with open(os.path.join(HERE, "front_door.html"), encoding="utf-8") as f:
                self.send(f.read(), "text/html")


if __name__ == "__main__":
    print("Kosika AI front door on http://127.0.0.1:8765  (Ctrl+C to stop)")
    print("Kosika is building Kosi's body for http://127.0.0.1:8765/kosi (about 20 seconds, once)")
    def _build_kosi():
        model = kosika("kosi_model", {"o": {"n": 4}}, KOSI_ORB, timeout=600)
        try:
            forms = kosika("kosi_forms", {"o": {"n": 4}}, KOSI_ORB, timeout=600)
            if isinstance(model, dict) and isinstance(forms, dict):
                model.update(forms)  # dust, beam, shade: Kosika's numbers for the forms
        except Exception:
            pass
        _kosi_cache.append(model)
    threading.Thread(target=_build_kosi, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
