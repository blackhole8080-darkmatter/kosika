"""Chalkboard fidelity: does the line style keep what a diagram says?

Phase C0 of the chalkboard plan. Measures only; it changes no drawing.

For every structure in designs/sheets/chalk-smoke.json (the 14 smoke
structures) and designs/sheets/chalk-unseen.json (6 frozen unseen ones) it
draws the chalkboard (line) form the way Designs draws it today
(tools/chalk-line.kos) and checks four things in the SVG:

  words  every part label and note, link label, sentence, aspect and mark
         label is written somewhere, and every link is drawn as an arrow
         from its part's box to the other part's box
  apart  no two part boxes overlap, no words sit on other words or under
         a box, and no arrow runs through a box it does not join (each
         clash counts against the number of things drawn)
  frame  nothing is drawn outside the picture, and every part's words fit
         inside its box (estimated width: 0.56 x font size a letter)
  form   the drawn form is the asked shape: flow as flow, cycle as a loop,
         tree as a tree. The line style has only those three forms today, so
         every other shape fails this check by design; that is the gap.

Each check is a share from 0 to 1; fidelity is their mean times 100. A
structure passes only when all four are whole.

    py -3.12 tools/chalk-fidelity.py --label before
    py -3.12 tools/chalk-fidelity.py --label before --no-shots

Writes designs/sheets/chalk-LABEL.json (never overwritten) and pictures to
designs/sheets/out/chalk-LABEL/ (both forms side by side, contact sheet).
Standard library only. --engine go checks with kosika-native instead.
"""

from __future__ import annotations

import argparse
import html
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEETS = ROOT / "designs" / "sheets"
FILES = [SHEETS / "chalk-smoke.json", SHEETS / "chalk-unseen.json"]
LINE_KOS = ROOT / "tools" / "chalk-line.kos"
DRAW_KOS = ROOT / "kosika" / "std" / "designs_draw.kos"
# The one asked shape each line form stands for. Anything else is drawn in
# a form that is not what was asked.
FORM_OF = {"flow": "flow", "cycle": "loop", "tree": "tree", "layers": "layers",
           "timeline": "timeline", "sequence": "sequence", "compare": "compare",
           "hub": "hub", "orbit": "orbit", "nested": "nested", "containers": "containers"}
# Forms whose geometry is checked in the SVG too, not only by the name the
# drawing gives itself (phase C2). flow, loop and tree are judged by name.
GEOMETRY = {"layers", "timeline", "sequence", "compare", "hub", "orbit", "nested", "containers"}
INSIDE = {"nested", "containers"}  # forms where a box may sit inside the box it belongs to
ALIGN = 4  # px: how far two things may be apart and still count as lined up
LETTER = 0.56  # average sans letter width, in font sizes
EDGE_NEAR = 14  # px: how close an arrow end must be to its box


def _sheet_module():
    spec = importlib.util.spec_from_file_location("design_sheet", ROOT / "tools" / "design-sheet.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def load(files: list[Path]) -> list[dict]:
    asks: list[dict] = []
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        for a in data["asks"]:
            asks.append({**a, "set": "unseen" if "unseen" in f.name else "smoke"})
    return asks


def full(structure: dict) -> dict:
    """Record defaults are not filled from JSON input, so fill them here."""
    return {"marks": [], "looks": [], "aspects": [], **structure,
            "parts": [{"parent": "", **p} for p in structure["parts"]]}


def run_kos(module: Path, workflow: str, given: dict, engine: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="kosika-chalk-") as work:
        inp = Path(work) / "in.json"
        inp.write_text(json.dumps(given), encoding="utf-8")
        head = [sys.executable, "-m", "kosika.cli"] if engine == "python" else [engine]
        env = {**os.environ, "PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")}
        p = subprocess.run(head + ["run", str(module), "--workflow", workflow, "--input", str(inp), "--json"],
                           cwd=work, env=env, capture_output=True, text=True, encoding="utf-8")
    out = p.stdout
    if "{" not in out:
        raise RuntimeError(f"{module.name} {workflow}: no result\n{out[:400]}\n{p.stderr[:800]}")
    d, _ = json.JSONDecoder().raw_decode(out[out.index("{"):])
    return d.get("result", d)


