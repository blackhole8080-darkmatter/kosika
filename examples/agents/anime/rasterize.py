"""Fill Kosika's projected triangles into PNG frames.

Kosika does the 3D: rig, skin, camera, projection, shading, depth sort and the
opacity each triangle gets from how far away it is. What it cannot do is turn a
triangle into pixels, and nothing on this machine decodes SVG for ffmpeg. So the
frames arrive here as numbers — x, y for each corner, a shade percent, a palette
hue and an opacity percent — and this file only fills them in order, exactly as
the browser player fills the same faces.

Two shapes of sheet are accepted:

    {"width":..,"frames":[[polys...]]}                     motion3d: figures in a void
    {"width":..,"frames":[{"verse":"..","polys":[..],"shadows":[..],"plate":"x.jpg"}]}
                                                           crowd3d: a crowd over a plate

A poly is [x1,y1,x2,y2,x3,y3,shade,hue] or the same with a ninth opacity
percent. A shadow is [cx,cy,rx,ry,opacity]. A plate is a painted image the
figures stand on; it is cropped to the film's size, calmed down so the figures
read against it, and drawn under them.

    python rasterize.py walk.json frames
    python rasterize.py battle.json battle-frames
    ffmpeg -y -framerate 24 -i battle-frames/f%04d.png -c:v libx264 -pix_fmt yuv420p battle.mp4
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance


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


def gradient(width: int, height: int, bg: str) -> Image.Image:
    base = rgb(bg)
    horizon = mix(bg, "#ffffff", 6)
    column = []
    for y in range(height):
        t = y / max(1, height - 1)
        column.append(tuple(int(round(horizon[i] * (1 - t) + base[i] * t)) for i in range(3)))
    # one pixel wide, one row per y: putdata wraps a too-short list, so a
    # (width, 1) canvas paints a horizontal ramp instead of a vertical one
    image = Image.new("RGB", (1, height))
    image.putdata(column)
    return image.resize((width, height))


def sky_image(width: int, height: int, sky: dict, bands: int = 0) -> Image.Image:
    """The sky Kosika chose: a colour at the top, a colour at the horizon, a sun.

    `bands` > 1 turns the gradient into steps, which is how a cel sky is painted.
    """
    top = rgb(sky["top"])
    horizon = rgb(sky["horizon"])
    column = []
    for y in range(height):
        t = (y / max(1, height - 1)) ** 0.82
        if bands > 1:
            t = int(t * bands) / bands
        column.append(tuple(int(round(top[i] * (1 - t) + horizon[i] * t)) for i in range(3)))
    image = Image.new("RGB", (1, height))
    image.putdata(column)
    image = image.resize((width, height))
    glow = sky.get("glow") or []
    if bands > 1 and len(glow) == 4 and float(glow[2]) > 1:
        # a cel sun: a disc with a ring round it, no bloom
        gx, gy, radius, colour = float(glow[0]), float(glow[1]), float(glow[2]), rgb(str(glow[3]))
        draw = ImageDraw.Draw(image)
        r = max(2, int(radius * 0.30))
        draw.ellipse([gx - r, gy - r, gx + r, gy + r], fill=colour)
        ring = max(2, int(radius * 0.46))
        draw.ellipse([gx - ring, gy - ring, gx + ring, gy + ring], outline=colour, width=max(2, width // 420))
        return image
    if len(glow) == 4 and float(glow[2]) > 1:
        gx, gy, radius, colour = float(glow[0]), float(glow[1]), float(glow[2]), rgb(str(glow[3]))
        for scale, strength in ((1.0, 0.55), (0.42, 0.9)):
            r = max(2, int(radius * scale))
            disc = Image.new("RGB", (2 * r, 2 * r), colour)
            # alpha by distance, computed here: a mask built from a radial
            # gradient image keeps a hard square edge, which reads as a box
            mask = Image.new("L", (2 * r, 2 * r))
            mask.putdata([
                int(strength * 255 * max(0.0, 1.0 - ((x - r) ** 2 + (y - r) ** 2) ** 0.5 / r) ** 1.6)
                for y in range(2 * r) for x in range(2 * r)
            ])
            disc.putalpha(mask)
            image.paste(disc, (int(gx - r), int(gy - r)), disc)
    return image


def plate_image(path: str, width: int, height: int) -> Image.Image:
    """The painted background, cropped to the film, held back a stop."""
    image = Image.open(path).convert("RGB")
    scale = max(width / image.width, height / image.height)
    image = image.resize((max(width, int(image.width * scale + 0.5)), max(height, int(image.height * scale + 0.5))), Image.LANCZOS)
    left = (image.width - width) // 2
    top = (image.height - height) // 2
    image = image.crop((left, top, left + width, top + height))
    # the plates are lit for a still; a figure has to read against them
    image = ImageEnhance.Brightness(image).enhance(0.72)
    image = ImageEnhance.Color(image).enhance(0.9)
    return image


# Fallbacks only: the line's colour and width, and a face's four colours, all
# arrive from Kosika in the frame. These are used by an older sheet.
FACE_PAINT = {
    "eye": (10, 12, 18, 246),
    "glint": (246, 249, 255, 240),
    "brow": (7, 8, 13, 246),
    "mouth": (14, 11, 15, 240),
}


def alpha_of(value, default: float = 1.0) -> int:
    if value is None:
        return int(round(default * 255))
    return int(round(max(0.0, min(100.0, float(value))) / 100.0 * 255))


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
    toon_sheet = bool(sheet.get("toon"))
    plates: dict[str, Image.Image] = {}
    for n, frame in enumerate(sheet["frames"]):
        if isinstance(frame, dict):
            polys, shadows, plate = frame["polys"], frame.get("shadows", []), frame.get("plate", "")
            sky, dust, faces = frame.get("sky"), frame.get("dust", []), frame.get("faces", [])
            toon = bool(frame.get("toon", toon_sheet))
            if plate and Path(plate).exists():
                base = plate_image(plate, width, height)
            elif isinstance(sky, dict):
                base = sky_image(width, height, sky, 0)
            else:
                base = gradient(width, height, bg)
        else:
            polys, shadows, plate, dust, faces = frame, [], "", [], []
            toon = toon_sheet
            base = gradient(width, height, bg)
        if toon and isinstance(frame, dict) and isinstance(frame.get("sky"), dict):
            base = sky_image(width, height, frame["sky"], int(frame["sky"].get("bands") or 0))
        image = base.convert("RGBA")
        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for cx, cy, rx, ry, shade in shadows:
            draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(0, 0, 0, alpha_of(shade, 0.5)))
        # ink first, under the fills: Kosika sends the segments where the mesh
        # stops facing the camera, plus the width the eye should see. Half of
        # each stroke is buried under the fill on its own side, so the stroke is
        # doubled here and what survives outside the shape is the line Kosika
        # asked for.
        ink_def = frame.get("ink") if isinstance(frame, dict) else None
        if toon and isinstance(ink_def, dict) and ink_def.get("segs"):
            wpx = max(3, int(round(float(ink_def.get("w") or 3.2) * 2)))
            ink_col = rgb(str(ink_def.get("c") or "#05060a")) + (255,)
            ink = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            pen = ImageDraw.Draw(ink)
            for seg in ink_def["segs"]:
                pen.line([(seg[0], seg[1]), (seg[2], seg[3])], fill=ink_col, width=wpx)
            image = Image.alpha_composite(image, ink)
        for poly in polys:
            x1, y1, x2, y2, x3, y3, shade, hue = poly[:8]
            a = alpha_of(poly[8] if len(poly) > 8 else None)
            colour = hues[int(hue)]
            fill = mix(colour, bg, shade) + (a,)
            # a darker edge on every triangle keeps the planes readable at
            # 320px wide, which is where faces of similar shade would merge —
            # but in a cel film the ink above is the line, and a second one
            # inside every triangle would read as a wireframe
            edge = fill if toon else mix(colour, bg, shade * 0.55) + (int(a * 0.6),)
            draw.polygon([(x1, y1), (x2, y2), (x3, y3)], fill=fill, outline=edge)
        # faces are drawn, not modelled: Kosika sends flat shapes in units of
        # the head's radius, with the head's place on screen and that radius in
        # pixels. The kind decides the colour, the geometry decides the rest.
        # the work view: Kosika sends the posed skeleton as sticks and joints,
        # so what is drawn is the same matrices that moved the body
        rig = frame.get("rig") if isinstance(frame, dict) else None
        if isinstance(rig, dict):
            bone_col = rgb(str(rig.get("c") or "#ffd166")) + (255,)
            joint_r = float(rig.get("j") or 4)
            bone_w = max(1, int(round(float(rig.get("w") or 2.4))))
            for x1, y1, x2, y2 in rig.get("segs", []):
                draw.line([(x1, y1), (x2, y2)], fill=bone_col, width=bone_w)
            for x, y, r in rig.get("joints", []):
                rr = r if r > joint_r * 0.6 else joint_r
                draw.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(12, 14, 20, 235), outline=bone_col, width=max(1, bone_w - 1))

        paint = frame.get("paint") if isinstance(frame, dict) else None
        for face in faces:
            fx, fy, fr = float(face["x"]), float(face["y"]), float(face["r"])
            for shape in face["shapes"]:
                pts = [(fx + px * fr, fy - py * fr) for px, py in shape["p"]]
                named = (paint or {}).get(shape["k"])
                colour = rgb(named) + (244,) if named else FACE_PAINT.get(shape["k"], (10, 12, 18, 240))
                draw.polygon(pts, fill=colour)
        # the air goes last: motes are in front of everything, because Kosika
        # projected them from places between the camera and the far ridge
        for cx, cy, r, shade in dust:
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 208, 154, alpha_of(shade, 0.5)))
        Image.alpha_composite(image, overlay).convert("RGB").save(out / f"f{n:04d}.png")
    print(f"{len(sheet['frames'])} frames at {width}x{height} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
