"""Build site/white.html: Kosika, drawn in white lines.

The page is a frame around a Kosika program. ``site/tools/white-page.kos``
computes and draws every figure with ``std/designs_plot.kos`` — the live
surfaces, the knot, the space-time cone, the curve with its derivative — and
works out every number in the answers table with the language's own methods.
This script runs that program and sets what it returns into a page whose whole
design is one rule: fine lines on a dark ground, and no ornament that is not
measured.

    python site/tools/build-white.py

No model is asked anything, so the page is identical on every build. It takes
a couple of minutes: the drawings are computed in Kosika, not in the browser.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kosika_page import ROOT, run_program  # noqa: E402

PROGRAM = ROOT / "site" / "tools" / "white-page.kos"
OUT = ROOT / "site" / "white.html"

STYLE = r"""
@font-face{font-family:Figtree;src:url(fonts/Figtree.ttf) format('truetype');font-weight:300 900;font-display:swap}

:root{
  --ground:#07080d;
  --ink:#f4f1ea;
  --dim:#9ba0b3;
  --faint:#6c7285;
  --line:rgba(244,241,234,.10);
  --line2:rgba(244,241,234,.22);
  --amber:#f5b942;
  --edge:clamp(18px,4.6vw,58px);
  color-scheme:dark;
}

*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
body{
  margin:0;background:var(--ground);color:var(--ink);
  font:300 16px/1.66 Figtree,system-ui,-apple-system,'Segoe UI',sans-serif;
  letter-spacing:.004em;overflow-x:hidden;
  -webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale;
}
::selection{background:rgba(245,185,66,.24);color:var(--ink)}
a{color:inherit}
img,svg,canvas{max-width:100%}
:focus-visible{outline:1px solid var(--amber);outline-offset:4px}

/* ── the drafting grid: six hairlines the whole page is set against ────── */
.grid{
  position:fixed;inset:0;display:grid;grid-template-columns:repeat(6,1fr);
  max-width:1360px;margin:0 auto;padding:0 var(--edge);
  pointer-events:none;z-index:0;
}
.grid i{border-left:1px solid rgba(244,241,234,.042)}
.grid i:last-child{border-right:1px solid rgba(244,241,234,.042)}
@media(max-width:900px){.grid{display:none}}

.scrollline{
  position:fixed;top:0;left:0;right:0;height:1px;z-index:9;
  background:var(--amber);opacity:.8;transform:scaleX(0);transform-origin:left;
}

.shell{max-width:1360px;margin:0 auto;padding-left:var(--edge);padding-right:var(--edge);position:relative;z-index:1}

/* ── the bar ───────────────────────────────────────────────────────────── */
.top{position:absolute;top:0;left:0;right:0;z-index:4}
.top .shell{display:flex;align-items:center;justify-content:space-between;gap:20px;padding-top:24px;padding-bottom:20px}
.brand{display:flex;align-items:center;gap:11px;text-decoration:none;font-weight:600;font-size:15px;letter-spacing:-.012em}
.brand img{width:27px;height:27px;border-radius:8px;display:block}
.brand small{font-weight:400;font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--faint);margin-left:2px}
.nav{display:flex;align-items:center;gap:clamp(14px,2.2vw,30px)}
.nav a{text-decoration:none;color:var(--dim);font-size:13.5px;position:relative;padding:2px 0}
.nav a::after{content:"";position:absolute;left:0;right:0;bottom:-3px;height:1px;background:currentColor;transform:scaleX(0);transform-origin:left;transition:transform .5s cubic-bezier(.22,.68,.16,1)}
.nav a:hover{color:var(--ink)}
.nav a:hover::after{transform:scaleX(1)}
.nav a.go{border:1px solid var(--line2);border-radius:999px;padding:9px 17px;color:var(--ink);font-size:12.5px;transition:border-color .4s,color .4s}
.nav a.go::after{display:none}
.nav a.go:hover{border-color:var(--amber);color:var(--amber)}
@media(max-width:680px){.nav a:not(.go){display:none}}

/* ── hero ──────────────────────────────────────────────────────────────── */
.hero{min-height:100svh;display:flex;flex-direction:column;justify-content:center;padding-top:104px}
.hero .shell{
  display:grid;grid-template-columns:minmax(0,1.04fr) minmax(0,.96fr);
  gap:clamp(26px,5vw,72px);align-items:center;width:100%;
}
@media(max-width:960px){
  .hero{min-height:0;padding-top:112px}
  .hero .shell{grid-template-columns:1fr;gap:38px}
}