def line_of(structure: dict, engine: str = "python") -> dict:
    return run_kos(LINE_KOS, "line", {"c": {"structure": full(structure)}}, engine)


def lines_of(structures: list[dict], engine: str = "python") -> list[dict]:
    """Every structure drawn in one run of the engine."""
    got = run_kos(LINE_KOS, "lines", {"m": {"structures": [full(s) for s in structures]}}, engine)
    return got["outs"]


def colour_page(ask: dict, engine: str = "python") -> str:
    request = {"ask": "draw a " + ask["structure"]["shape"], "structure": full(ask["structure"]),
               "picture": {k: "" for k in ("title", "author", "license", "license_url", "page_url", "image")},
               "palette": "dark_matter", "photos": [], "backdrop": ""}
    return run_kos(DRAW_KOS, "draw", {"r": request}, engine).get("page", "")


# ---------------------------------------------------------------- reading the SVG

_ATTR = re.compile(r'([\w:-]+)="([^"]*)"')


def attrs(tag: str) -> dict[str, str]:
    return dict(_ATTR.findall(tag))


def num(v: str | None, d: float = 0.0) -> float:
    try:
        return float(v) if v is not None else d
    except ValueError:
        return d


def view_box(svg: str) -> tuple[float, float]:
    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    return (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)


def texts(svg: str) -> list[dict]:
    out = []
    for m in re.finditer(r"<text([^>]*)>(.*?)</text>", svg, re.S):
        a = attrs(m.group(1))
        words = html.unescape(re.sub(r"<[^>]+>", "", m.group(2)))
        out.append({"x": num(a.get("x")), "y": num(a.get("y")), "size": num(a.get("font-size"), 16),
                    "anchor": a.get("text-anchor", "start"), "words": words})
    return out


def boxes(svg: str) -> dict[str, dict]:
    """Each part's box, by its id: the first rect inside its <g data-node>."""
    out = {}
    for m in re.finditer(r'<g data-node="([^"]*)"[^>]*>(.*?)</g>', svg, re.S):
        r = re.search(r"<rect([^>]*)/?>", m.group(2))
        if not r:
            continue
        a = attrs(r.group(1))
        out[html.unescape(m.group(1))] = {"x": num(a.get("x")), "y": num(a.get("y")), "w": num(a.get("width")),
                                          "h": num(a.get("height")), "texts": texts(m.group(2))}
    return out


