<p align="center">
  <img src="media/kosika-logo.png" alt="Kosika Studio" width="480">
</p>

# The Kosika website

**Live at <https://blackhole8080-darkmatter.github.io/kosika/>** — served by
GitHub Pages from this folder, on every push that touches it.

One self-contained page that says what Kosika and Kosika Studio are: a
language for agents whose programs are checked before they run, granted power
by power, and recorded run by run — and a Studio where you can read and replay
what happened without asking a model anything. Two more pages carry the new
platform work: **Kosika Designs** (`designs.html`, pictures that explain) and
**Kosika Maths** (`maths.html`, exact answers, graphs, and mathematics drawn in
white lines — surfaces, complex landscapes, space-time).

![The hero](shots/site-hero.jpg)

- `index.html` — the whole page. No build step, no dependencies, no network
  calls. The typeface (Figtree, SIL Open Font License — see
  `fonts/Figtree-OFL.txt`) is served from the same folder.
- `assets/site.css`, `assets/site.js` — the two worlds (ink screen, cream
  paper) and the motion.
- `assets/mark.svg` — the mark: a gold ring, a dot resting on it, and K from
  Figtree's own outline, so it needs no font to render. It is also the
  favicon.
- `media/` — the film, its poster, and the logo.

## What is on the page

| Section | What it does |
| --- | --- |
| The hero | The headline rises letter by letter while an orbit draws itself and a dot travels it. Behind it, the film's own run moves — silent, soft, four seconds mirrored. The floating chips are the language's words. |
| The film | *One Run, On Paper*, 18 seconds, with sound. |
| What it is | Four claims: checked, granted, recorded, replayable. |
| The run | A real recorded run, replayed by your scroll: the diagram lights up, the timeline scrubs, the clock ticks. |
| Studio | The window it was recorded in, with a recorded run inside it. |
| The paper file | The film's second half as a dossier — three stamped exhibits and Kosi, the clerk. |
| Start | Three commands, and the honest FAQ. |

## The two sub-pages

| Page | What it holds | How it is built |
| --- | --- | --- |
| `designs.html` | Kosika Designs: diagrams, animated illustrations, moving art, and 3D models drawn in white lines (a Klein bottle, a dodecahedron) you can turn | `site/tools/build-designs.py` through `std/designs.kos` (needs a free model), plus `site/tools/build-3d.py` |
| `maths.html` | Kosika Maths: eight exact answers, six white-line drawings, and the knowledge graph of the eleven maths skills | `site/tools/maths-page.kos` — the whole page is written by that Kosika program, no model |
| `white.html` | Kosika, drawn in white lines: a surface turning in the hero, space-time and a trefoil knot as live models, three drawings on paper, six exact answers, and the library's own index of all 21 drawings | `site/tools/white-page.kos` through `site/tools/build-white.py`, no model |
| `designs-board.html` | Kosika Designs, the drawing board: three white-line designs that carry their own checks, the four palettes, and what a colour becomes when it cannot be read | `site/tools/designs-board.kos` through `site/tools/build-designs-board.py`, no model |
| `science.html` | Kosika Science: two apparatuses through one record — the pendulum and the block on a ramp. Each carries its law as one expression worked by `std/math.kos`, its 3D bench from `std/software.kos`, which is also the lab (four settings Kosika measured, picked by the reader) beside two measured sweeps, a chalkboard on the pendulum from `std/designs.kos`, and a notebook that replays to the same four decimals. A gadget is data (`sx_gadget`), so the table, the chart and the notebook are written once: the ramp adds its law and its measurement, not a second page | `site/tools/science-page.kos` through `site/tools/build-science.py`, no model |

### The house style

Every page and design surface made from here on is drafted in the format of
`white.html`: a dark ground, hairlines instead of boxes, type at weight 300 with
one warm accent, and every figure printing the call that drew it.

- **`std/house.kos`** is the format as code: `hs_css()` for a whole page,
  `hs_css_embed(scope)` for a block set inside a page that has its own chrome,
  then `hs_page`, `hs_section` -- and `hs_section_named` for a section a page
  links to by name -- `hs_band` for the line of checks under the hero,
  `hs_figure`, `hs_figures`, `hs_kv`, `hs_notes`, `hs_data_table` for a table of
  data (`std/table.kos`), `hs_link` and `hs_link_go` for the page you are on.
- **The chrome is called, not copied**: `hs_page` draws the fixed grid, the bar,
  the hero, the band and the foot, and a page supplies only its nav, its band's
  wording and its sections. `software.html` and `software-build.html` differ in
  their benches alone, because both ask the same helper.
