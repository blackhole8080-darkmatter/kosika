"""An experiment, like motion: describe a whole page in Kosika, check it,
and play it.

A Kosika program does not draw. It can, however, *describe* a page as plain
data: a hero, some sections, and - where a section should move - a motion
scene. This module says exactly what is wrong with such a description, if
anything, and turns it into one self-contained web file. Nothing is fetched
from anywhere and no script runs in it: the motion is SVG's own, the glass
and the reveals are CSS.

The description is one record with these fields. A program is free to name
its records as it likes; only the fields matter.

    page:    title, brand, kicker, heading, sub, sections
             and, if wanted: background, ink, accent, accent2
    section: kind, heading, text
             kind is words, cards or scene
             a cards section adds items: records of title and text
             a scene section adds scene: a motion scene record (see motion.py)

`brand` sits in the little pill at the top. `kicker` is the small line above
the hero heading, `sub` the paragraph under it. `accent` and `accent2` are
the gradient pair the headings and glows are drawn from.

It is an experiment, small on purpose, to find out whether describing pages
this way is worth growing.
"""

from __future__ import annotations

import re
from typing import Any
from xml.sax.saxutils import escape

from .motion import check_scene, to_svg

SECTION_KINDS = ("words", "cards", "scene")
MAX_SECTIONS = 24
MAX_CARDS = 12
MAX_TEXT = 400
MAX_TITLE = 120
_COLOR = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\Z")

DEFAULTS = {
    "background": "#05030a",
    "ink": "#f4f1ff",
    "accent": "#8ab6ff",
    "accent2": "#e18cff",
}


def _is_color(value: Any) -> bool:
    return isinstance(value, str) and bool(_COLOR.match(value))


def _words(value: Any, most: int) -> bool:
    return isinstance(value, str) and 0 < len(value) <= most


def check_page(page: Any) -> list[str]:
    """Everything wrong with a page, in words. Empty when it can be played."""

    if not isinstance(page, dict):
        return ["A page is a record with title, heading and sections."]
    problems: list[str] = []
    if not _words(page.get("title"), MAX_TITLE):
        problems.append(f"title must be words of at most {MAX_TITLE} characters.")
    if not _words(page.get("heading"), MAX_TITLE):
        problems.append(f"heading must be words of at most {MAX_TITLE} characters.")
    for field in ("brand", "kicker", "sub"):
        value: Any = page.get(field, "")
        if not isinstance(value, str) or len(value) > MAX_TEXT:
            problems.append(f"{field} must be words of at most {MAX_TEXT} characters.")
    for field, default in DEFAULTS.items():
        if not _is_color(page.get(field, default)):
            problems.append(f"{field} must be a colour written like #1a1a1a.")
    sections = page.get("sections")
    if not isinstance(sections, list):
        return [*problems, "sections must be a list, even an empty one."]
    if len(sections) > MAX_SECTIONS:
        problems.append(f"A page may have at most {MAX_SECTIONS} sections.")
    for number, section in enumerate(sections[:MAX_SECTIONS], 1):
        label = f"Section {number}"
        if not isinstance(section, dict):
            problems.append(f"{label} is not a record.")
            continue
        heading = section.get("heading", "")
        if isinstance(heading, str) and heading:
            label = f"Section {heading!r}"
        kind = section.get("kind")
        if kind not in SECTION_KINDS:
            problems.append(
                f"{label} has kind {kind!r}; use one of: {', '.join(SECTION_KINDS)}."
            )
            continue
        for field in ("heading", "text"):
            value = section.get(field, "")
            if not isinstance(value, str) or len(value) > MAX_TEXT:
                problems.append(
                    f"{label} has {field} that is not words of at most {MAX_TEXT} characters."
                )
        if kind == "cards":
            items = section.get("items")
            if not isinstance(items, list) or not items:
                problems.append(f"{label} shows cards but has no items.")
            elif len(items) > MAX_CARDS:
                problems.append(f"{label} may have at most {MAX_CARDS} cards.")
            else:
                for card_number, item in enumerate(items, 1):
                    card_label = f"{label} card {card_number}"
                    if not isinstance(item, dict):
                        problems.append(f"{card_label} is not a record.")
                        continue
                    if not _words(item.get("title"), MAX_TITLE):
                        problems.append(f"{card_label} needs a title.")
                    if not _words(item.get("text"), MAX_TEXT):
                        problems.append(f"{card_label} needs some text.")
        if kind == "scene":
            scene = section.get("scene")
            for problem in check_scene(scene):
                problems.append(f"{label}: {problem}")
    return problems