def arrows(svg: str) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Start and end of every drawn line or path that ends in an arrow head."""
    out = []
    for m in re.finditer(r"<(line|path)([^>]*)/?>", svg):
        a = attrs(m.group(2))
        if "marker-end" not in a:
            continue
        if m.group(1) == "line":
            out.append(((num(a.get("x1")), num(a.get("y1"))), (num(a.get("x2")), num(a.get("y2")))))
        else:
            pts = path_points(a.get("d", ""))
            if len(pts) >= 2:
                out.append((pts[0], pts[-1]))
    return out


def path_points(d: str) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    x = y = 0.0
    for cmd, args in re.findall(r"([MLHVCQSTAZmlhvcqstaz])([^MLHVCQSTAZmlhvcqstaz]*)", d):
        n = [float(v) for v in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", args)]
        if cmd in "ML" and len(n) >= 2:
            x, y = n[-2], n[-1]
        elif cmd == "H" and n:
            x = n[-1]
        elif cmd == "V" and n:
            y = n[-1]
        elif cmd in "CQST" and len(n) >= 2:
            x, y = n[-2], n[-1]
        elif cmd == "A" and len(n) >= 7:
            x, y = n[5], n[6]
        else:
            continue
        pts.append((x, y))
    return pts


def rules(svg: str) -> list[dict]:
    """Every straight <line>: its ends, whether it is dashed, whether it has an arrow head."""
    out = []
    for m in re.finditer(r"<line([^>]*)/?>", svg):
        a = attrs(m.group(1))
        out.append({"x1": num(a.get("x1")), "y1": num(a.get("y1")), "x2": num(a.get("x2")), "y2": num(a.get("y2")),
                    "dashed": "stroke-dasharray" in a, "arrow": "marker-end" in a})
    return out


def rings(svg: str) -> list[dict]:
    """Every ellipse or circle at least 40 px across: centre and radii."""
    out = []
    for m in re.finditer(r"<(circle|ellipse)([^>]*)/?>", svg):
        a = attrs(m.group(2))
        rx = num(a.get("r")) if m.group(1) == "circle" else num(a.get("rx"))
        ry = num(a.get("r")) if m.group(1) == "circle" else num(a.get("ry"))
        if rx >= 20:
            out.append({"cx": num(a.get("cx")), "cy": num(a.get("cy")), "rx": rx, "ry": ry})
    return out


def holder(s: dict, pid: str) -> str:
    """The part a part sits inside, in a nested form: its parent, or, when
    no part has a parent, the part before it (each inside the one before)."""
    parts = s["parts"]
    if any(p.get("parent") for p in parts):
        return next((p.get("parent", "") for p in parts if p["id"] == pid), "")
    ids = [p["id"] for p in parts]
    i = ids.index(pid)
    return ids[i - 1] if i > 0 else ""


def holders(s: dict, pid: str) -> list[str]:
    """Every part a part sits inside, nearest first."""
    out: list[str] = []
    h = holder(s, pid)
    while h and h not in out:
        out.append(h)
        h = holder(s, h)
    return out


def inside(a: dict, b: dict, margin: float = 4) -> bool:
    return a["x"] >= b["x"] + margin and a["y"] >= b["y"] + margin and a["x"] + a["w"] <= b["x"] + b["w"] - margin \
        and a["y"] + a["h"] <= b["y"] + b["h"] - margin


def joined(a: dict, b: dict, svg: str) -> bool:
    """Whether any drawn line or path runs from box a to box b, either way."""
    ends = [((r["x1"], r["y1"]), (r["x2"], r["y2"])) for r in rules(svg)]
    for m in re.finditer(r"<path([^>]*)/?>", svg):
        pts = path_points(attrs(m.group(1)).get("d", ""))
        if len(pts) >= 2:
            ends.append((pts[0], pts[-1]))
    return any((near_box(p, a) and near_box(q, b)) or (near_box(p, b) and near_box(q, a)) for p, q in ends)


def centre(b: dict) -> tuple[float, float]:
    return b["x"] + b["w"] / 2, b["y"] + b["h"] / 2


def lifeline(b: dict, lines: list[dict]) -> dict | None:
    """The dashed vertical line running down from under a box's centre."""
    cx = centre(b)[0]
    for r in lines:
        if r["dashed"] and abs(r["x1"] - r["x2"]) < 0.5 and abs(r["x1"] - cx) <= ALIGN \
                and min(r["y1"], r["y2"]) >= b["y"] + b["h"] - ALIGN:
            return r
    return None


def joins(p: tuple[float, float], q: tuple[float, float], a: dict, b: dict, form: str) -> bool:
    """Whether an arrow from p to q joins box a to box b. In a sequence a
    message joins two parts through their lifelines: it runs level, below
    both boxes, from one box's centre line to the other's."""
    if form != "sequence":
        return near_box(p, a) and near_box(q, b)
    under = p[1] > a["y"] + a["h"] and q[1] > b["y"] + b["h"]
    level = abs(p[1] - q[1]) <= ALIGN or a is b
    return under and level and abs(p[0] - centre(a)[0]) <= EDGE_NEAR and abs(q[0] - centre(b)[0]) <= EDGE_NEAR


