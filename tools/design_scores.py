"""Automatic scores for a Kosika Designs piece, read from its SVG.

Standard library only: no model, no network, no image library. The SVG is
laid onto a coarse grid of cells (painter's order, alpha over what is
behind), and every score is worked out from that grid and the marks:

  contrast     each mark against what is behind it, and text against its
               background (WCAG contrast ratio)
  hues         distinct hues among the marks, by area (target 2 to 5)
  empty        share of the frame no mark touches
  focal        whether one cluster of marks stands out, and how near its
               centre sits to a thirds or golden-ratio line crossing
  balance      visual weight left against right, top against bottom
  repetition   how close two pieces are (shape, hue and weight histograms)

What it does not see: CSS animation (the SVG is scored as written, which is
where most pieces end up), filters and blur, gradient stops beyond their
average colour, clip paths and masks. Those are said in the report.
"""

from __future__ import annotations

import colorsys
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

GRID_W = 96
GRID_H = 60
PHI = (1 + 5 ** 0.5) / 2


# ---------------------------------------------------------------- colour


def parse_colour(text: str, vars_: dict[str, str] | None = None, depth: int = 0) -> tuple[float, float, float, float] | None:
    """A CSS colour as (r, g, b, a), each 0..1, or None for none/unknown."""
    if text is None or depth > 8:
        return None
    t = text.strip().lower()
    if not t or t in ("none", "transparent"):
        return None if t == "none" or not t else (0, 0, 0, 0)
    if t.startswith("var("):
        inner = t[4:-1]
        name, _, fallback = inner.partition(",")
        got = (vars_ or {}).get(name.strip())
        if got is None:
            return parse_colour(fallback, vars_, depth + 1) if fallback else None
        return parse_colour(got, vars_, depth + 1)
    if t.startswith("#"):
        h = t[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        if len(h) not in (6, 8):
            return None
        try:
            r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
            a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        except ValueError:
            return None
        return (r, g, b, a)
    m = re.match(r"rgba?\(([^)]*)\)", t)
    if m:
        parts = [p.strip() for p in re.split(r"[,\s/]+", m.group(1)) if p.strip()]
        try:
            vals = [float(p.rstrip("%")) * (2.55 if p.endswith("%") else 1) for p in parts[:3]]
            a = float(parts[3].rstrip("%")) / (100 if parts[3].endswith("%") else 1) if len(parts) > 3 else 1.0
        except (ValueError, IndexError):
            return None
        return (vals[0] / 255, vals[1] / 255, vals[2] / 255, a)
    m = re.match(r"hsla?\(([^)]*)\)", t)
    if m:
        parts = [p.strip() for p in re.split(r"[,\s/]+", m.group(1)) if p.strip()]
        try:
            hh = float(parts[0].replace("deg", "")) / 360
            ss = float(parts[1].rstrip("%")) / 100
            ll = float(parts[2].rstrip("%")) / 100
            a = float(parts[3].rstrip("%")) / (100 if parts[3].endswith("%") else 1) if len(parts) > 3 else 1.0
        except (ValueError, IndexError):
            return None
        r, g, b = colorsys.hls_to_rgb(hh % 1, ll, ss)
        return (r, g, b, a)
    if t.startswith("color-mix("):
        body = t[len("color-mix("):-1]
        args = _split_top(body)
        if len(args) == 3:
            one, two = args[1].strip(), args[2].strip()
            c1, p1 = _mix_arg(one, vars_, depth)
            c2, p2 = _mix_arg(two, vars_, depth)
            if p1 is None and p2 is None:
                p1 = 0.5
            if p1 is None:
                p1 = 1 - p2
            c1 = c1 or (0, 0, 0, 0)
            c2 = c2 or (0, 0, 0, 0)
            return tuple(c1[i] * p1 + c2[i] * (1 - p1) for i in range(4))  # type: ignore[return-value]
        return None
    named = {"white": (1, 1, 1, 1), "black": (0, 0, 0, 1), "red": (1, 0, 0, 1), "gold": (1, 0.84, 0, 1)}
    if t in named:
        return named[t]
    return None


def _split_top(text: str) -> list[str]:
    out, depth, cur = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def _mix_arg(text: str, vars_, depth) -> tuple:
    m = re.match(r"(.*?)\s+([\d.]+)%$", text)
    if m:
        return parse_colour(m.group(1), vars_, depth + 1), float(m.group(2)) / 100
    return parse_colour(text, vars_, depth + 1), None


def luminance(c) -> float:
    def ch(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def contrast(a, b) -> float:
    """WCAG contrast ratio of two colours (alpha ignored), 1 to 21."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def over(top, under):
    """top drawn with its alpha over an opaque under."""
    a = top[3]
    return (top[0] * a + under[0] * (1 - a), top[1] * a + under[1] * (1 - a), top[2] * a + under[2] * (1 - a), 1.0)


def hue_of(c) -> tuple[float, float, float]:
    h, l, s = colorsys.rgb_to_hls(c[0], c[1], c[2])
    return h * 360, s, l


# ---------------------------------------------------------------- CSS


def css_rules(css: str) -> list[tuple[str, dict[str, str]]]:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"@keyframes[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)
    # flatten @media blocks (their rules are kept; the scorer assumes the default media)
    css = re.sub(r"@media[^{]*\{((?:[^{}]*\{[^{}]*\})*)[^{}]*\}", r"\1", css)
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        props = {}
        for decl in _split_decls(body):
            k, _, v = decl.partition(":")
            if k.strip():
                props[k.strip().lower()] = v.replace("!important", "").strip()
        out.append((sel.strip(), props))
    return out


def _split_decls(body: str) -> list[str]:
    out, depth, cur = [], 0, ""
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == ";" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def page_vars(css: str, palette: str = "") -> dict[str, str]:
    """Custom properties for the page: :root first, then the palette's block."""
    vars_: dict[str, str] = {}
    rules = css_rules(css)
    for sel, props in rules:
        if sel in (":root", "html", "body") or sel.startswith(":root"):
            vars_.update({k: v for k, v in props.items() if k.startswith("--")})
    if palette:
        for sel, props in rules:
            if f'data-palette="{palette}"' in sel and "kd" not in sel:
                vars_.update({k: v for k, v in props.items() if k.startswith("--")})
    return vars_


# ---------------------------------------------------------------- geometry


def _mat_mul(a, b):
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def parse_transform(text: str) -> tuple:
    m = IDENTITY
    if not text:
        return m
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text):
        nums = [float(v) for v in re.findall(r"-?[\d.]+(?:e-?\d+)?", args)]
        if name in ("translate", "translatex", "translatey") and nums:
            tx = nums[0] if name != "translatey" else 0
            ty = nums[1] if len(nums) > 1 else (nums[0] if name == "translatey" else 0)
            t = (1, 0, 0, 1, tx, ty)
        elif name in ("scale", "scalex", "scaley") and nums:
            sx = nums[0] if name != "scaley" else 1
            sy = nums[1] if len(nums) > 1 else (nums[0] if name == "scale" else (nums[0] if name == "scaley" else 1))
            t = (sx, 0, 0, sy, 0, 0)
        elif name == "rotate" and nums:
            a = math.radians(nums[0])
            r = (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
            if len(nums) == 3:
                t = _mat_mul(_mat_mul((1, 0, 0, 1, nums[1], nums[2]), r), (1, 0, 0, 1, -nums[1], -nums[2]))
            else:
                t = r
        elif name == "matrix" and len(nums) == 6:
            t = tuple(nums)
        else:
            continue
        m = _mat_mul(m, t)
    return m


def apply(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def path_points(d: str) -> list[tuple[list[tuple[float, float]], bool]]:
    """A path's subpaths as sampled points, and whether each is closed."""
    toks = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?", d)
    subs: list[tuple[list[tuple[float, float]], bool]] = []
    pts: list[tuple[float, float]] = []
    x = y = sx = sy = 0.0
    cmd = ""
    i = 0
    last_ctrl = None

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    def flush(closed):
        nonlocal pts
        if pts:
            subs.append((pts, closed))
        pts = []

    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if pts:
                    pts.append((sx, sy))
                flush(True)
                x, y = sx, sy
                continue
        if i >= len(toks) or re.match(r"[A-Za-z]", toks[i]):
            continue
        rel = cmd.islower()
        c = cmd.upper()
        try:
            if c == "M":
                flush(False)
                nx, ny = num(), num()
                x, y = (x + nx, y + ny) if rel else (nx, ny)
                sx, sy = x, y
                pts.append((x, y))
                cmd = "l" if rel else "L"
            elif c == "L" or c == "T":
                nx, ny = num(), num()
                x, y = (x + nx, y + ny) if rel else (nx, ny)
                pts.append((x, y))
            elif c == "H":
                nx = num()
                x = x + nx if rel else nx
                pts.append((x, y))
            elif c == "V":
                ny = num()
                y = y + ny if rel else ny
                pts.append((x, y))
            elif c in "CSQ":
                n = {"C": 3, "S": 2, "Q": 2}[c]
                cs = []
                for _ in range(n):
                    px, py = num(), num()
                    cs.append((x + px, y + py) if rel else (px, py))
                if c == "S":
                    c1 = (2 * x - last_ctrl[0], 2 * y - last_ctrl[1]) if last_ctrl else (x, y)
                    cs = [c1] + cs
                x0, y0 = x, y
                for k in range(1, 9):
                    t = k / 8
                    if len(cs) == 3:
                        (ax, ay), (bx, by), (ex, ey) = cs
                        u = 1 - t
                        px = u ** 3 * x0 + 3 * u * u * t * ax + 3 * u * t * t * bx + t ** 3 * ex
                        py = u ** 3 * y0 + 3 * u * u * t * ay + 3 * u * t * t * by + t ** 3 * ey
                    else:
                        (ax, ay), (ex, ey) = cs
                        u = 1 - t
                        px = u * u * x0 + 2 * u * t * ax + t * t * ex
                        py = u * u * y0 + 2 * u * t * ay + t * t * ey
                    pts.append((px, py))
                last_ctrl = cs[-2]
                x, y = cs[-1]
                continue
            elif c == "A":
                rx, ry, _rot, large, sweep, nx, ny = (num() for _ in range(7))
                ex, ey = (x + nx, y + ny) if rel else (nx, ny)
                pts.extend(_arc(x, y, rx, ry, large, sweep, ex, ey))
                x, y = ex, ey
            else:
                i += 1
        except (IndexError, ValueError):
            break
        last_ctrl = None
    flush(False)
    return subs


def _arc(x1, y1, rx, ry, large, sweep, x2, y2):
    """An elliptical arc (no rotation) as points, by the SVG centre form."""
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0:
        return [(x2, y2)]
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    lam = (dx / rx) ** 2 + (dy / ry) ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * dy * dy - ry * ry * dx * dx
    den = rx * rx * dy * dy + ry * ry * dx * dx
    co = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        co = -co
    cxp, cyp = co * rx * dy / ry, -co * ry * dx / rx
    cx, cy = cxp + (x1 + x2) / 2, cyp + (y1 + y2) / 2
    a1 = math.atan2((dy - cyp) / ry, (dx - cxp) / rx)
    a2 = math.atan2((-dy - cyp) / ry, (-dx - cxp) / rx)
    da = a2 - a1
    if sweep and da < 0:
        da += 2 * math.pi
    elif not sweep and da > 0:
        da -= 2 * math.pi
    return [(cx + rx * math.cos(a1 + da * k / 12), cy + ry * math.sin(a1 + da * k / 12)) for k in range(1, 13)]


# ---------------------------------------------------------------- the grid


@dataclass
class Mark:
    kind: str
    area: float  # cells
    colour: tuple
    cx: float
    cy: float
    behind: tuple  # the colour behind it, averaged over its cells
    is_text: bool = False


@dataclass
class Laid:
    width: float
    height: float
    bg: tuple
    cells: list  # GRID_H rows of GRID_W colours (opaque)
    touched: list  # GRID_H rows of bools: some mark covers the cell
    marks: list = field(default_factory=list)
    unseen: list = field(default_factory=list)  # what the scorer could not read


def _style_of(el, rules, inherited: dict[str, str]) -> dict[str, str]:
    st = dict(inherited)
    classes = (el.get("class") or "").split()
    tag = el.tag.split("}")[-1]
    for sel, props in rules:
        last = sel.split(",")
        for one in last:
            one = one.strip()
            simple = one.split()[-1] if one else ""
            want = re.findall(r"\.([\w-]+)", simple)
            tag_part = re.match(r"^([a-z]+)", simple)
            if not want and not tag_part:
                continue
            if want and not all(w in classes for w in want):
                continue
            if tag_part and tag_part.group(1) != tag:
                continue
            if ":" in simple:
                continue
            st.update(props)
            break
    for k in ("fill", "stroke", "opacity", "fill-opacity", "stroke-opacity", "stroke-width", "display"):
        if el.get(k) is not None:
            st[k] = el.get(k)
    for decl in _split_decls(el.get("style") or ""):
        k, _, v = decl.partition(":")
        if k.strip():
            st[k.strip().lower()] = v.strip()
    return st


def lay_out(svg_text: str, css: str = "", palette: str = "", page_bg: str = "") -> Laid:
    """Lay an SVG onto the grid."""
    root = ET.fromstring(svg_text)
    vb = (root.get("viewBox") or "0 0 800 480").replace(",", " ").split()
    x0, y0, w, h = (float(v) for v in vb)
    embedded = "".join((s.text or "") for s in root.iter() if s.tag.split("}")[-1] == "style")
    rules = css_rules(css + embedded)
    vars_ = page_vars(css + embedded, palette)
    grads: dict[str, tuple] = {}
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag in ("linearGradient", "radialGradient") and el.get("id"):
            cols = []
            for s in el:
                c = parse_colour(s.get("stop-color") or _style_of(s, rules, {}).get("stop-color", ""), vars_)
                if c:
                    op = float(s.get("stop-opacity") or 1)
                    cols.append((c[0], c[1], c[2], c[3] * op))
            if cols:
                grads[el.get("id")] = tuple(sum(c[i] for c in cols) / len(cols) for i in range(4))
    bg = parse_colour(page_bg, vars_) or parse_colour(vars_.get("--bg", "#000000"), vars_) or (0, 0, 0, 1)
    bg = (bg[0], bg[1], bg[2], 1.0)
    cells = [[bg for _ in range(GRID_W)] for _ in range(GRID_H)]
    touched = [[False] * GRID_W for _ in range(GRID_H)]
    laid = Laid(w, h, bg, cells, touched)
    sx, sy = GRID_W / w, GRID_H / h

    def colour(value, st, which):
        if value is None:
            return None
        m = re.match(r"url\(#([\w-]+)\)", value.strip())
        if m:
            c = grads.get(m.group(1))
        else:
            c = parse_colour(value, vars_)
        if c is None:
            return None
        op = float(st.get("opacity", 1) or 1) * float(st.get(f"{which}-opacity", 1) or 1)
        return (c[0], c[1], c[2], c[3] * op)

    def paint(cell_list, c, kind, is_text=False):
        if not cell_list or c is None or c[3] <= 0.01:
            return
        behind = [0.0, 0.0, 0.0]
        uniq = set(cell_list)
        for (gx, gy) in uniq:
            b = cells[gy][gx]
            behind[0] += b[0]
            behind[1] += b[1]
            behind[2] += b[2]
        n = len(uniq)
        behind_c = (behind[0] / n, behind[1] / n, behind[2] / n, 1.0)
        cx = sum(g[0] for g in uniq) / n
        cy = sum(g[1] for g in uniq) / n
        full = n >= GRID_W * GRID_H * 0.9 and kind == "rect"
        for (gx, gy) in uniq:
            cells[gy][gx] = over(c, cells[gy][gx])
            if not full:
                touched[gy][gx] = True
        if full:
            laid.bg = over(c, laid.bg)
            return
        laid.marks.append(Mark(kind, float(n), c, cx, cy, behind_c, is_text))

    def cells_disk(px, py, r):
        out = []
        gx0, gx1 = int((px - r - x0) * sx), int((px + r - x0) * sx) + 1
        gy0, gy1 = int((py - r - y0) * sy), int((py + r - y0) * sy) + 1
        for gy in range(max(0, gy0), min(GRID_H, gy1 + 1)):
            for gx in range(max(0, gx0), min(GRID_W, gx1 + 1)):
                cxw = (gx + 0.5) / sx + x0
                cyw = (gy + 0.5) / sy + y0
                if (cxw - px) ** 2 + (cyw - py) ** 2 <= r * r + (0.5 / sx) ** 2:
                    out.append((gx, gy))
        if not out:
            gx, gy = int((px - x0) * sx), int((py - y0) * sy)
            if 0 <= gx < GRID_W and 0 <= gy < GRID_H:
                out.append((gx, gy))
        return out

    def cells_poly(poly):
        out = []
        if len(poly) < 3:
            return out
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        gx0, gx1 = max(0, int((min(xs) - x0) * sx)), min(GRID_W - 1, int((max(xs) - x0) * sx))
        gy0, gy1 = max(0, int((min(ys) - y0) * sy)), min(GRID_H - 1, int((max(ys) - y0) * sy))
        for gy in range(gy0, gy1 + 1):
            yw = (gy + 0.5) / sy + y0
            for gx in range(gx0, gx1 + 1):
                xw = (gx + 0.5) / sx + x0
                inside = False
                j = len(poly) - 1
                for k in range(len(poly)):
                    (xi, yi), (xj, yj) = poly[k], poly[j]
                    if (yi > yw) != (yj > yw) and xw < (xj - xi) * (yw - yi) / ((yj - yi) or 1e-9) + xi:
                        inside = not inside
                    j = k
                if inside:
                    out.append((gx, gy))
        return out

    def cells_line(points, width):
        out = []
        r = max(width / 2, 0.5 / sx)
        step = 0.5 / sx
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            ln = math.hypot(bx - ax, by - ay)
            n = max(1, int(ln / step))
            for k in range(n + 1):
                t = k / n
                px, py = ax + (bx - ax) * t, ay + (by - ay) * t
                gx, gy = int((px - x0) * sx), int((py - y0) * sy)
                if r * sx > 0.75:
                    out.extend(cells_disk(px, py, r))
                elif 0 <= gx < GRID_W and 0 <= gy < GRID_H:
                    out.append((gx, gy))
        return out

    def scale_of(m):
        return math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0

    def walk(el, m, inherited):
        tag = el.tag.split("}")[-1]
        if tag in ("defs", "style", "title", "desc", "linearGradient", "radialGradient", "clipPath", "mask", "filter", "symbol", "pattern", "marker"):
            return
        st = _style_of(el, rules, inherited)
        if st.get("display") == "none" or st.get("visibility") == "hidden":
            return
        m2 = _mat_mul(m, parse_transform(el.get("transform") or ""))
        if "transform" in st and "(" in st.get("transform", ""):
            m2 = _mat_mul(m2, parse_transform(st["transform"]))
        passed = {k: v for k, v in st.items() if k in ("fill", "stroke", "stroke-width", "fill-opacity", "stroke-opacity", "font-size")}
        if "opacity" in st:
            passed["opacity"] = str(float(inherited.get("opacity", 1) or 1) * float(st.get("opacity", 1) or 1))
        fill_v = st.get("fill", "#000000" if tag in ("circle", "ellipse", "rect", "path", "polygon", "text") else None)
        stroke_v = st.get("stroke")
        sw = float(re.sub(r"[^\d.]", "", st.get("stroke-width", "1")) or 1) * scale_of(m2)
        if tag in ("filter",) or el.get("filter") or "filter" in st:
            laid.unseen.append("filter")
        if tag == "circle" or tag == "ellipse":
            cx, cy = float(el.get("cx") or 0), float(el.get("cy") or 0)
            rx = float(el.get("r") or el.get("rx") or 0)
            ry = float(el.get("r") or el.get("ry") or 0)
            poly = [apply(m2, cx + rx * math.cos(a * math.pi / 16), cy + ry * math.sin(a * math.pi / 16)) for a in range(32)]
            fc = colour(fill_v, st, "fill")
            if fc and rx * scale_of(m2) * sx < 0.75:
                px, py = apply(m2, cx, cy)
                paint(cells_disk(px, py, rx * scale_of(m2)), fc, "dot")
            elif fc:
                paint(cells_poly(poly) or cells_disk(*apply(m2, cx, cy), rx * scale_of(m2)), fc, "disk")
            sc = colour(stroke_v, st, "stroke")
            if sc:
                paint(cells_line(poly + poly[:1], sw), sc, "ring")
        elif tag == "rect":
            rx, ry = float(el.get("x") or 0), float(el.get("y") or 0)
            rw = float(re.sub(r"%", "", el.get("width") or "0") or 0)
            rh = float(re.sub(r"%", "", el.get("height") or "0") or 0)
            if (el.get("width") or "").endswith("%"):
                rw = w * rw / 100
            if (el.get("height") or "").endswith("%"):
                rh = h * rh / 100
            poly = [apply(m2, rx, ry), apply(m2, rx + rw, ry), apply(m2, rx + rw, ry + rh), apply(m2, rx, ry + rh)]
            paint(cells_poly(poly), colour(fill_v, st, "fill"), "rect")
            sc = colour(stroke_v, st, "stroke")
            if sc:
                paint(cells_line(poly + poly[:1], sw), sc, "frame")
        elif tag in ("path", "polygon", "polyline", "line"):
            if tag == "path":
                subs = path_points(el.get("d") or "")
            elif tag == "line":
                subs = [([(float(el.get("x1") or 0), float(el.get("y1") or 0)), (float(el.get("x2") or 0), float(el.get("y2") or 0))], False)]
                fill_v = None
            else:
                nums = [float(v) for v in re.findall(r"-?[\d.]+(?:e-?\d+)?", el.get("points") or "")]
                subs = [(list(zip(nums[::2], nums[1::2])), tag == "polygon")]
            fc = colour(fill_v, st, "fill") if fill_v else None
            sc = colour(stroke_v, st, "stroke")
            for pts, closed in subs:
                world = [apply(m2, px, py) for px, py in pts]
                if fc and len(world) >= 3:
                    paint(cells_poly(world), fc, "shape")
                if sc and len(world) >= 2:
                    paint(cells_line(world + (world[:1] if closed else []), sw), sc, "stroke")
        elif tag == "text":
            words = "".join(el.itertext()).strip()
            if words:
                tx, ty = float(el.get("x") or 0), float(el.get("y") or 0)
                fs = float(re.sub(r"[^\d.]", "", st.get("font-size", "16")) or 16)
                anchor = st.get("text-anchor", el.get("text-anchor") or "start")
                tw = len(words) * fs * 0.55
                left = tx - tw / 2 if anchor == "middle" else (tx - tw if anchor == "end" else tx)
                poly = [apply(m2, left, ty - fs * 0.8), apply(m2, left + tw, ty - fs * 0.8), apply(m2, left + tw, ty), apply(m2, left, ty)]
                paint(cells_poly(poly), colour(fill_v, st, "fill"), "text", is_text=True)
            return
        elif tag == "image":
            laid.unseen.append("image")
        for child in el:
            walk(child, m2, passed if tag in ("g", "svg", "a") else inherited)

    for child in root:
        walk(child, IDENTITY, {})
    return laid


# ---------------------------------------------------------------- the scores


def score_contrast(laid: Laid) -> dict:
    """Each mark against what is behind it, weighted by area; text alone."""
    layer = [(contrast(over(m.colour, m.behind), m.behind), m.area) for m in laid.marks if not m.is_text]
    text = [contrast(over(m.colour, m.behind), m.behind) for m in laid.marks if m.is_text]
    total = sum(a for _, a in layer) or 1
    weighted = sorted(layer)
    median = 1.0
    acc = 0.0
    for c, a in weighted:
        acc += a
        if acc >= total / 2:
            median = c
            break
    upper = 1.0
    acc = 0.0
    for c, a in weighted:
        acc += a
        if acc >= total * 0.75:
            upper = c
            break
    faint = sum(a for c, a in layer if c < 1.5) / total if layer else 0.0
    return {
        "layer_median": round(median, 2),
        "layer_upper": round(upper, 2),
        "layer_faint_share": round(faint, 3),
        "text_min": round(min(text), 2) if text else None,
    }


def score_hues(laid: Laid, min_share: float = 0.03) -> dict:
    """Distinct hues among saturated marks, by area, in 30-degree bins."""
    bins = [0.0] * 12
    neutral = 0.0
    for m in laid.marks:
        hh, s, l = hue_of(m.colour)
        if s < 0.18 or l < 0.08 or l > 0.95:
            neutral += m.area * m.colour[3]
            continue
        bins[int(hh // 30) % 12] += m.area * m.colour[3]
    total = (sum(bins) + neutral) or 1
    shares = [b / total for b in bins]
    # neighbouring bins with one hue between them count once
    count = 0
    k = 0
    seen = [s >= min_share for s in shares]
    while k < 12:
        if seen[k] and not seen[k - 1]:
            count += 1
        k += 1
    if all(seen):
        count = 12
    # black, white and greys count as one colour family between them
    if neutral / total >= min_share:
        count += 1
    return {"distinct": count, "neutral_share": round(neutral / total, 3), "bins": [round(s, 3) for s in shares]}


def score_empty(laid: Laid, block: int = 4) -> dict:
    """Share of the frame with no marks, read in blocks of 4 by 4 cells
    (about a twenty-fourth of the width each), so the gaps inside a field of
    dots do not count as empty space."""
    bw, bh = GRID_W // block, GRID_H // block
    used = 0
    for by in range(bh):
        for bx in range(bw):
            if any(laid.touched[gy][gx] for gy in range(by * block, (by + 1) * block) for gx in range(bx * block, (bx + 1) * block)):
                used += 1
    return {"empty_share": round(1 - used / (bw * bh), 3)}


def saliency(laid: Laid) -> list[list[float]]:
    """How much each cell stands out from the ground: luminance difference,
    plus a little for saturation, so a bright or coloured mark weighs more."""
    lb = luminance(laid.bg)
    out = []
    for gy in range(GRID_H):
        row = []
        for gx in range(GRID_W):
            c = laid.cells[gy][gx]
            if not laid.touched[gy][gx]:
                row.append(0.0)
                continue
            _, s, _ = hue_of(c)
            row.append(abs(luminance(c) - lb) + 0.15 * s)
        out.append(row)
    return out


def guide_points() -> dict[str, list[tuple[float, float]]]:
    thirds = [(x, y) for x in (1 / 3, 2 / 3) for y in (1 / 3, 2 / 3)]
    g = 1 / PHI ** 2  # 0.382
    golden = [(x, y) for x in (g, 1 - g) for y in (g, 1 - g)]
    return {"thirds": thirds, "golden": golden}


def score_focal(laid: Laid, sal: list[list[float]] | None = None) -> dict:
    """One cluster that stands out: the 3x3 block of a 12 by 8 coarse grid
    with the most weight, and how far its weight centre is from the guides."""
    sal = sal or saliency(laid)
    cw, ch = 12, 8
    bw, bh = GRID_W // cw, GRID_H // ch
    blocks = [[0.0] * cw for _ in range(ch)]
    for gy in range(GRID_H):
        for gx in range(GRID_W):
            blocks[min(ch - 1, gy // bh)][min(cw - 1, gx // bw)] += sal[gy][gx]
    best, best_at = -1.0, (0, 0)
    sums = []
    for by in range(ch):
        for bx in range(cw):
            s = sum(blocks[yy][xx] for yy in range(max(0, by - 1), min(ch, by + 2)) for xx in range(max(0, bx - 1), min(cw, bx + 2)))
            sums.append(s)
            if s > best:
                best, best_at = s, (bx, by)
    nonzero = [s for s in sums if s > 0]
    mean = sum(nonzero) / len(nonzero) if nonzero else 0.0
    prominence = best / mean if mean else 0.0
    bx, by = best_at
    wx = wy = wt = 0.0
    for gy in range(max(0, (by - 1) * bh), min(GRID_H, (by + 2) * bh)):
        for gx in range(max(0, (bx - 1) * bw), min(GRID_W, (bx + 2) * bw)):
            v = sal[gy][gx]
            wx += v * (gx + 0.5)
            wy += v * (gy + 0.5)
            wt += v
    if wt == 0:
        return {"exists": False, "prominence": 0.0, "centre": None, "to_thirds": None, "to_golden": None, "to_guide": None}
    fx, fy = wx / wt / GRID_W, wy / wt / GRID_H
    g = guide_points()
    diag = math.hypot(1, 1)

    def nearest(points):
        return min(math.hypot(fx - px, fy - py) for px, py in points) / diag

    to_t, to_g = nearest(g["thirds"]), nearest(g["golden"])
    return {
        "exists": prominence >= 1.6,
        "prominence": round(prominence, 2),
        "centre": [round(fx, 3), round(fy, 3)],
        "to_thirds": round(to_t, 3),
        "to_golden": round(to_g, 3),
        "to_guide": round(min(to_t, to_g), 3),
    }


def score_balance(laid: Laid, sal: list[list[float]] | None = None) -> dict:
    sal = sal or saliency(laid)
    left = sum(sal[gy][gx] for gy in range(GRID_H) for gx in range(GRID_W // 2))
    right = sum(sal[gy][gx] for gy in range(GRID_H) for gx in range(GRID_W // 2, GRID_W))
    top = sum(sal[gy][gx] for gy in range(GRID_H // 2) for gx in range(GRID_W))
    bottom = sum(sal[gy][gx] for gy in range(GRID_H // 2, GRID_H) for gx in range(GRID_W))

    def even(a, b):
        return 1 - abs(a - b) / (a + b) if a + b else 1.0

    return {"left_right": round(even(left, right), 3), "top_bottom": round(even(top, bottom), 3)}


SHAPE_KINDS = ["dot", "disk", "ring", "rect", "frame", "shape", "stroke", "text"]


def fingerprint(laid: Laid, sal: list[list[float]] | None = None) -> dict:
    """Shape, hue and weight histograms, each adding up to 1."""
    sal = sal or saliency(laid)
    shapes = [0.0] * len(SHAPE_KINDS)
    for m in laid.marks:
        shapes[SHAPE_KINDS.index(m.kind)] += m.area
    total = sum(shapes) or 1
    shapes = [s / total for s in shapes]
    hues = score_hues(laid)["bins"]
    weight = [0.0] * 16
    for gy in range(GRID_H):
        for gx in range(GRID_W):
            weight[(gy * 4 // GRID_H) * 4 + gx * 4 // GRID_W] += sal[gy][gx]
    wt = sum(weight) or 1
    return {"shape": [round(s, 4) for s in shapes], "hue": hues, "weight": [round(v / wt, 4) for v in weight]}


def similarity(a: dict, b: dict) -> float:
    """1 means the same histograms, 0 means nothing in common (mean of
    1 - half the L1 distance of each histogram)."""
    parts = []
    for key in ("shape", "hue", "weight"):
        d = sum(abs(x - y) for x, y in zip(a[key], b[key])) / 2
        parts.append(1 - d)
    return round(sum(parts) / len(parts), 3)


REPEAT_AT = 0.85


def total(scores: dict) -> dict:
    """One automatic score out of 100, from six parts worth up to the points
    shown. The parts and their limits are the rules in this file's header."""
    parts = {}
    c = scores["contrast"]
    # The marks that carry the piece (the upper quarter, by area) must stand
    # clear of what is behind them (3:1, the WCAG figure for graphics); faint
    # guide layers are allowed, unless nearly everything is faint.
    parts["contrast"] = 20 * min(1.0, max(0.0, (c["layer_upper"] - 1.0) / 2.0)) * (0.5 if c["layer_faint_share"] > 0.8 else 1.0)
    if c["text_min"] is not None and c["text_min"] < 4.5:
        parts["contrast"] *= 0.5
    n = scores["hues"]["distinct"]
    parts["hues"] = 15.0 if 2 <= n <= 5 else (8.0 if n in (1, 6) else 0.0)
    e = scores["empty"]["empty_share"]
    parts["empty"] = 15 * max(0.0, 1 - max(0.0, 0.3 - e, e - 0.75) / 0.3)
    f = scores["focal"]
    parts["focal"] = (10.0 if f["exists"] else 0.0) + (10 * max(0.0, 1 - f["to_guide"] / 0.15) if f["exists"] and f["to_guide"] is not None else 0.0)
    b = scores["balance"]
    parts["balance"] = 15 * (b["left_right"] + b["top_bottom"]) / 2
    r = scores.get("repeat", {"closest": 0.0})
    parts["repetition"] = 15 * (0.0 if r["closest"] >= REPEAT_AT else min(1.0, (REPEAT_AT - r["closest"]) / 0.25))
    return {"points": round(sum(parts.values()), 1), "parts": {k: round(v, 1) for k, v in parts.items()}}


def score_svg(svg_text: str, css: str = "", palette: str = "", page_bg: str = "") -> dict:
    """Every score of one piece except repetition, which needs the sheet."""
    laid = lay_out(svg_text, css, palette, page_bg)
    sal = saliency(laid)
    return {
        "contrast": score_contrast(laid),
        "hues": score_hues(laid),
        "empty": score_empty(laid),
        "focal": score_focal(laid, sal),
        "balance": score_balance(laid, sal),
        "fingerprint": fingerprint(laid, sal),
        "marks": len(laid.marks),
        "not_seen": sorted(set(laid.unseen)),
    }


def score_sheet(pieces: dict[str, dict]) -> dict[str, dict]:
    """Add repetition and the total to each piece's scores."""
    ids = list(pieces)
    for a in ids:
        best, with_ = 0.0, ""
        for b in ids:
            if a == b:
                continue
            s = similarity(pieces[a]["fingerprint"], pieces[b]["fingerprint"])
            if s > best:
                best, with_ = s, b
        pieces[a]["repeat"] = {"closest": best, "with": with_, "is_repeat": best >= REPEAT_AT}
        pieces[a]["total"] = total(pieces[a])
    return pieces