def _css(page: dict[str, Any]) -> str:
    background = page.get("background", DEFAULTS["background"])
    ink = page.get("ink", DEFAULTS["ink"])
    accent = page.get("accent", DEFAULTS["accent"])
    accent2 = page.get("accent2", DEFAULTS["accent2"])
    return f"""
:root{{--bg:{background};--ink:{ink};--a1:{accent};--a2:{accent2};
--soft:color-mix(in srgb,var(--ink) 62%,transparent);--edge:color-mix(in srgb,var(--ink) 14%,transparent)}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}
body{{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.6 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;overflow-x:hidden}}
.sky{{position:fixed;inset:-20%;z-index:0;pointer-events:none;filter:blur(70px);opacity:.5;
background:radial-gradient(38% 30% at 22% 28%,var(--a1),transparent 70%),
radial-gradient(34% 28% at 76% 20%,var(--a2),transparent 70%),
radial-gradient(30% 26% at 55% 78%,var(--a2),transparent 70%);
animation:drift 26s ease-in-out infinite alternate}}
@keyframes drift{{to{{transform:rotate(6deg) scale(1.12)}}}}
nav{{position:fixed;top:18px;left:50%;transform:translateX(-50%);z-index:5;display:flex;align-items:center;
gap:22px;padding:10px 12px 10px 22px;border-radius:999px;font-size:14px;white-space:nowrap;
background:color-mix(in srgb,var(--ink) 7%,transparent);border:1px solid var(--edge);
backdrop-filter:blur(14px)}}
nav b{{font-size:15px;letter-spacing:-.01em}}
.cta{{padding:7px 16px;border-radius:999px;font-weight:650;color:var(--bg);text-decoration:none;
background:linear-gradient(120deg,var(--a1),var(--a2))}}
.wrap{{max-width:1080px;margin:0 auto;padding:0 24px;position:relative;z-index:1}}
.hero{{min-height:92vh;display:grid;place-items:center;text-align:center;padding:110px 24px 60px}}
.kicker{{display:inline-block;padding:7px 14px;border-radius:999px;font-size:12.5px;letter-spacing:.14em;
text-transform:uppercase;color:var(--a2);border:1px solid var(--edge);
background:color-mix(in srgb,var(--ink) 6%,transparent);margin-bottom:26px}}
h1{{font-size:clamp(44px,8vw,104px);line-height:.98;margin:0;font-weight:850;letter-spacing:-.05em;
background:linear-gradient(100deg,var(--a1),var(--a2) 55%,var(--ink));
-webkit-background-clip:text;background-clip:text;color:transparent}}
.sub{{color:var(--soft);max-width:620px;font-size:18px;margin:26px auto 0}}
section{{padding:110px 0;position:relative;z-index:1}}
h2{{font-size:clamp(30px,4.6vw,52px);letter-spacing:-.04em;line-height:1.05;margin:0 0 16px;font-weight:800}}
.lead{{color:var(--soft);max-width:600px;font-size:18px;margin:0}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:22px;margin-top:38px}}
.card{{border-radius:22px;padding:26px 24px;border:1px solid var(--edge);
background:linear-gradient(160deg,color-mix(in srgb,var(--ink) 9%,transparent),color-mix(in srgb,var(--ink) 3%,transparent));
backdrop-filter:blur(12px);transition:transform .45s cubic-bezier(.16,1,.3,1),border-color .45s}}
.card:hover{{transform:translateY(-6px);border-color:color-mix(in srgb,var(--a2) 55%,transparent)}}
.card h3{{margin:0 0 8px;font-size:19px;letter-spacing:-.01em}}
.card p{{margin:0;color:var(--soft);font-size:15px}}
.stage{{margin-top:38px;border-radius:28px;overflow:hidden;border:1px solid var(--edge);
background:radial-gradient(120% 100% at 50% 0%,color-mix(in srgb,var(--ink) 5%,transparent),transparent)}}
.stage svg{{display:block;width:100%;height:auto}}
footer{{padding:30px 0 80px;text-align:center;color:var(--soft);font-size:14px;position:relative;z-index:1}}
.rev{{opacity:0;transform:translateY(36px);animation:rise .9s cubic-bezier(.16,1,.3,1) forwards}}
@keyframes rise{{to{{opacity:1;transform:none}}}}
@supports (animation-timeline: view()){{
.rev{{animation:rise .9s cubic-bezier(.16,1,.3,1) both;animation-timeline:view();animation-range:entry 0% entry 60%}}
}}
@media (prefers-reduced-motion: reduce){{.rev,.sky{{animation:none}}.rev{{opacity:1;transform:none}}}}
"""


def _section_html(section: dict[str, Any]) -> str:
    kind = section["kind"]
    heading = escape(section.get("heading", ""))
    text = escape(section.get("text", ""))
    out = [f"<section><div class='wrap rev'>"]
    if heading:
        out.append(f"<h2>{heading}</h2>")
    if text:
        out.append(f"<p class='lead'>{text}</p>")
    if kind == "cards":
        out.append("<div class='cards'>")
        for item in section["items"]:
            out.append(
                f"<div class='card'><h3>{escape(item['title'])}</h3>"
                f"<p>{escape(item['text'])}</p></div>"
            )
        out.append("</div>")
    if kind == "scene":
        out.append(
            f"<div class='stage'>{to_svg(section['scene'], backdrop=False)}</div>"
        )
    out.append("</div></section>")
    return "".join(out)


def to_html(page: dict[str, Any]) -> str:
    """A whole web page holding the described page, with nothing fetched."""

    problems = check_page(page)
    if problems:
        raise ValueError("The page cannot be played: " + problems[0])
    brand = escape(page.get("brand", ""))
    kicker = escape(page.get("kicker", ""))
    heading = escape(page["heading"])
    sub = escape(page.get("sub", ""))
    parts = [
        "<!doctype html>\n<html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{escape(page['title'])}</title>"
        f"<style>{_css(page)}</style></head>\n<body>",
        "<div class='sky'></div>",
    ]
    if brand:
        parts.append(
            f"<nav><b>{brand}</b><a class='cta' href='#top'>Get started</a></nav>"
        )
    parts.append("<header class='hero' id='top'><div class='rev'>")
    if kicker:
        parts.append(f"<div class='kicker'>{kicker}</div>")
    parts.append(f"<h1>{heading}</h1>")
    if sub:
        parts.append(f"<p class='sub'>{sub}</p>")
    parts.append("</div></header>")
    for section in page.get("sections", []):
        parts.append(_section_html(section))
    parts.append(
        f"<footer>Made with {brand or 'Kosika'} - described in Kosika, generated as one file.</footer>"
    )
    parts.append("</body></html>\n")
    return "\n".join(parts)