def form_problems(s: dict, svg: str, form: str) -> list[str]:
    """What the drawing's geometry gets wrong for the form it says it is.
    Only the C2 forms are measured; the others are taken at their word."""
    if form not in GEOMETRY:
        return []
    bx = boxes(svg)
    parts = [p for p in s["parts"] if p["id"] in bx]
    out: list[str] = []
    if len(parts) < len(s["parts"]):
        out.append("a part has no box")
    if form == "layers":
        bs = [bx[p["id"]] for p in parts]
        for a, b in zip(bs, bs[1:]):
            if b["y"] < a["y"] + a["h"]:
                out.append("layers are not stacked top to bottom in order")
                break
        if bs and (max(b["x"] for b in bs) - min(b["x"] for b in bs) > ALIGN or max(b["w"] for b in bs) - min(b["w"] for b in bs) > ALIGN):
            out.append("layers are not the same width, one above the other")
    elif form == "timeline":
        bs = [bx[p["id"]] for p in parts]
        xs = [centre(b)[0] for b in bs]
        if any(b <= a for a, b in zip(xs, xs[1:])):
            out.append("the parts are not in order left to right")
        axis = [r for r in rules(svg) if abs(r["y1"] - r["y2"]) < 0.5 and xs
                and min(r["x1"], r["x2"]) <= min(xs) and max(r["x1"], r["x2"]) >= max(xs)]
        if not axis:
            out.append("no time axis runs under every part")
        written = texts(svg)
        for p, x in zip(parts, xs):
            if p.get("note") and not any(t["words"] == p["note"] and abs(t["x"] - x) <= EDGE_NEAR for t in written):
                out.append(f"the time '{p['note']}' is not at its part")
    elif form == "sequence":
        lines = rules(svg)
        heads = [bx[p["id"]] for p in parts]
        if any(abs(b["y"] - heads[0]["y"]) > ALIGN for b in heads):
            out.append("the parts are not in one row")
        if any(lifeline(b, lines) is None for b in heads):
            out.append("a part has no lifeline")
        ys = []
        for l in s["links"]:
            a, b = bx.get(l["from"]), bx.get(l["to"])
            hit = [p for p, q in arrows(svg) if a and b and joins(p, q, a, b, "sequence")]
            ys.append(min(p[1] for p in hit) if hit else None)
        got = [y for y in ys if y is not None]
        if any(b <= a for a, b in zip(got, got[1:])):
            out.append("the messages are not in order top to bottom")
    elif form == "compare":
        tops = [p for p in parts if not p.get("parent")]
        if len(tops) < 2 or any(abs(bx[p["id"]]["y"] - bx[tops[0]["id"]]["y"]) > ALIGN for p in tops):
            out.append("the things compared are not side by side")
        rows: dict[int, list[float]] = {}
        for t in tops:
            kids = [p for p in parts if p.get("parent") == t["id"]]
            tc = centre(bx[t["id"]])
            for i, k in enumerate(kids):
                c = centre(bx[k["id"]])
                if abs(c[0] - tc[0]) > ALIGN or c[1] <= tc[1]:
                    out.append(f"{k['id']} is not under {t['id']}")
                rows.setdefault(i, []).append(c[1])
        if any(max(v) - min(v) > ALIGN for v in rows.values()):
            out.append("a row is not level across the columns")
        written = texts(svg)
        left = min((bx[p["id"]]["x"] for p in parts), default=0)
        for i, a in enumerate(s.get("aspects", [])):
            row = rows.get(i)
            if row and not any(t["words"] == a and abs(t["y"] - row[0]) <= 12 and text_span(t)[1] <= left for t in written):
                out.append(f"the aspect '{a}' is not at the left of its row")
    elif form == "hub":
        degree = {p["id"]: sum(1 for l in s["links"] if p["id"] in (l["from"], l["to"])) for p in parts}
        hub = max(parts, key=lambda p: degree[p["id"]])["id"] if parts else ""
        hc = centre(bx[hub]) if hub else (0, 0)
        outer = [p for p in parts if p["id"] != hub]
        dist = [((centre(bx[p["id"]])[0] - hc[0]) ** 2 + (centre(bx[p["id"]])[1] - hc[1]) ** 2) ** 0.5 for p in outer]
        # round the centre on a circle or an oval: none inside the hub's own
        # box, and the farthest no more than 2.2 times as far as the nearest
        if dist and (any(near_box(centre(bx[p["id"]]), bx[hub], 0) for p in outer) or max(dist) > 2.2 * min(dist)):
            out.append("the parts are not around the centre")
        if len(outer) >= 3:

            angles = sorted(math.degrees(math.atan2(centre(bx[p["id"]])[1] - hc[1], centre(bx[p["id"]])[0] - hc[0])) % 360 for p in outer)
            gaps = [b - a for a, b in zip(angles, angles[1:])] + [angles[0] + 360 - angles[-1]]
            if max(gaps) > 180:
                out.append("the parts are all on one side of the centre")
        for p in outer:
            if not joined(bx[hub], bx[p["id"]], svg):
                out.append(f"no spoke joins {p['id']} to the centre")
    elif form == "orbit":
        tops = [p for p in parts if not p.get("parent")]
        sun = tops[0]["id"] if tops else ""
        sc = centre(bx[sun]) if sun else (0, 0)
        around = [r for r in rings(svg) if abs(r["cx"] - sc[0]) <= ALIGN and abs(r["cy"] - sc[1]) <= ALIGN]
        radii = []
        for p in parts:
            if p["id"] == sun:
                continue
            c = centre(bx[p["id"]])
            on = [r for r in around if abs(((c[0] - r["cx"]) / r["rx"]) ** 2 + ((c[1] - r["cy"]) / r["ry"]) ** 2 - 1) <= 0.1]
            if not on:
                out.append(f"{p['id']} is not on a ring round {sun}")
            else:
                radii.append(on[0]["rx"])
        if any(b <= a for a, b in zip(radii, radii[1:])):
            out.append("the rings do not grow outwards in order")
    elif form in INSIDE:
        for p in parts:
            h = holder(s, p["id"])
            if h and h in bx and not inside(bx[p["id"]], bx[h]):
                out.append(f"{p['id']} is not inside {h}")
    return out


