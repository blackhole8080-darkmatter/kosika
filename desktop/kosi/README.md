# Kosi: Kosika Studio's window

Studio's only interface is Kosi, drawn by Go on the GPU with
[Gio](https://gioui.org) (Direct3D 11 on Windows). No WebView2, no HTML, no
JavaScript. The launcher (`desktop/app`) opens this window; there are no
other pages.

**Kosika does the thinking; the window only paints.**

- Kosi's body (162 cells, 7 shapes, nucleus): `examples/front_door/kosi_orb.kos`,
  run by Kosika's Go engine beside the launcher (kept on disk after the first
  time), or Studio's `GET /api/kosi/body`.
- The sky behind Kosi (stars in three depths, spiral galaxies, the cosmic web)
  and the ship's ring and trail: `kosika/app_assets/kosi_cosmos.kos`, from
  Studio's `GET /api/kosi/cosmos` or the engine, kept likewise. Far stars
  barely move as Kosi turns, near ones drift; as a ship they streak past.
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

## Keys

Enter asks · F11 full screen · scroll (or Ctrl+Up/Down) dives into Kosi ·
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

`Kosika Studio.exe --web` still opens the old WebView2 window on Studio's
pages, as a way back while the native window is new.

## Not yet

Voice (WebView2 gave speech for free; native needs Windows speech), actions
in parts other than Coders (run an agent: ask Kosi or use `--web` for now),
the dive's inner-wall panels, swarm overlays, glass. Instinct's solid forms
and dust pour (chain 38, `kosi_morph.kos`) are painted here once that file is
in Studio.
