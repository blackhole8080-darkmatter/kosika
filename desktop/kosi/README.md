# Kosi: Kosika Studio's window

Studio's only interface is Kosi, drawn by Go on the GPU with
[Gio](https://gioui.org) (Direct3D 11 on Windows). No WebView2, no HTML, no
JavaScript. The launcher (`desktop/app`) opens this window; there are no
other pages.

**Kosika does the thinking; the window only paints.**

- Kosi's body (162 cells, 7 shapes, nucleus): `examples/front_door/kosi_orb.kos`,
  run by Kosika's Go engine beside the launcher (kept on disk after the first
  time), or Studio's `GET /api/kosi/body`.
- In the gold look Kosi is a sun of molten gold (`sun.go`, `sun_light.go`):
  its surface is spread over those same cells, so all the forms are still there.
  The halo, the arches of fire and a small sphere for each helper Kosi can hand
  a job to come from `kosika/app_assets/kosi_sun.kos` (the hologram of
  `std/hologram_agents.kos`), by the engine or Studio's `GET /api/kosi/sun`,
  which also names the helpers. The halo takes the shape of what Kosi is really
  doing (`doing` in `sun.go`): resting, listening while you type, thinking,
  working on its steps, answering. The status bar says it in a word, in amber
  only when Kosi needs your yes. A helper that took part in the answer shines.
  "Motion: off" makes it stand still (`motion.txt`); until you choose, Windows'
  own "Animation effects" setting decides. With motion off the window draws once
  a second, and at once when something happens. A computer that takes too long
  over a picture draws fewer points, each number with its own even spread. The white-line look keeps the line orb.
- The sky behind Kosi (stars in three depths, spiral galaxies, the cosmic web)
  and the ship's ring and trail: `kosika/app_assets/kosi_cosmos.kos`, from
  Studio's `GET /api/kosi/cosmos` or the engine, kept likewise. Far stars
  barely move as Kosi turns, near ones drift; as a ship they streak past.
  The whole sky is put in one picture (`sky_light.go`), not a shape a star.
- Asks: Studio's `POST /api/kosi/ask`. The window shows **how Kosi planned**
  (the tools it picked, each connected or not, by the Brain or word rules, and
  why), then **each step as it was done**, with its time, then what the tools said.
- Studio's parts (Home, Coders, Agents, Runs, Brain, Models, Services,
  Software, Study, Kosika AI, Tools, Skills): `GET /api/kosi/part?view=...`
  (`kosika/kosi_parts.py`). An ask about a part opens it in Kosi's side panel;
  the row of parts along the bottom opens them directly (two rows when the
  window is narrow).
- Kosi does things from a panel: a part may offer actions (the Coders part
  offers Keep on each change that passed, Keep all, and Start coders). A click
  only shows Kosi's question, what will happen; nothing runs until you press
  Yes. The window calls only the routes in `actPaths` (studio.go).
- Designs answers are drawn in the panel from the points Kosika placed (`svg.go`
  paints lines, circles, rects, polylines, paths and text; blur and clip are
  left out).

## Nexus, the other face

**Call Nexus** in the status bar, Ctrl+J, or asking "call Nexus" puts Kosi's
ally on screen; "call Kosi" brings Kosi back. The choice is kept for next
time (`face.txt`), and whatever was open, asked or waiting for a yes stays.

- Nexus is a second face of this window, not a second app: the same Studio,
  parts, tools and approval gate. Nothing it shows can run without the same Yes.
- Its body is an engine with one ring for each of Studio's parts around a
  burning core, worked out by `kosika/app_assets/nexus_engine.kos` (from
  Studio's `GET /api/kosi/nexus-engine`, or the engine beside the launcher).
  Click a ring to open its part, drag to turn the engine, scroll to pull it
  apart and see every name. The rings a plan uses light up while it works.
- Its borders are white light, and the engine stands in a hologram's beam
  (`nexus_light.go`). Everything is drawn from the clock and keeps to the
  window's frame pacing, so at rest it draws no more often than Kosi.
- `KOSI_FRAMES=file` writes how many frames a second the window draws, for
  measuring on a laptop.
- An ask that Kosika's rules have no sign for goes to Nexus's own mind:
  Pydantic AI in its own process (`kosika/nexus_mind.py`, `nexus_worker.py`),
  on a local Ollama model, on Groq's free model when "Chat" is set to the
  cloud, or on `NEXUS_MODEL`; never through the model router. It can talk, and
  write or fix a Kosika program: Kosika runs the tests in a temporary folder and
  code, not the model, says how they went. Nothing else. A plain sum, what is running, and how Nexus differs from Kosi
  are answered with no model. The process is kept for ten quiet minutes. Talk stays in Studio's memory until Studio stops. Without it, Studio answers as for Kosi.
  To set it up, make a Python environment in `~/.kosika/kosi/nexus-env` and
  install `benchmarks/nexus/requirements.txt` in it, or name a Python that has
  it in `NEXUS_PYTHON`. "Own mind" on the left says whether it is ready.
- On the left it reads this computer: processor, memory, battery
  (`gauges_windows.go`, `gauges_linux.go`), and what is connected. A thing it
  cannot read says "Not known". The readings never leave the window.
- On the right it lists what happened since the window opened, in memory only.
- A program Nexus is asked for is shown while it is made (`nexus_tries.go`):
  the code as it is written, Kosika testing it, faults on their lines, the
  next try. Shift+Enter starts a line in its ask box.
- `kosi -nexus` opens on Nexus; `-nexus -shot nexus.png` draws a picture.

## Keys

Enter asks · Ctrl+J calls Nexus or Kosi · F11 full screen · scroll (or Ctrl+Up/Down) dives into Kosi ·
click Kosi or Ctrl+1..8 changes form (7 shapes, then the ship) · an ask
that only names a form ("become a ship", "torus") turns Kosi without asking
Studio · Esc closes a part, then the dive,
then full screen.

## Build

The launcher builds it in (`python desktop/build.py`). On its own:

    cd desktop
    go build -ldflags "-H=windowsgui -s -w" -o kosi.exe ./kosi/cmd/kosi
    kosi.exe -studio "http://127.0.0.1:PORT/?token=..."   # the address Studio prints
    kosi.exe -shot kosi.png                               # one frame to a picture
    kosi.exe -shot kosi.png -shot-doing thinking          # listening, thinking, working, answering, waiting

`Kosika Studio.exe --web` still opens the old WebView2 window on Studio's
pages, as a way back while the native window is new.

## Not yet

Voice (WebView2 gave speech for free; native needs Windows speech), actions
in parts other than Coders (run an agent: ask Kosi or use `--web` for now),
the dive's inner-wall panels, swarm overlays, glass. Instinct's solid forms
and dust pour (chain 38, `kosi_morph.kos`) are painted here once that file is
in Studio.