def near_box(p: tuple[float, float], b: dict, gap: float = EDGE_NEAR) -> bool:
    return b["x"] - gap <= p[0] <= b["x"] + b["w"] + gap and b["y"] - gap <= p[1] <= b["y"] + b["h"] + gap


def crosses(p: tuple[float, float], q: tuple[float, float], b: dict) -> bool:
    """Whether the straight segment p-q passes through box b (sampled)."""
    for k in range(1, 40):
        x = p[0] + (q[0] - p[0]) * k / 40
        y = p[1] + (q[1] - p[1]) * k / 40
        if b["x"] + 2 < x < b["x"] + b["w"] - 2 and b["y"] + 2 < y < b["y"] + b["h"] - 2:
            return True
    return False


def text_span(t: dict) -> tuple[float, float]:
    w = len(t["words"]) * t["size"] * LETTER
    if t["anchor"] == "middle":
        return t["x"] - w / 2, t["x"] + w / 2
    if t["anchor"] == "end":
        return t["x"] - w, t["x"]
    return t["x"], t["x"] + w


# ---------------------------------------------------------------- the four checks

def wanted_words(s: dict) -> list[tuple[str, str]]:
    want: list[tuple[str, str]] = []
    for p in s["parts"]:
        want.append(("label", p["label"]))
        if p.get("note"):
            want.append(("note", p["note"]))
    want += [("link label", l["label"]) for l in s["links"] if l.get("label")]
    want += [("sentence", st["text"]) for st in s["steps"]]
    want += [("aspect", a) for a in s.get("aspects", [])]
    want += [("mark", m["label"]) for m in s.get("marks", []) if m.get("label")]
    return want


