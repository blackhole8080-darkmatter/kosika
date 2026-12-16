"""Standalone poster export prototype, no Studio account or service required.

Input is JSON: {"premise": "... | Title", "seed": 7}. Prints one JSON result.
Set --engine PATH to use the native CLI instead of `python -m kosika.cli`.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from export_poster import export


HERE = Path(__file__).resolve().parent


def render(request, output, engine=None):
    if not isinstance(request, dict) or not {"premise", "seed"} <= request.keys() or set(request) - {"premise", "seed", "lit", "palette", "hierarchy", "depth", "articulated", "wind", "grain", "setting", "staging"}:
        raise ValueError("Expected premise and seed, with optional lit, palette, hierarchy, depth, articulated, wind, grain, setting and staging")
    premise, seed = request["premise"], request["seed"]
    if not isinstance(premise, str) or not premise.strip() or len(premise) > 2000:
        raise ValueError("Premise must contain 1 to 2000 characters")
    if type(seed) is not int or abs(seed) > 2**31 - 1:
        raise ValueError("Seed must be a signed 32-bit integer")
    palette = request.get("palette", "auto")
    hierarchy = request.get("hierarchy", True)
    if palette not in ("auto", "tide", "ember", "garden") or type(hierarchy) is not bool:
        raise ValueError("Choose a named palette and a boolean hierarchy flag")
    depth = request.get("depth", True)
    if type(depth) is not bool:
        raise ValueError("Depth must be a boolean")
    articulated, wind = request.get("articulated", False), request.get("wind", .45)
    if type(articulated) is not bool or type(wind) not in (int,float) or not -1 <= wind <= 1:
        raise ValueError("Articulated must be boolean and wind from -1 to 1")
    staging = request.get("staging", False)
    if type(staging) is not bool:
        raise ValueError("Staging must be a boolean")
    setting = request.get("setting", "auto")
    if setting not in ("auto", "coast", "station", "forest"):
        raise ValueError("Choose auto, coast, station or forest")
    grain = request.get("grain", 0)
    if type(grain) not in (int, float) or not 0 <= grain <= 1:
        raise ValueError("Grain must be from 0 to 1")
    lit = request.get("lit", True)
    if type(lit) is not bool:
        raise ValueError("lit must be a boolean")
    cli = [str(engine)] if engine else [sys.executable, "-m", "kosika.cli"]
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        path = temp / "brief.json"
        path.write_text(json.dumps({"a": {**request, "articulated": articulated, "wind": wind, "grain": grain, "setting": setting, "staging": staging, "lit": lit, "palette": palette, "hierarchy": hierarchy, "depth": depth}}), encoding="utf-8")
        raw = subprocess.check_output([*cli, "run", str(HERE / "brief_drafts.kos"),
            "--workflow", "brief_drafts", "--input", str(path), "--json"],
            text=True, encoding="utf-8", cwd=temp, timeout=30,
            env={**os.environ, "PYTHONPATH": str(HERE.parent.parent) + os.pathsep + os.environ.get("PYTHONPATH", "")})
        result = json.loads(raw)
        response = {"schema": "poster-canvas/0.1", "brief": result["brief"],
                    "seed": seed, "lit": lit, "palette": result["palette"], "hierarchy": hierarchy,
                    "contrast": {k: round(result[k+"Contrast"], 2) for k in ("title", "lead", "support")},
                    "selected": result["selected"],
                    "audit": [{"name": d["name"], "score": d["score"], "reason": d["reason"]}
                              for d in result["audit"]]}
        if not result["brief"]["ready"]:
            return {**response, "status": "needs_input", "files": None}
        path = temp / "winner.svg"
        path.write_text(result["svg"], encoding="utf-8")
        return {**response, "status": "rendered", "files": export(path, output)}


def render_lighting(request, output, engine=None):
    """Run the shared surface demo through the same export pipeline."""
    keys = {"scene", "azimuth", "elevation", "key", "fill", "rim", "bounce", "lit"}
    if not isinstance(request, dict) or set(request) != keys:
        raise ValueError("Lighting needs scene, angle, elevation, key, fill, rim, bounce and flat/lit")
    if request["scene"] not in ("tide", "reliquary") or type(request["lit"]) is not bool:
        raise ValueError("Unknown lighting sample or preview mode")
    for field, lo, hi in [("azimuth", 0, 360), ("elevation", 0, 90),
                          *[(k, 0, 1) for k in ("key", "fill", "rim", "bounce")]]:
        v = request[field]
        if type(v) not in (int, float) or not lo <= v <= hi:
            raise ValueError(f"{field} must be {lo} to {hi}")
    cli = [str(engine)] if engine else [sys.executable, "-m", "kosika.cli"]
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        source = temp / "light.json"
        source.write_text(json.dumps({"a": request}), encoding="utf-8")
        raw = subprocess.check_output([*cli, "run", str(HERE / "surface_canvas.kos"),
            "--workflow", "surface_canvas", "--input", str(source), "--json"],
            text=True, encoding="utf-8", cwd=temp, timeout=30,
            env={**os.environ, "PYTHONPATH": str(HERE.parent.parent) + os.pathsep + os.environ.get("PYTHONPATH", "")})
        result = json.loads(raw)
        page = temp / "surface.svg"
        page.write_text(result["svg"], encoding="utf-8")
        return {"status": "rendered", "schema": "lighting-canvas/0.1", "title": result["title"],
                "detail": result["detail"], "near": result["near"], "far": result["far"],
                "files": export(page, output)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--engine", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.request.read_text(encoding="utf-8"))
    print(json.dumps(render(payload, args.output, args.engine.resolve() if args.engine else None)))
