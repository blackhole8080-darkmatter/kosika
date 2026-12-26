"""Build the three offline Tejas HTML examples from this checkout."""
from __future__ import annotations

import argparse
import base64
import gzip
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NATIVE = ROOT / "native"
ENGINE = {"GOTOOLCHAIN": "local", "GOPROXY": "off", "GOSUMDB": "off"}
MORPH = HERE / "morph/tejas_morph.kos"


def read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def run_go(*args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["go", *args], env={**os.environ, **ENGINE, **env}, cwd=NATIVE,
        capture_output=True, text=True, encoding="utf-8", check=True,
    )


def build_engines(work: Path) -> tuple[Path, str, str]:
    options = ("build", "-mod=vendor", "-trimpath", "-buildvcs=false")
    native = work / "kosika-tejas.exe"  # Go emits the current host executable.
    run_go(*options, "-o", str(native), ".")
    overlay = work / "overlay.json"
    overlay.write_text(json.dumps({"Replace": {
        str(NATIVE / "wasm_browser.go"): str(HERE / "wasm_browser.go")
    }}), encoding="utf-8")
    wasm = work / "tejas.wasm"
    run_go(*options, "-overlay", str(overlay), "-o", str(wasm), ".", GOOS="js", GOARCH="wasm")
    goroot = Path(run_go("env", "GOROOT").stdout.strip())
    support = next((p for p in (goroot / "lib/wasm/wasm_exec.js",
                                goroot / "misc/wasm/wasm_exec.js") if p.is_file()), None)
    if support is None:
        raise SystemExit("Could not find wasm_exec.js beside this Go installation.")
    return native, b64(gzip.compress(wasm.read_bytes(), compresslevel=9, mtime=0)), support.read_text(encoding="utf-8")


def model(native: Path, source: Path, workflow: str = "main") -> dict:
    completed = subprocess.run(
        [str(native), "run", str(source), "--workflow", workflow, "--max-function-calls",
         "1000000", "--json", "--trace", str(native.parent / "model-trace.jsonl")],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return json.loads(completed.stdout)


def pack(frames: list, phase_count: int, points: int, width: int, scale: int) -> str:
    if len(frames) != phase_count or any(len(frame) != points for frame in frames):
        raise ValueError("Kosika returned an unexpected phase or particle count")
    buf = bytearray()
    for phase in frames:
        for row in phase:
            if len(row) != width or not all(math.isfinite(v) for v in row):
                raise ValueError("Kosika returned an invalid particle row")
            buf.extend(round(128 + v * scale) for v in row)
    return b64(bytes(buf))


def morph(native: Path) -> dict:
    dust = [frame for name in ("dust", "dust_b", "dust_c", "dust_d")
            for frame in model(native, MORPH, name)["frame"]]
    packed = {"dust": pack(dust, 12, 2400, 7, 69)}
    xyz = [[row[:3] for row in frame] for frame in dust]
    deltas = [math.dist(a, b) for i, phase in enumerate(xyz)
              for a, b in zip(phase, xyz[(i + 1) % len(xyz)])]
    if (max(deltas) >= 0.47 or max(math.hypot(*p) for f in xyz for p in f) >= 1.9
            or sum(d > 0.006 for d in deltas) / len(deltas) <= 0.985):
        raise ValueError("Dust stable-ID continuity failed")
    print(f"Dust continuity: {len(deltas):,} vectors, peak step {max(deltas):.4f}")
    for name in ("liquid", "knot", "crystal"):
        packed[name] = pack(model(native, MORPH, name)["frame"], 5, 2400, 7, 69)
    return packed


def declarations(mapping: dict) -> str:
    return "\n".join("const " + name + " = " + json.dumps(data, ensure_ascii=True).replace("<", "\\u003c") + ";"
                     for name, data in mapping.items())


def page(template: str, css: list[str], js: list[str], data: dict) -> str:
    return (read(template).replace("__CSS__", "\n".join(map(read, css)))
            .replace("__DATA__", declarations(data))
            .replace("__JS__", "\n".join(map(read, js))))


def write(out: Path, name: str, html: str) -> None:
    path = out / name
    path.write_text(html, encoding="utf-8", newline="\n")
    print(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path, help="Directory for the three generated HTML files")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kosika-tejas-") as directory:
        native, wasm, support = build_engines(Path(directory))
        common = {"EXEC": support, "WORKER": read("worker.js")}
        kosi = model(native, HERE / "roster/tejas.kos")
        roster = model(native, HERE / "roster/tejas_roster.kos")
        if len(kosi["body"]) != 8 or len(kosi["sparks"]) != 8 or any(
            len(body) != 2400 or len(sparks) != 211 for body, sparks in zip(kosi["body"], kosi["sparks"])
        ):
            raise ValueError("Kosika returned unexpected Kosi portrait dimensions")
        combined = [body + sparks for body, sparks in zip(kosi["body"], kosi["sparks"])]
        sources = {k: (ROOT / "examples/science" / f"{k}.kos").read_text(encoding="utf-8")
                   for k in ("orbs", "projector")}
        sources["figure"] = read("roster/figure.kos")
        write(out, "Kosika-Maya-Transparent-Roster.html", page(
            "roster/page.html", ["roster/lab.css", "roster/edge.css", "roster/focus.css"],
            ["roster/tejas.js", "roster/lab.js", "roster/edge.js", "roster/focus.js"],
            dict(common, SOURCES=sources, BIN=wasm, TEJAS=pack(combined, 8, 2611, 4, 72),
                 NEXUS_TEJAS=pack(roster["nexus"], 8, 1800, 4, 72),
                 MEDIC_TEJAS=pack(roster["medic"], 8, 1536, 4, 72))))
        write(out, "Kosi-Tejas-Dust-Study.html", page(
            "morph/page.html", ["morph/style.css"], ["morph/mixer.js"], {"FORM_DATA": morph(native)}))
        write(out, "Kosika-Asterion-Tejas-Basin-HD.html", page(
            "basin/index.html", ["basin/pane.css"], ["basin/host.js"],
            dict(common, SOURCE=read("basin/closed_basin_hd.kos"), WASM=wasm)))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as err:
        raise SystemExit(err.stderr or err.stdout or str(err)) from err