def check(s: dict, svg: str, drawn_as: str) -> dict:
    written = [t["words"] for t in texts(svg)]
    bx = boxes(svg)
    heads = arrows(svg)
    missing: list[str] = []
    found = 0
    want = wanted_words(s)
    for kind, words in want:
        if any(words == w or words in w for w in written):
            found += 1
        else:
            missing.append(f"{kind} '{words}'")
    links_drawn = 0
    for l in s["links"]:
        a, b = bx.get(l["from"]), bx.get(l["to"])
        if a and b and any(joins(p, q, a, b, drawn_as) for p, q in heads):
            links_drawn += 1
        else:
            missing.append(f"link {l['from']} -> {l['to']}")
    total = len(want) + len(s["links"])
    words_score = (found + links_drawn) / total if total else 1.0

    ids = list(bx)
    pairs = overlaps = 0
    overlapping = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = bx[ids[i]], bx[ids[j]]
            pairs += 1
            # in a nested form a box sits inside the one it belongs to
            if drawn_as in INSIDE and ((ids[j] in holders(s, ids[i]) and inside(a, b)) or (ids[i] in holders(s, ids[j]) and inside(b, a))):
                continue
            if a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]:
                overlaps += 1
                overlapping.append(f"{ids[i]} and {ids[j]}")
    # Words written over other words (two link labels on one line, a label
    # over a box's words), and arrows that run through a box that is not
    # one of their ends, count against keeping things apart too.
    spans = [(t, *text_span(t)) for t in texts(svg) if t["words"].strip()]
    for i in range(len(spans)):
        for j in range(i + 1, len(spans)):
            (a, al, ah), (b, bl, bh) = spans[i], spans[j]
            pairs += 1
            if al < bh and bl < ah and abs(a["y"] - b["y"]) < 0.8 * max(a["size"], b["size"]):
                overlaps += 1
                overlapping.append(f"'{a['words']}' over '{b['words']}'")
    for t in texts(svg):
        if not t["words"].strip() or any(t["words"] == u["words"] and t["x"] == u["x"] and t["y"] == u["y"]
                                         for b in bx.values() for u in b["texts"]):
            continue
        lo, hi = text_span(t)
        for key, b in bx.items():
            pairs += 1
            if lo < b["x"] + b["w"] and b["x"] < hi and b["y"] < t["y"] < b["y"] + b["h"] + 0.7 * t["size"]:
                overlaps += 1
                overlapping.append(f"'{t['words']}' is under box {key}")
    for p, q in heads:
        for key, b in bx.items():
            if near_box(p, b, 2) or near_box(q, b, 2):
                continue
            pairs += 1
            if crosses(p, q, b):
                overlaps += 1
                overlapping.append(f"an arrow runs through {key}")
    # Shared over the things drawn, not over every pair: one hidden label
    # in a picture of twelve things is a twelfth wrong, not a hundredth.
    drawn_things = len(bx) + len(spans)
    apart_score = max(0.0, 1 - overlaps / drawn_things) if drawn_things else 1.0

    w, h = view_box(svg)
    things = 0
    outside: list[str] = []
    for key, b in bx.items():
        things += 1
        if b["x"] < 0 or b["y"] < 0 or b["x"] + b["w"] > w or b["y"] + b["h"] > h:
            outside.append(f"box {key} leaves the picture")
        for t in b["texts"]:
            things += 1
            lo, hi = text_span(t)
            if lo < b["x"] + 4 or hi > b["x"] + b["w"] - 4:
                outside.append(f"'{t['words']}' is wider than its box")
    for t in texts(svg):
        things += 1
        lo, hi = text_span(t)
        if lo < 0 or hi > w or t["y"] > h:
            outside.append(f"'{t['words']}' leaves the picture")
    frame_score = 1 - len(outside) / things if things else 1.0

    asked = s["shape"]
    shape_wrong = form_problems(s, svg, drawn_as)
    form_ok = FORM_OF.get(asked) == drawn_as and not shape_wrong
    form_score = 1.0 if form_ok else 0.0

    scores = {"words": round(words_score, 3), "apart": round(apart_score, 3), "frame": round(max(frame_score, 0.0), 3), "form": form_score}
    return {
        "scores": scores,
        "fidelity": round(100 * sum(scores.values()) / 4, 1),
        "passes": all(v == 1 for v in scores.values()),
        "asked": asked,
        "drawn_as": drawn_as,
        "missing": missing,
        "overlapping": overlapping,
        "outside": outside,
        "shape_wrong": shape_wrong,
        "boxes": len(bx),
    }


# ---------------------------------------------------------------- the sheet

def contact(title: str, rows: list[dict]) -> str:
    cells = []
    for r in rows:
        cap = (f"<b>{html.escape(r['id'])}</b> asked {html.escape(r['asked'])}, drawn as {html.escape(r['drawn_as'])}"
               f" &middot; fidelity {r['fidelity']}")
        cells.append(f"<figure><div><img src=\"{html.escape(r['colour_img'])}\"><img src=\"{html.escape(r['line_img'])}\"></div>"
                     f"<figcaption>{cap}</figcaption></figure>")
    return ("<!doctype html><meta charset=utf-8><title>" + html.escape(title) + "</title><style>"
            "body{margin:0;background:#101114;color:#e9e7e1;font:13px system-ui,sans-serif;padding:18px}"
            "h1{font-size:18px;margin:0 0 4px}p{margin:0 0 14px;color:#8f8c85}"
            "main{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}figure{margin:0}"
            "figure div{display:grid;grid-template-columns:1fr 1fr;gap:6px}"
            "img{width:100%;display:block;border-radius:6px;object-fit:cover;aspect-ratio:1000/900;background:#000}"
            "figcaption{padding:6px 2px;color:#b9b6ad}figcaption b{color:#f5b13d}</style>"
            f"<h1>{html.escape(title)}</h1><p>Left: the colour drawing. Right: the chalkboard line drawing.</p>"
            f"<main>{''.join(cells)}</main>")


