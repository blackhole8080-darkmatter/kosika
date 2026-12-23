"""Validate a brief_drafts SVG and export correctly sized full and phone PNGs.

Requires ImageMagick with librsvg, Fontconfig, and Python fonttools. Run:
    python export_poster.py draft.svg output_directory
"""
import argparse
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from fontTools.ttLib import TTFont

SVG = "{http://www.w3.org/2000/svg}"
ROLES = ["background", "lead", "support", "lettering"]


def validate(svg_path):
    root = ET.parse(svg_path).getroot()
    if root.tag != SVG + "svg" or [g.get("id") for g in root] != ROLES:
        raise ValueError("Expected ordered background, lead, support, lettering groups")
    shot_frame = root.get("data-art-kind") == "shot-frame"
    if any(g.tag != SVG + "g" or (not len(g) and not (shot_frame and g.get("id") == "lettering")) for g in root):
        raise ValueError("Each role must be a non-empty vector group")
    width, height = (int(root.get(x)) for x in ("width", "height"))
    if shot_frame:
        fields = root.get("viewBox", "").split()
        if len(fields) != 4 or not all(re.fullmatch(r"-?[0-9]{1,7}(?:\.[0-9]{1,6})?", s) for s in fields):
            raise ValueError("Shot requires a bounded camera viewport")
        _, _, vw, vh = map(float, fields)
        if not (0 < vw <= width and 0 < vh <= height and abs(vw * height - vh * width) < 0.01):
            raise ValueError("Shot viewport must match the output aspect ratio")
    elif root.get("viewBox") != f"0 0 {width} {height}":
        raise ValueError("Canvas and viewBox disagree")
    if root.get("data-art-kind") == "layered-vector":
        allowed = {SVG + tag for tag in ("g", "path", "rect", "circle", "ellipse", "defs", "linearGradient", "radialGradient", "stop", "clipPath")}
        for node in root.iter():
            if node is root:
                continue
            if node.tag not in allowed or any(name.lower().startswith("on") or "href" in name or ("url(" in value and not re.fullmatch(r"url\(#[\w-]+\)", value)) for name, value in node.attrib.items()):
                raise ValueError("Layered vector art requires local paint geometry")
        return width, height, []
    found = set()
    for node in root[-1]:
        if node.tag != SVG + "text":
            raise ValueError("Lettering must stay editable text")
        text = node.text or ""
        if not text:
            continue
        family = node.get("font-family", "")
        weight = node.get("font-weight", "normal")
        if weight not in {"normal", "bold"} or not family or re.search(r"[:=,]", family):
            raise ValueError(f"Unsupported font request: {family}/{weight}")
        pattern = f"{family}:weight={weight if weight == 'bold' else 'regular'}"
        actual, actual_weight, path = subprocess.check_output(
            ["fc-match", "-f", "%{family}\t%{weight}\t%{file}", pattern], text=True
        ).split("\t", 2)
        if family not in actual.split(",") or (int(actual_weight) >= 180) != (weight == "bold"):
            raise ValueError(f"Font substituted: requested {family} {weight}, got {actual}/{actual_weight}")
        with TTFont(path, fontNumber=0) as font:
            cmap = font.getBestCmap()
            missing = sorted({c for c in text if ord(c) not in cmap})
        if missing:
            raise ValueError(f"Font lacks: {''.join(missing)}")
        found.add(f"{family} {weight}")
    if not found and not shot_frame:
        raise ValueError("No non-empty editable title")
    return width, height, sorted(found)


def export(svg_path, output):
    width, height, fonts = validate(svg_path)
    output.mkdir(exist_ok=True, parents=True)
    source = output / "editable.svg"
    if svg_path.resolve() != source.resolve():
        source.write_bytes(svg_path.read_bytes())
    full, phone = output / "full.png", output / "phone.png"
    # Size both from the same source at decode, rather than enlarging a phone image.
    subprocess.run(["magick", "-background", "none", f"RSVG:{source}", "-strip", str(full)], check=True)
    subprocess.run(["magick", "-background", "none", "-density", str(96 * 320 / width),
                    f"RSVG:{source}", "-resize", f"320x{round(height * 320 / width)}!", "-strip", str(phone)], check=True)
    dims = subprocess.check_output(["magick", "identify", "-format", "%wx%h\n", str(full), str(phone)], text=True).splitlines()
    if dims != [f"{width}x{height}", f"320x{round(height * 320 / width)}"]:
        raise ValueError(f"Unexpected output dimensions: {dims}")
    manifest = {"roles": ROLES, "fonts": fonts, "svg": source.name,
                "full": {"file": full.name, "size": dims[0]},
                "phone": {"file": phone.name, "size": dims[1]}}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(export(args.svg, args.output)))
