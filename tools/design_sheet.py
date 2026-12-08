"""The Kosika Designs test sheet: render the fixed asks, picture them, score them.

    python tools/design_sheet.py --label before
    python tools/design_sheet.py --label before --no-shots

Standard library only. Each ask in designs/sheets/phase0-seen.json and
designs/sheets/phase1-unseen.json carries its own recipe, so the sheet is
made again from those files alone:

  1. every recipe is run through its workflow (gen_render or fm_render) with
     the Python engine (or --engine native PATH), and the page and SVG kept;
  2. each page is pictured with headless Chrome or Edge, when one is found
     (KOSIKA_CHROME names it), and so are a contact sheet and a blind sheet
     (pieces shuffled, no titles, lettered A to L) for Aryan to rate;
  3. every piece is scored from its SVG by tools/design_scores.py, and the
     scores go to designs/sheets/scores-LABEL.json.

Pictures and pages go to designs/sheets/out/LABEL/ (not kept in git).
designs/sheets/ratings-LABEL.json is written once, empty, for Aryan's 1 to 5
ratings; it is never overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import design_scores  # noqa: E402

SHEETS = ROOT / "designs" / "sheets"
DEFAULT_SHEETS = [SHEETS / "phase0-seen.json", SHEETS / "phase1-unseen.json"]
MAKERS = {
    "gen": ("kosika/std/designs_generative.kos", "gen_render"),
    "fm": ("kosika/std/designs_forms.kos", "fm_render"),
}


def load_asks(files: list[Path]) -> list[dict]:
    asks = []
    for f in files:
        data = json.loads(Path(f).read_text(encoding="utf-8"))
        for a in data["asks"]:
            asks.append({**a, "sheet": Path(f).name})
    return asks


def render(ask: dict, work: Path, engine: str = "python") -> dict:
    """Run one recipe; the workflow's result (page, svg, problems)."""
    module, workflow = MAKERS[ask["maker"]]
    inp = work / f"{ask['id']}.in.json"
    inp.write_text(json.dumps({"r": ask["recipe"]}), encoding="utf-8")
    if engine == "python":
        cmd = [sys.executable, "-m", "kosika.cli", "run", module, "--workflow", workflow, "--input", str(inp), "--json"]
    else:
        cmd = [engine, "run", module, "--workflow", workflow, "--input", str(inp), "--json"]
    env = {**os.environ, "PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")}
    p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
    out = p.stdout
    if "{" not in out:
        raise RuntimeError(f"{ask['id']}: no result\n{p.stdout[:400]}\n{p.stderr[:800]}")
    d, _ = json.JSONDecoder().raw_decode(out[out.index("{"):])
    return d.get("result", d)


def svg_of(page: str) -> str:
    m = re.search(r"<svg\b.*?</svg>", page, flags=re.S)
    if not m:
        raise ValueError("the page has no svg")
    return m.group(0)


def css_of(page: str) -> str:
    return "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", page, flags=re.S))


def palette_of(page: str, ask: dict) -> str:
    m = re.search(r'<html[^>]*data-palette="([^"]+)"', page)
    if m:
        return m.group(1)
    return ask["recipe"].get("palette", "")


def page_text_contrast(css: str, palette: str) -> float | None:
    """The page's heading ink against its ground, from the palette's
    variables or the body rule."""
    vars_ = design_scores.page_vars(css, palette)
    ink = vars_.get("--ink")
    bg = vars_.get("--bg")
    if not (ink and bg):
        for sel, props in design_scores.css_rules(css):
            if sel == "body":
                ink = ink or props.get("color")
                bg = bg or props.get("background")
    a = design_scores.parse_colour(ink or "", vars_)
    b = design_scores.parse_colour(bg or "", vars_)
    if not (a and b):
        return None
    return round(design_scores.contrast(a, b), 2)


def find_chrome() -> str | None:
    named = os.environ.get("KOSIKA_CHROME")
    if named:
        return named
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        got = shutil.which(name)
        if got:
            return got
    for p in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/opt/pw-browsers/chromium/chrome-linux/chrome",
    ):
        if Path(p).exists():
            return p
    return None


def shoot(chrome: str, page: Path, png: Path, size: str = "1000,720", budget: int = 30000) -> bool:
    with tempfile.TemporaryDirectory() as profile:
        cmd = [chrome, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--run-all-compositor-stages-before-draw", f"--user-data-dir={profile}",
               f"--window-size={size}", f"--virtual-time-budget={budget}", f"--screenshot={png}", page.resolve().as_uri()]
        subprocess.run(cmd, capture_output=True, timeout=240)
    return png.exists()


def contact_page(title: str, cells: list[dict], blind: bool) -> str:
    items = []
    for c in cells:
        cap = f"<b>{html.escape(c['letter'])}</b>" if blind else (
            f"<b>{html.escape(c['id'])}</b> {html.escape(c['ask'])}<br><span>score {c['points']}</span>")
        items.append(f"<figure><img src=\"{html.escape(c['img'])}\"><figcaption>{cap}</figcaption></figure>")
    return (
        "<!doctype html><meta charset=utf-8><title>" + html.escape(title) + "</title><style>"
        "body{margin:0;background:#101114;color:#e9e7e1;font:13px system-ui,sans-serif;padding:18px}"
        "h1{font-size:18px;margin:0 0 12px}main{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}"
        "figure{margin:0}img{width:100%;display:block;border-radius:8px;object-fit:cover;aspect-ratio:1000/720}"
        "figcaption{padding:6px 2px;color:#b9b6ad}figcaption b{color:#f5b13d;font-size:15px}span{color:#8f8c85}</style>"
        f"<h1>{html.escape(title)}</h1><main>{''.join(items)}</main>"
    )