def measure(label: str, files: list[Path], engine: str, shots: bool, out_root: Path | None = None) -> dict:
    asks = load(files)
    out = (out_root or SHEETS / "out") / f"chalk-{label}"
    out.mkdir(parents=True, exist_ok=True)
    sheet = _sheet_module() if shots else None
    chrome = sheet.find_chrome() if sheet else None
    rows = []
    for ask, drawn in zip(asks, lines_of([a["structure"] for a in asks], engine)):
        got = check(ask["structure"], drawn["line"], drawn["drawn_as"])
        row = {"id": ask["id"], "set": ask["set"], **got, "problems": drawn.get("problems", []),
               "rule": drawn.get("rule", [])}
        (out / f"{ask['id']}.line.html").write_text(
            "<!doctype html><meta charset=utf-8><style>html,body{margin:0;background:#07080c}"
            "svg{display:block;width:100%;height:auto}</style>" + drawn["line"], encoding="utf-8")
        if chrome:
            (out / f"{ask['id']}.colour.html").write_text(colour_page(ask, engine), encoding="utf-8")
            for form in ("line", "colour"):
                # tall enough for a deep tree and its sentences
                sheet.shoot(chrome, out / f"{ask['id']}.{form}.html", out / f"{ask['id']}.{form}.png", size="1000,900")
        row["line_img"] = f"{ask['id']}.line.png"
        row["colour_img"] = f"{ask['id']}.colour.png"
        rows.append(row)
    if chrome:
        (out / "sheet.html").write_text(contact(f"Chalkboard fidelity, {label}", rows), encoding="utf-8")
        sheet.shoot(chrome, out / "sheet.html", out / "sheet.png", size="1400,4200")
    summary = {}
    for part in ("smoke", "unseen", "all"):
        chosen = [r for r in rows if part == "all" or r["set"] == part]
        if chosen:
            summary[part] = {"structures": len(chosen), "mean_fidelity": round(sum(r["fidelity"] for r in chosen) / len(chosen), 1),
                             "pass": sum(1 for r in chosen if r["passes"]),
                             **{k: round(sum(r["scores"][k] for r in chosen) / len(chosen), 3) for k in ("words", "apart", "frame", "form")}}
    result = {"label": label, "engine": "python" if engine == "python" else "go", "summary": summary,
              "structures": [{k: v for k, v in r.items() if not k.endswith("_img")} for r in rows]}
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Chalkboard fidelity sheet (measures only).")
    ap.add_argument("--label", required=True)
    ap.add_argument("--engine", default="python", help="python, or the path of kosika-native")
    ap.add_argument("--no-shots", action="store_true")
    ap.add_argument("--out", type=Path, default=None, help="folder for the json and pictures (default designs/sheets)")
    a = ap.parse_args(argv)
    keep = (a.out or SHEETS) / f"chalk-{a.label}.json"
    if keep.exists():
        print(f"{keep} exists; pick a new label (results are never overwritten).")
        return 2
    result = measure(a.label, FILES, a.engine, not a.no_shots, a.out / "out" if a.out else None)
    keep.parent.mkdir(parents=True, exist_ok=True)
    keep.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for part, s in result["summary"].items():
        print(f"{part}: fidelity {s['mean_fidelity']} / 100, {s['pass']} of {s['structures']} pass "
              f"(words {s['words']}, apart {s['apart']}, frame {s['frame']}, form {s['form']})")
    for r in result["structures"]:
        print(f"  {r['id']:<16} {r['fidelity']:>5}  asked {r['asked']:<10} drawn {r['drawn_as']:<8} "
              f"words {r['scores']['words']} apart {r['scores']['apart']} frame {r['scores']['frame']} form {r['scores']['form']:.0f}")
    print(f"wrote {keep}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