- **Tokens**: ground `#07080d`, ink `#f4f1ea`, dim `#9ba0b3`, faint `#6c7285`,
  amber `#f5b942`, hairlines `rgba(244,241,234,.10)` and `.22`, Figtree at
  weight 300, edges `clamp(18px,4.6vw,58px)`.
- **Rules**: no fill except the ground and the accent; one hairline weight; no
  radius or shadow on a plate; headings at weight 300 with a dim second half;
  machine text in mono with wide tracking; sections numbered `01`, `02`, and a
  figure's caption names its kind, its title, its readings, its notes and the
  call that made it.

`white.html` is the reference; `designs-board.html`, `software.html`,
`software-build.html` and `maths.html` are the pages built this way, and the
designs page carries the same style scoped to its block. Each calls `hs_page`
for its chrome -- grid, bar, hero, band, foot -- and keeps only the stylesheet
its own drawings need: `sw_style` for the benches, `mp_css` for the plots.

### Kosika Maths

The page is not a template with numbers filled in. `site/tools/maths-page.kos`
builds the whole document:

- **The facts.** Square roots, a sphere's volume, a slope, a determinant, a
  matrix solve, an expected value, a shortest path and a component count — all
  from the language's own methods on real inputs. The same page comes back
  every time.
- **The graph.** Eleven maths areas and nineteen handoffs, handed to
  `std/designs_draw.kos`, which positions every node by its own force rule,
  routes every arrow and writes the sentences that light the nodes they are
  about. The frame around it is fitted to the drawing after it loads, because
  the drawing's height depends on the reader's width.
- **The drawings.** Six of the twenty-two figures in `std/designs_plot.kos` —
  mathematics drawn the way a blackboard would: thin white lines on a dark
  ground, one amber line for the thing to look at, and the formula above it in
  MathML. `z = sin(x)·cos(y)` as a surface with its hidden lines removed,
  `|f(z)|` for `1/(z²+1)` as a landscape, space-time with its light cone (each
  live: drag to turn, scroll to zoom), then `f(x) = sin(x)/x` with its
  derivative, the Taylor polynomials of `sin(x)`, and the `z²` complex map as
  plain SVG that draws itself and walks an amber point along the curve.

  Nothing is guessed: a point Kosika cannot compute (a division by zero, the
  log of a negative) is left out of the line. `pl_catalogue()` lists every
  drawing at run time.

  Each figure prints, under its notes, the exact Kosika call that drew it
  (`pl_surface("sin(x)*cos(y)", 3)`), and the footer prints the hash of the
  program that made the call.

```text
python site/tools/build-maths.py     # writes site/maths.html (~2 min, no model)
```

`kosika test` gives a run 10,000 function calls, which draws one group of
figures and not all six, so the tests check the live 3D views and the paper
drawings separately. The builder runs with the largest budget the language
allows (1,000,000), which is why the whole page can be drawn in one run.

### The white-line page

`white.html` is the site at its most literal: fine white lines on the dark
ground, and nothing on it that Kosika did not compute.

- **The hero** is `pl_surface("sin(x)*cos(y)", 3)`, live — drag it and the
  rotation, the depth sort and the hidden-line pass all run in the engine.
- **Two models** — space-time with its light cone, and a trefoil knot drawn as
  a tube that does not twist — sit beside three drawings on paper: `sin(x)/x`
  with its derivative and turning points, the Taylor polynomials of `sin(x)`,
  and the polar curve `r = cos(4θ)`.
- **Six answers** are worked out in the same run by the language's own
  methods: `sqrt`, `power`, `solve`, `mean`, `shortest_path`.
- **The index** of all 21 drawings is `pl_catalogue()`, read at build time,
  so the list cannot drift from the library.
- The line under the drawings prints the program's hash, so the page can be
  checked against the program that made it.

```text
python site/tools/build-white.py     # writes site/white.html (~2 min, no model)
```

### 3D models on the other two pages

`site/tools/designs-3d.kos` asks `std/designs_plot.kos` for a Klein bottle and a
dodecahedron, and `site/tools/build-3d.py` fills the
`<!-- 3d:begin -->…<!-- 3d:end -->` region of `designs.html` with both. The home
page's region gets the space-time cone instead, so the home page shows a
different model rather than downloading the Klein bottle a second time. Each
figure carries the Kosika call that drew it; the line under the figures carries
the program's hash, which `site/tools/kosika_page.py` fills in from the run that
made the page. `build-designs.py` puts the designs page's section back whenever
it redraws the page, so the two never drift.

Every live canvas stops turning while it is scrolled out of view — an
`IntersectionObserver` on each one — and never starts turning when the reader
has asked for less motion. The 2D drawings obey the same preference: no pen
stroke, no walking point, just the finished drawing.