.eyebrow{
  display:flex;align-items:center;gap:11px;margin:0 0 26px;
  font:600 10px/1 ui-monospace,'SFMono-Regular',Consolas,monospace;
  letter-spacing:.32em;text-transform:uppercase;color:var(--faint);
}
.eyebrow i{display:block;width:28px;height:1px;background:var(--amber);flex:none}
.eyebrow em{font-style:normal;color:var(--dim)}

h1{
  margin:0;font-weight:300;font-size:clamp(39px,6.6vw,90px);
  line-height:.98;letter-spacing:-.046em;text-wrap:balance;
}
h1 .soft{color:var(--faint)}
h1 .under{position:relative;white-space:nowrap}
h1 .under::after{
  content:"";position:absolute;left:0;right:0;bottom:.08em;height:1px;
  background:linear-gradient(90deg,var(--amber),rgba(245,185,66,0));
  transform:scaleX(0);transform-origin:left;
  animation:rule 1.6s cubic-bezier(.22,.68,.16,1) .7s forwards;
}
@keyframes rule{to{transform:scaleX(1)}}

.lead{color:var(--dim);font-size:clamp(15.5px,1.1vw,17px);line-height:1.74;max-width:53ch;margin:30px 0 0}
.lead b{color:var(--ink);font-weight:500}

.acts{display:flex;align-items:center;gap:clamp(18px,2.4vw,30px);margin-top:34px;flex-wrap:wrap}
.act{
  display:inline-flex;align-items:center;gap:10px;text-decoration:none;
  font-size:14px;letter-spacing:.005em;color:var(--ink);
  padding-bottom:7px;border-bottom:1px solid var(--line2);
  transition:border-color .45s,color .45s;
}
.act i{font-style:normal;font-size:12px;transform:translateY(-1px);transition:transform .45s}
.act:hover{border-color:var(--amber);color:var(--amber)}
.act:hover i{transform:translateY(3px)}
.act.quiet{color:var(--dim);border-bottom-color:var(--line)}
.act.quiet:hover{color:var(--ink);border-bottom-color:var(--line2)}

/* the drawing in the hero, framed the way a plate is framed */
.hero-art{position:relative;padding-top:15px;padding-bottom:13px;border-top:1px solid var(--line2);border-bottom:1px solid var(--line)}
.tick{position:absolute;width:8px;height:8px;border:0 solid var(--line2);pointer-events:none}
.tick.tl{top:-1px;left:0;border-top-width:1px;border-left-width:1px}
.tick.tr{top:-1px;right:0;border-top-width:1px;border-right-width:1px}
.tick.bl{bottom:-1px;left:0;border-bottom-width:1px;border-left-width:1px}
.tick.br{bottom:-1px;right:0;border-bottom-width:1px;border-right-width:1px}
.cap{
  display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;
  font:11px/1.6 ui-monospace,'SFMono-Regular',Consolas,monospace;
  letter-spacing:.03em;color:var(--faint);margin:11px 0 0;
}
.cap code{color:var(--dim);overflow-wrap:anywhere}

.hero-foot{margin-top:auto;border-top:1px solid var(--line)}
.hero-foot .shell{
  display:flex;gap:clamp(16px,3.4vw,46px);flex-wrap:wrap;
  padding-top:17px;padding-bottom:19px;
  font:600 9.5px/1 ui-monospace,'SFMono-Regular',Consolas,monospace;
  letter-spacing:.24em;text-transform:uppercase;color:var(--faint);
}
.hero-foot .r{margin-left:auto}

/* ── a section ─────────────────────────────────────────────────────────── */
.sec{border-top:1px solid var(--line);padding:clamp(66px,8.4vw,124px) 0 0}
.sec-head{
  display:grid;grid-template-columns:clamp(42px,7vw,118px) minmax(0,1fr);
  gap:clamp(8px,2vw,26px);align-items:start;margin-bottom:clamp(30px,4.4vw,56px);
}
.sec-n{font:600 10px/2 ui-monospace,'SFMono-Regular',Consolas,monospace;letter-spacing:.2em;color:var(--amber)}
.sec-n::after{content:"";display:block;width:14px;height:1px;background:var(--line2);margin-top:10px}
h2{margin:0;font-weight:300;font-size:clamp(25px,3.1vw,44px);line-height:1.08;letter-spacing:-.038em;max-width:24ch;text-wrap:balance}
h2 .soft{color:var(--faint)}
.sub{color:var(--dim);font-size:15px;line-height:1.74;max-width:58ch;margin:18px 0 0}
.sub b{color:var(--ink);font-weight:500}

