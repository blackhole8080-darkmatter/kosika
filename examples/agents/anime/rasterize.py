"""Fill Kosika's projected triangles into PNG frames.

Kosika does the 3D: rig, skin, camera, projection, shading and painter order.
What it cannot do is turn a triangle into pixels, and nothing on this machine
decodes SVG for ffmpeg. So the frames arrive here as numbers — x, y for each
corner, a shade percent and a palette hue — and this file only fills them in
order, exactly as the browser player fills the same faces.

    python rasterize.py walk.json frames
    ffmpeg -y -framerate 24 -i frames/f%04d.png -c:v libx264 -pix_fmt yuv420p walk.mp4
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def rgb(colour: str) -> tuple[int, int, int]:
    c = colour.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def mix(hue: str, bg: str, percent: float) -> tuple[int, int, int]:
    """color-mix(in srgb, hue percent%, bg), the same rule the SVG frames use."""
    h = rgb(hue)
    b = rgb(bg)
    n = max(0.0, min(100.0, percent)) / 100.0
    return (
        int(round(h[0] * n + b[0] * (1 - n))),
        int(round(h[1] * n + b[1] * (1 - n))),
        int(round(h[2] * n + b[2] * (1 - n))),
    )


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    sheet = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if "error" in sheet:
        print(f"Kosika refused the film: {sheet['error']}", file=sys.stderr)
        return 1
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    width, height = int(sheet["width"]), int(sheet["height"])
    bg, hues = sheet["bg"], sheet["hues"]
    base = rgb(bg)
    horizon = mix(bg, "#ffffff", 6)
    column = []
    for y in range(height):
        t = y / max(1, height - 1)
        column.append(tuple(int(round(horizon[i] * (1 - t) + base[i] * t)) for i in range(3)))
    for n, frame in enumerate(sheet["frames"]):
        image = Image.new("RGB", (width, 1))
        image.putdata(column)
        image = image.resize((width, height))
        draw = ImageDraw.Draw(image)
        for x1, y1, x2, y2, x3, y3, shade, hue in frame:
            colour = hues[int(hue)]
            fill = mix(colour, bg, shade)
            # a darker edge on every triangle keeps the planes readable at
            # 320px wide, which is where faces of similar shade would merge
            edge = mix(colour, bg, shade * 0.55)
            draw.polygon([(x1, y1), (x2, y2), (x3, y3)], fill=fill, outline=edge)
        image.save(out / f"f{n:04d}.png")
    print(f"{len(sheet['frames'])} frames at {width}x{height} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