```text
python site/tools/build-3d.py        # designs.html and index.html, no model
```

### The white-line library

`kosika/std/designs_plot.kos` is Kosika's maths drawing library — `pl_curve`,
`pl_taylor`, `pl_integral`, `pl_polar`, `pl_param`, `pl_flow`, `pl_complex`,
`pl_modulus`, `pl_surface`, `pl_spacetime`, `pl_twins`, `pl_well`, and through
`pl_for` a named shape, knot, implicit surface, solid of revolution or Platonic
solid. Its guide is `docs/KOSIKA_MATH_DRAWINGS.md`. Both engines carry the same
copy (`kosika/std/` and `native/std/`), and `tests/test_std_parity.py` holds
them to it.

![The film](shots/site-film.jpg)

![The run, scrubbed](shots/site-run.jpg)

![The paper file](shots/site-paper.jpg)

## The loop in the hero

The hero plays the film itself, not a second animation: a two-second slice of the
running timeline (5.15s–7.15s), cropped past the recording's clock, soft-focused
and masked, at 22% over the ink. It is mirrored into a four-second loop, so the
clips fill the lanes and then empty them — no cut, no jump back.

```text
# 1. the slice, from the composition
node film/render.mjs --from 5.15 --to 7.15 --fps 30 --crf 24 --out /tmp/hero-run.mp4

# 2. crop the clock out, mirror it into a loop
ffmpeg -i /tmp/hero-run.mp4 -filter_complex \
  "[0:v]crop=1380:520:530:295,scale=1280:482,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1[o]" \
  -map "[o]" -c:v libx264 -preset slow -crf 24 -pix_fmt yuv420p -movflags +faststart -an \
  media/kosika-hero-loop.mp4
```

140 KB, no audio track at all. It pauses when the hero leaves the viewport, is
hidden under `prefers-reduced-motion`, and is not served to phones at all.

## The film in the middle

**One Run, On Paper** is the page's centrepiece and it is code. One HTML file
draws every frame from a single number: at time `t`, the same canvas is
produced on your screen as in the encoder. There is no footage and no video
model.

- `film/index.html` — the composition. `render(t)` is the whole film; open it
  with `?t=11.9` to see one frame, or `?play` to watch it loop.
- `film/render.mjs` — the renderer: a headless browser seeks the page frame
  by frame, crops the canvas, averages 180°-shutter subframes in place, and
  pipes them to ffmpeg.
- `film/score.py` — the score, synthesised from the same timeline: one room,
  a low bed, three paper thuds, one bell.

The beats:

| Time | On screen | What carries over |
| --- | --- | --- |
| 0.00 | a resting dot in the dark | the dot |
| 1.00 | the dot draws its own orbit | the ring is an iris |
| 4.60 | the run: lanes, playhead, clips | the playhead is the dot |
| 7.20 | halftone dot wipe | the playhead's dot seeds the wipe |
| 7.35 | a case file: three exhibits, stamped | the paper |
| 13.40 | pull back: one file of many | the desk is paper too |
| 15.30 | the wordmark, and the period | the period is the dot |

![Six frames from the finished cut](shots/film-contact-sheet.jpg)

Rendering it again:

```text
node tools/serve.mjs 8099
node film/render.mjs --out ../media/kosika-film.mp4 --fps 30 --workers 4
node film/render.mjs --stills 2.4,11.9,17.2 --out ../media/stills/
```

540 frames take about a minute. The score is synthesised by `film/score.py`
from the same timeline and muxed with ffmpeg (`-c:v copy`, AAC), so picture
and sound stay in step by construction.

## Design and motion

The motion follows a small written system rather than improvisation per
section. It was drawn from the design skills kept beside this repo in
`Aryan_Private/programs` — Hallmark's floor, garden-skills'
`web-design-engineer` and `motion-showreel` craft notes, `baoyu-design`, the
style library in `awesome-design-skills`, `ui-ux-pro-max`'s animation rules
(spring/physics curves, exits 60–70% of entrances, one or two moving elements
per view, 44px tap targets), the cinematic reference in
`awesome-claude-design/design-md/cinematic`, and the motion-graphics prompts in
`awesome-opus5-5-videos` (draw-on marks, kinetic type, a smear behind anything
that travels):

- **One movement at a time.** Siblings arrive 60ms apart, entrances take
  0.55s, exits 0.22s, and nothing but `transform` and `opacity` is animated.
- **Three motion characters, in tokens:** `--settle` (arrives and stays),
  `--snap` (hard start, long glide), `--spring` (overshoots, for things that
  land — the stamps).
- **The scroll is a camera.** The recording's stage pushes in 2% across its
  320vh; the film pushes in and back over its own 18 seconds, on its clock, so
  pausing holds the frame still.