def make_sheet(label: str, files: list[Path], engine: str, shots: bool, out_root: Path | None = None) -> dict:
    out = (out_root or SHEETS / "out") / label
    out.mkdir(parents=True, exist_ok=True)
    asks = load_asks(files)
    pieces: dict[str, dict] = {}
    meta: dict[str, dict] = {}
    for ask in asks:
        r = render(ask, out, engine)
        page = r["page"]
        (out / f"{ask['id']}.html").write_text(page, encoding="utf-8")
        svg = svg_of(page)
        (out / f"{ask['id']}.svg").write_text(svg, encoding="utf-8")
        css = css_of(page)
        palette = palette_of(page, ask)
        scores = design_scores.score_svg(svg, css, palette)
        scores["contrast"]["page_text"] = page_text_contrast(css, palette)
        pt = scores["contrast"]["page_text"]
        if pt is not None:
            tm = scores["contrast"]["text_min"]
            scores["contrast"]["text_min"] = pt if tm is None else min(tm, pt)
        pieces[ask["id"]] = scores
        meta[ask["id"]] = {
            "ask": ask["ask"], "sheet": ask["sheet"], "maker": ask["maker"], "recipe": ask["recipe"],
            "problems": r.get("problems", []), "svg_sha256": hashlib.sha256(svg.encode("utf-8")).hexdigest(),
        }
    design_scores.score_sheet(pieces)
    result = {
        "label": label,
        "engine": "python" if engine == "python" else "native",
        "grid": [design_scores.GRID_W, design_scores.GRID_H],
        "repeat_at": design_scores.REPEAT_AT,
        "pieces": {k: {**meta[k], "scores": pieces[k]} for k in pieces},
        "mean_points": round(sum(p["total"]["points"] for p in pieces.values()) / max(1, len(pieces)), 1),
    }
    keep = out_root if out_root else SHEETS
    (keep / f"scores-{label}.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")

    order = list(pieces)
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    shuffled = order[:]
    random.Random(f"kosika-sheet-{label}").shuffle(shuffled)
    key = {letters[i]: pid for i, pid in enumerate(shuffled)}
    (out / "blind-key.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")
    ratings = keep / f"ratings-{label}.json"
    if not ratings.exists():
        ratings.write_text(json.dumps({
            "how": "Open designs/sheets/out/" + label + "/blind.png (or blind.html). Rate each letter 1 (poor) to 5 (great). Leave null if unsure. The key is in out/" + label + "/blind-key.json; do not open it before rating.",
            "ratings": {letters[i]: None for i in range(len(shuffled))},
        }, indent=1) + "\n", encoding="utf-8")

    chrome = find_chrome() if shots else None
    result["pictures"] = bool(chrome)
    if chrome:
        for pid in order:
            shoot(chrome, out / f"{pid}.html", out / f"{pid}.png")
            # the blind picture: the same page with its label, title and
            # caption hidden, so nothing says what was asked
            page = (out / f"{pid}.html").read_text(encoding="utf-8")
            hide = "<style>main>.lab,main>h1,main>.how,main>p{display:none!important}</style>"
            (out / f"{pid}.blind.html").write_text(page.replace("</head>", hide + "</head>", 1), encoding="utf-8")
            shoot(chrome, out / f"{pid}.blind.html", out / f"{pid}.blind.png")
        cells = [{"id": pid, "ask": meta[pid]["ask"], "img": f"{pid}.png", "points": pieces[pid]["total"]["points"], "letter": ""} for pid in order]
        (out / "contact.html").write_text(contact_page(f"Kosika Designs sheet, {label}", cells, False), encoding="utf-8")
        blind = [{"id": pid, "ask": "", "img": f"{pid}.blind.png", "points": 0, "letter": letters[i]} for i, pid in enumerate(shuffled)]
        (out / "blind.html").write_text(contact_page("Rate each piece 1 to 5", blind, True), encoding="utf-8")
        shoot(chrome, out / "contact.html", out / "contact.png", "1600,1100", 4000)
        shoot(chrome, out / "blind.html", out / "blind.png", "1600,1000", 4000)
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--label", default="before")
    ap.add_argument("--sheet", action="append", type=Path, help="an asks file (default: the seen and unseen sheets)")
    ap.add_argument("--engine", default="python", help="python, or the path of a kosika-native executable")
    ap.add_argument("--no-shots", action="store_true", help="render and score only, no pictures")
    ap.add_argument("--out", type=Path, default=None, help="where pages, pictures, scores and ratings go (default: pages and pictures in designs/sheets/out, scores and ratings in designs/sheets)")
    a = ap.parse_args(argv)
    res = make_sheet(a.label, a.sheet or DEFAULT_SHEETS, a.engine, not a.no_shots, a.out)
    for pid, p in res["pieces"].items():
        t = p["scores"]["total"]
        print(f"{pid:14} {t['points']:5}  " + "  ".join(f"{k} {v}" for k, v in t["parts"].items()))
    print(f"mean {res['mean_points']}  pictures {'yes' if res.get('pictures') else 'no (no Chrome or Edge found)'}")
    print(f"scores: {(a.out or SHEETS) / ('scores-' + a.label + '.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