/* ── figures ───────────────────────────────────────────────────────────── */
.figs{display:grid;gap:clamp(18px,2.6vw,36px)}
.figs--2{grid-template-columns:1.55fr 1fr;align-items:start}
.figs--2 .wfig-media{height:clamp(300px,29vw,430px);display:flex;align-items:center}
.figs--2 .wfig-media .pl-pair{width:100%;align-items:center}
.figs--2 .wfig-media>.pl-live{width:100%;height:100%;display:flex;flex-direction:column}
.figs--2 .wfig-media>.pl-live canvas{width:100%;height:calc(100% - 34px);object-fit:contain}
.figs--3{grid-template-columns:repeat(3,minmax(0,1fr))}
@media(max-width:940px){
  .figs--3,.figs--2{grid-template-columns:minmax(0,1fr)}
  .figs--2 .wfig-media{height:auto}
  .figs--2 .wfig-media>.pl-live{height:auto}
  .figs--2 .wfig-media>.pl-live canvas{height:auto}
}

.wfig{margin:0;display:flex;flex-direction:column}
.figs .wfig:nth-child(2){transition-delay:.1s}
.figs .wfig:nth-child(3){transition-delay:.2s}

.wfig-media{position:relative;background:#07080d;border:1px solid var(--line);overflow:hidden}
.wfig-media canvas,.wfig-media svg{display:block;width:100%;height:auto}
.wfig--paper .wfig-media{aspect-ratio:4/3}
.wfig--paper .wfig-media svg{height:100%}
.wfig--live .wfig-media canvas{cursor:grab;touch-action:none}
.wfig--live .wfig-media canvas:active{cursor:grabbing}

.wfig figcaption{padding:15px 0 0}
.wfig .kind{display:block;font:600 9px/1 ui-monospace,'SFMono-Regular',Consolas,monospace;letter-spacing:.26em;text-transform:uppercase;color:var(--amber);margin-bottom:9px}
.wfig h3{margin:0;font-weight:400;font-size:16.5px;letter-spacing:-.012em;line-height:1.3}
.wfig .formula{display:block;font:11.5px/1.64 ui-monospace,'SFMono-Regular',Consolas,monospace;color:var(--dim);margin-top:7px;overflow-wrap:anywhere}
.wfig ul{list-style:none;margin:13px 0 0;padding:0;color:var(--faint);font-size:12.5px;line-height:1.62}
.wfig li{position:relative;padding-left:15px;margin-bottom:6px}
.wfig li::before{content:"";position:absolute;left:0;top:.66em;width:7px;height:1px;background:var(--line2)}
.wfig .call{display:block;margin-top:14px;padding-top:11px;border-top:1px solid var(--line);font:11px/1.55 ui-monospace,'SFMono-Regular',Consolas,monospace;color:var(--faint);overflow-wrap:anywhere}
.wfig .bad{margin:10px 0 0;font-size:12.5px;color:#e8838f}

/* the live canvas controls, which Kosika draws with the figure */
.pl-live{position:relative;background:#07080d}
.pl-pair{display:grid;grid-template-columns:1.7fr 1fr;gap:16px;align-items:center}
@media(max-width:760px){.pl-pair{grid-template-columns:1fr}}
.pl-live canvas{outline:0}
.pl-ctl{display:flex;align-items:center;gap:8px;padding:8px 11px;border-top:1px solid var(--line);flex-wrap:wrap;font-size:0}
.pl-ctl span{color:var(--faint);font:9px ui-monospace,Consolas,monospace;letter-spacing:.18em;text-transform:uppercase;margin-right:auto}
.pl-ctl button{
  font:600 9px ui-monospace,Consolas,monospace;letter-spacing:.16em;text-transform:uppercase;
  color:var(--dim);background:none;border:1px solid var(--line);border-radius:999px;
  padding:5px 11px;min-height:28px;cursor:pointer;transition:color .3s,border-color .3s;
}
.pl-ctl button:hover{color:var(--ink);border-color:var(--line2)}

/* the pen on the paper drawings */
.pl-svg .pl-draw{stroke-dasharray:6000;stroke-dashoffset:6000;animation:pen 2.6s ease-out forwards}
@keyframes pen{to{stroke-dashoffset:0}}
.pl-svg .pl-fade{opacity:0;animation:fade .9s ease-out forwards}
@keyframes fade{to{opacity:1}}
.pl-svg .pl-stream{animation:stream 1.8s linear infinite}
@keyframes stream{to{stroke-dashoffset:-24}}
@media(prefers-reduced-motion:reduce){
  .pl-svg .pl-draw{animation:none;stroke-dashoffset:0}
  .pl-svg .pl-fade{animation:none;opacity:1}
  .pl-svg .pl-stream{animation:none}
  .pl-svg .pl-move{display:none}
}

/* ── exact answers ─────────────────────────────────────────────────────── */
.facts{margin:0;border-top:1px solid var(--line2)}
.fact{
  display:grid;grid-template-columns:clamp(96px,12vw,158px) minmax(0,1fr) auto;
  gap:clamp(10px,2vw,26px);align-items:baseline;
  padding:19px 0;border-bottom:1px solid var(--line);
}
.fact dt{font:600 9px ui-monospace,'SFMono-Regular',Consolas,monospace;letter-spacing:.22em;text-transform:uppercase;color:var(--amber)}
.fact dd{margin:0}
.fact .q{color:var(--dim);font-size:14.5px}
.fact .a{font:400 clamp(15px,1.5vw,19px)/1.35 ui-monospace,'SFMono-Regular',Consolas,monospace;letter-spacing:-.012em;text-align:right;color:var(--ink)}
@media(max-width:700px){
  .fact{grid-template-columns:1fr;gap:5px}
  .fact .a{text-align:left;margin-top:4px}
}

/* ── the index ─────────────────────────────────────────────────────────── */
.cat{list-style:none;margin:0;padding:0;border-top:1px solid var(--line2)}
.cat li{
  display:grid;grid-template-columns:clamp(96px,11vw,140px) minmax(0,1fr) auto;
  gap:clamp(10px,2vw,26px);align-items:baseline;
  padding:12px 0;border-bottom:1px solid var(--line);
}
.cat b{font:600 11.5px ui-monospace,'SFMono-Regular',Consolas,monospace;letter-spacing:.02em;color:var(--ink)}
.cat span{color:var(--faint);font-size:12.5px;line-height:1.5}
.cat code{justify-self:end;font:10.5px ui-monospace,Consolas,monospace;color:var(--faint);white-space:nowrap}
@media(max-width:820px){
  .cat li{grid-template-columns:1fr;gap:3px}
  .cat code{justify-self:start;white-space:normal;overflow-wrap:anywhere}
}

/* ── how it is made ────────────────────────────────────────────────────── */
.how{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.08fr);gap:clamp(30px,5vw,72px)}
.how>*{min-width:0}
@media(max-width:900px){.how{grid-template-columns:minmax(0,1fr)}}

.steps{list-style:none;margin:0;padding:0;counter-reset:s}
.steps li{
  counter-increment:s;position:relative;margin-left:7px;
  padding:0 0 24px 34px;border-left:1px solid var(--line);
  color:var(--dim);font-size:14.5px;line-height:1.72;
}
.steps li:last-child{border-left-color:transparent;padding-bottom:0}
.steps li::before{
  content:counter(s,decimal-leading-zero);position:absolute;left:-1px;top:-2px;
  transform:translateX(-50%);padding:0 7px;background:var(--ground);
  font:600 9px ui-monospace,Consolas,monospace;letter-spacing:.14em;color:var(--amber);
}
.steps b{color:var(--ink);font-weight:500}
.steps code{font:11.5px ui-monospace,Consolas,monospace;color:var(--dim)}

pre{
  margin:0;min-width:0;max-width:100%;border:1px solid var(--line);background:rgba(244,241,234,.014);
  padding:22px 24px;overflow:auto;
  font:12px/1.78 ui-monospace,'SFMono-Regular',Consolas,monospace;color:var(--dim);
  tab-size:2;
}
pre .c{color:var(--faint)}
pre .k{color:#a993ff}
pre .s{color:var(--amber)}
pre .w{color:var(--ink)}

.hash{
  margin:clamp(46px,6vw,76px) 0 0;padding-top:17px;border-top:1px solid var(--line);
  font:11px/1.7 ui-monospace,'SFMono-Regular',Consolas,monospace;color:var(--faint);
  overflow-wrap:anywhere;
}
.hash code{color:var(--dim)}

/* ── foot ──────────────────────────────────────────────────────────────── */
footer{border-top:1px solid var(--line);margin-top:clamp(66px,8.4vw,120px)}
footer .shell{display:flex;align-items:center;gap:24px;flex-wrap:wrap;justify-content:space-between;padding-top:30px;padding-bottom:58px}
footer p{margin:0;color:var(--faint);font-size:12.5px;max-width:46ch;line-height:1.7}
footer nav{display:flex;gap:20px;flex-wrap:wrap}
footer nav a{color:var(--dim);text-decoration:none;font-size:12.5px}
footer nav a:hover{color:var(--ink)}

/* ── arrival ───────────────────────────────────────────────────────────── */
.rise{opacity:0;transform:translateY(16px);transition:opacity .95s cubic-bezier(.22,.68,.16,1),transform .95s cubic-bezier(.22,.68,.16,1)}
.rise.in{opacity:1;transform:none}
.d1{transition-delay:.08s}
.d2{transition-delay:.16s}
.d3{transition-delay:.24s}
@media(prefers-reduced-motion:reduce){
  .rise{opacity:1;transform:none;transition:none}
  html{scroll-behavior:auto}
  h1 .under::after{animation:none;transform:scaleX(1)}
}
"""

CODE = r"""<pre><span class="c">// std/designs_plot.kos — the hidden-line pass</span>
<span class="k">let</span> x1 = x * cy - y * sy
<span class="k">let</span> y1 = x * sy + y * cy
<span class="k">let</span> up = z * cp + y1 * sp
<span class="k">let</span> depth = y1 * cp - z * sp
<span class="k">let</span> f = <span class="s">4</span> / (<span class="s">4</span> + depth)

<span class="c">// far faces first, each one filled with the ground</span>
<span class="c">// colour and outlined in white, so a near face covers</span>
<span class="c">// what lies behind it — the way paper does it</span>
items = items.append({
  key: <span class="s">0</span> - depth,
  svg: f&quot;&lt;polygon points=&quot;{pts}&quot; fill=&quot;<span class="s">#07080d</span>&quot;
       stroke=&quot;<span class="s">#f4f1ea</span>&quot; stroke-width=&quot;.7&quot;/&gt;&quot;
})</pre>"""


def render(made: dict) -> str:
    live = "\n        ".join(made["live"])
    paper = "\n        ".join(made["paper"])
    facts = "\n          ".join(made["facts"])
    catalogue = "\n          ".join(made["catalogue"])

    return (
        '<!doctype html>\n<html lang="en">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>Kosika — mathematics drawn in white lines</title>\n"
        '<meta name="description" content="Surfaces, space-time, a knot and the curves on paper: every point on this page was computed by Kosika, from a formula, with no model asked anything.">\n'
        '<meta name="theme-color" content="#07080d">\n'
        '<meta property="og:title" content="Kosika — mathematics drawn in white lines">\n'
        '<meta property="og:description" content="Every line on this page was computed by Kosika. One program, twenty drawings, no model calls.">\n'
        '<meta property="og:type" content="website">\n'
        '<link rel="icon" href="assets/mark.svg" type="image/svg+xml">\n'
        '<link rel="preload" href="fonts/Figtree.ttf" as="font" type="font/ttf" crossorigin>\n'
        "<style>" + STYLE + "</style>\n"
        "</head>\n<body>\n"
        '<div class="grid" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i></div>\n'
        '<div class="scrollline" id="scrollline" aria-hidden="true"></div>\n'
        '<header class="top"><div class="shell">\n'
        '  <a class="brand" href="index.html"><img src="assets/mark.svg" alt="" width="27" height="27">Kosika <small>Studio</small></a>\n'
        '  <nav class="nav">\n'
        '    <a href="maths.html">Maths</a>\n'
        '    <a href="designs.html">Designs</a>\n'
        '    <a href="science.html">Science</a>\n'
        '    <a href="index.html">Home</a>\n'
        '    <a class="go" href="index.html#start">Get started</a>\n'
        "  </nav>\n"
        "</div></header>\n"
        "<main>\n"
        "<!-- ── the hero ────────────────────────────────────────────────── -->\n"
        '<section class="hero">\n'
        '  <div class="shell">\n'
        '    <div class="hero-copy">\n'
        '      <p class="eyebrow rise"><i></i>Kosika Maths <em>&#215;</em> Kosika Designs</p>\n'
        '      <h1 class="rise d1">Mathematics,<br><span class="soft">drawn in</span><br><span class="under">white lines.</span></h1>\n'
        '      <p class="lead rise d2">Every point on this page was computed by Kosika from a formula &#8212; its own arithmetic, derivatives taken by rule, Simpson&#8217;s rule for the areas. Hidden lines are not a shader but a painter&#8217;s pass: each face filled with the ground colour before the one in front. <b>No model was asked for a single point.</b></p>\n'
        '      <div class="acts rise d3">\n'
        '        <a class="act" href="#models">See the drawings <i>&#8595;</i></a>\n'
        '        <a class="act quiet" href="#how">How it is made</a>\n'
        "      </div>\n"
        "    </div>\n"
        '    <div class="hero-art rise d2">\n'
        '      <span class="tick tl"></span><span class="tick tr"></span><span class="tick bl"></span><span class="tick br"></span>\n'
        '      <div class="wfig-media">' + made["hero"] + "</div>\n"
        '      <p class="cap"><code>'
        + made["heroCall"]
        + "</code><span>drag to turn &#183; scroll to zoom</span></p>\n"
        "    </div>\n"
        "  </div>\n"
        '  <div class="hero-foot"><div class="shell">\n'
        "    <span>"
        + str(made["count"])
        + " drawings</span><span>zero model calls</span><span>one program</span>\n"
        '    <span class="r">kosika 0.1 &#183; white lines</span>\n'
        "  </div></div>\n"
        "</section>\n"
        "<!-- ── 01 the models ───────────────────────────────────────────── -->\n"
        '<section class="sec" id="models"><div class="shell">\n'
        '  <div class="sec-head rise">\n'
        '    <span class="sec-n">01</span>\n'
        "    <div>\n"
        '      <h2>The third dimension, <span class="soft">drawn as lines.</span></h2>\n'
        '      <p class="sub">A surface becomes a grid of quads, projected, sorted by depth and outlined in white. Turn one and the rotation, the sort and the hidden-line pass all run in the engine &#8212; not in your browser. Nothing is textured, nothing is shaded, nothing is guessed.</p>\n'
        "    </div>\n"
        "  </div>\n"
        '  <div class="figs figs--2">\n'
        "        " + live + "\n"
        "  </div>\n"
        "</div></section>\n"
        "<!-- ── 02 on paper ─────────────────────────────────────────────── -->\n"
        '<section class="sec" id="paper"><div class="shell">\n'
        '  <div class="sec-head rise">\n'
        '    <span class="sec-n">02</span>\n'
        "    <div>\n"
        '      <h2>The pen first, <span class="soft">then the point.</span></h2>\n'
        '      <p class="sub">On paper Kosika draws with a pen: the curve is stroked in, a tangent turns with an amber point as it travels, and the Taylor polynomials of <code>sin(x)</code> arrive one order at a time. Ask your system for less motion and you get the finished drawing instead.</p>\n'
        "    </div>\n"
        "  </div>\n"
        '  <div class="figs figs--3">\n'
        "        " + paper + "\n"
        "  </div>\n"
        "</div></section>\n"
        "<!-- ── 03 exact answers ────────────────────────────────────────── -->\n"
        '<section class="sec" id="answers"><div class="shell">\n'
        '  <div class="sec-head rise">\n'
        '    <span class="sec-n">03</span>\n'
        "    <div>\n"
        '      <h2>Six answers, <span class="soft">worked out here.</span></h2>\n'
        '      <p class="sub">The numbers below are not a model&#8217;s recollection. Each one is returned by a method on the language: <code>sqrt</code>, <code>power</code>, <code>solve</code>, <code>mean</code>, <code>shortest_path</code> — the same answer on every machine, on every rebuild.</p>\n'
        "    </div>\n"
        "  </div>\n"
        '  <dl class="facts rise">\n'
        "          " + facts + "\n"
        "  </dl>\n"
        "</div></section>\n"
        "<!-- ── 04 the index ────────────────────────────────────────────── -->\n"
        '<section class="sec" id="library"><div class="shell">\n'
        '  <div class="sec-head rise">\n'
        '    <span class="sec-n">04</span>\n'
        "    <div>\n"
        "      <h2>"
        + str(made["count"])
        + ' drawings. <span class="soft">One library.</span></h2>\n'
        '      <p class="sub">This list is not typed into the page: it is <code>pl_catalogue()</code>, read at build time from the library itself. Any agent that can call one function can ask for any of them.</p>\n'
        "    </div>\n"
        "  </div>\n"
        '  <ol class="cat rise">\n'
        "          " + catalogue + "\n"
        "  </ol>\n"
        "</div></section>\n"
        "<!-- ── 05 how ──────────────────────────────────────────────────── -->\n"
        '<section class="sec" id="how"><div class="shell">\n'
        '  <div class="sec-head rise">\n'
        '    <span class="sec-n">05</span>\n'
        "    <div>\n"
        '      <h2>The picture <span class="soft">is the program.</span></h2>\n'
        '      <p class="sub">There is no drawing tool behind this page, and no image files. One checked Kosika program asked the library for six figures and returned the page&#8217;s fragments; this file only sets them.</p>\n'
        "    </div>\n"
        "  </div>\n"
        '  <div class="how">\n'
        '    <ol class="steps rise">\n'
        "      <li><b>Ask in Kosika.</b> <code>pl_for(&quot;space-time with the light cone&quot;)</code> reads the ask, picks the drawing and returns a figure: its title, its formula in MathML, the SVG, a canvas, and the notes that say what was computed.</li>\n"
        "      <li><b>Compute every point.</b> The library evaluates the formula itself, projects it through its own view, and sorts the faces far to near. A point it cannot compute — a pole, a logarithm of a negative — is left out of the line and named, never filled in.</li>\n"
        "      <li><b>Hide what is behind.</b> Each face is painted in the ground colour and outlined in white before the next one is drawn, so nearer faces cover them. That one pass is the whole of the depth buffer, and it is why the lines read as a drawing.</li>\n"
        "      <li><b>Set the page.</b> A builder writes the fragments into <code>site/white.html</code>. Rebuild and the same lines come back, in the same place: the program is the source of the picture, and the page prints its hash.</li>\n"
        "    </ol>\n"
        '    <div class="rise d1">' + CODE + "</div>\n"
        "  </div>\n"
        "  " + made["note"] + "\n"
        "</div></section>\n"
        "</main>\n"
        '<footer><div class="shell">\n'
        "  <p>Kosika is a language for agents that show their work. The drawings here are its mathematics, and the page is one of its programs.</p>\n"
        '  <nav><a href="index.html">Home</a><a href="maths.html">Maths</a><a href="designs.html">Designs</a><a href="index.html#start">Start</a><a href="#top">Top</a></nav>\n'
        "</div></footer>\n"
        "<script>(function(){\n"
        "  var items = document.querySelectorAll('.rise');\n"
        "  if (!('IntersectionObserver' in window)) { items.forEach(function(el){ el.classList.add('in'); }); return; }\n"
        "  var io = new IntersectionObserver(function(entries){\n"
        "    entries.forEach(function(e){ if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });\n"
        "  }, {rootMargin:'0px 0px -8% 0px', threshold:0.08});\n"
        "  items.forEach(function(el){ io.observe(el); });\n"
        "  var line = document.getElementById('scrollline');\n"
        "  if (line) {\n"
        "    var tick = false;\n"
        "    function draw(){\n"
        "      var h = document.documentElement;\n"
        "      var max = h.scrollHeight - window.innerHeight;\n"
        "      var p = max > 0 ? h.scrollTop / max : 0;\n"
        "      line.style.transform = 'scaleX(' + p + ')';\n"
        "      tick = false;\n"
        "    }\n"
        "    window.addEventListener('scroll', function(){ if (!tick) { tick = true; requestAnimationFrame(draw); } }, {passive:true});\n"
        "    draw();\n"
        "  }\n"
        "})();</script>\n"
        "</body>\n</html>\n"
    )


def main() -> int:
    made = run_program(PROGRAM)
    page = render(made)
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print(
        f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size:,} bytes), "
        f"{len(made['live'])} live models, {len(made['paper'])} drawings on paper, "
        f"{len(made['facts'])} answers, {made['count']} in the index"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