- **The orbit is the timeline.** A gold arc runs round the run's ring, growing
  with the scroll, its head the same dot the film travels on. Both ends measure
  *arc length*, not angle: on an ellipse of rx 250 / ry 108 a fifth of the angle
  is not a fifth of the path, and the dot would run ahead of its arc.
- **Kinetic type, once.** Section headlines split into words at load, each
  rising out of its own mask 55ms after the last. The parent does not fade as
  well — one movement. Reduced motion keeps the plain line.
- **The dot has a comet.** Six short arcs of falling alpha behind it, in the
  dot's own colour rather than the ring's gold, so it reads as travel.
- **Atmosphere behind the hero.** Two fields of light drifting on 34- and
  44-second alternates, transform-only, gone entirely under reduced motion.
- **The chips sit at different depths.** They already drift on their own
  timers; scrolling now lifts them apart, each by its own depth.
- **A step landing sends one ring out** from the node that took it — spent on
  the moment, not looped. The beats are front-loaded (the model call is most of
  the run), so the rings cluster where the steps are.
- **The meter in the reel bar is the film's own score,** drawn by an analyser
  on the audio element rather than on a timer. It ticks flat until you ask for
  sound, and it is hidden on a phone.
- **Buttons lean a few pixels toward the pointer,** on the same spring, on a
  pointer with a real hover. The hover lift rides on top rather than replacing
  it, and the card glyphs ring and tilt on hover and focus.
- **Events drift past the stage.** Three trace lines float in the run's side
  margins, gone below 1180px and under reduced motion — the hero's floating
  motif, but saying something the diagram cannot.
- **The Studio window arrives as a product shot:** tipped back 9°, then squared
  up on the spring. It settles in place; nothing keeps moving afterwards.
- **The playhead moves by `transform`,** measured against a cached track
  width, so scrubbing never asks the browser for layout.
- **Focus is a state, not a fade:** rings appear instantly, the command blocks
  are `<button>`s, every control a thumb has to hit is 44px or taller, the body
  sits at a 16px base, and the film's camera move is skipped under
  `prefers-reduced-motion`.
- **The hero is one screen:** headline, one 21-word sentence and an action
  above the fold at 1280×800.

One deliberate deviation: the tracked-caps `overline` above each section is
this site's own editorial system, kept on purpose against the skill's ban on
small-caps labels. The paper's stamps land on the exhibit artwork, never across
the note they stamp.

## Serving it

```text
node tools/serve.mjs 8099          # http://127.0.0.1:8099/
```

`tools/serve.mjs` is dependency-free and supports byte ranges, which matters:
the reel is a real `<video>`, and seeking it needs `206 Partial Content`.
`python -m http.server` does not send that, so the film plays but cannot be
scrubbed. Any static host (GitHub Pages included) is fine.

To publish on GitHub Pages, serve this folder as the site root — the workflow
in `.github/workflows/pages.yml` already uploads `site/` on every push that
touches it.

## Rebuilding the pictures

```text
python tools/build-maths.py        # maths.html, by the Kosika program
python tools/build-3d.py           # the 3D region on designs.html and index.html
node tools/capture-shots.mjs       # shots/site-*.jpg, 1440×900 and 390×844
node tools/make-logo.mjs           # media/kosika-logo.png, media/kosika-mark.png
node tools/logo.html               # the logo lockup, as a page
```

Both need `puppeteer-core` and a Chrome install (`CHROME_PATH` overrides the
default). The screenshots are taken from the live page and park the reel on a
frame worth photographing, so they always match the code.

## Notes

- The page needs no server: the recorded run is baked in as static data
  (`const STORY`), and replay asks no model — which is exactly the point it
  makes. To bake in a different run, replace `STORY` with the JSON a running
  Studio returns from `/api/story?id=<agent>&trace=<trace>`.
- Motion is written for people who want to see it: the hero's first paint is
  synchronous, the headline and counters have timer fallbacks, and everything
  has a `prefers-reduced-motion` resting state (and a `<noscript>` one).
- Every colour on the page and in Studio comes from one token set, so the site
  re-grades itself with the same Dark Matter identity the app wears.
- `node tools/check.mjs` walks the page at 1440 and 390, with a
  reduced-motion pass, and asserts what the last review verified by hand: no
  overflow, no console errors, every image decoded, the paper section clear of
  the wipe canvas, the stamps clear of the exhibit notes, the run scrubbing
  (playhead advancing by transform, the orbit's arc following it, the dot
  riding the ring), the hero film playing and the reel seeking, the hero inside
  one screen, focus rings present, 44px tap targets, and the floating chips and
  the film gone on a phone.
