# Kosi: Kosika Studio's window

Studio's only interface is Kosi, drawn by Go on the GPU with
[Gio](https://gioui.org) (Direct3D 11 on Windows). No WebView2, no HTML, no
JavaScript. The launcher (`desktop/app`) opens this window; there are no
other pages.

**Kosika does the thinking; the window only paints.**

- Kosi's body (162 cells, 7 shapes, nucleus): `examples/front_door/kosi_orb.kos`,
  run by Kosika's Go engine beside the launcher (kept on disk after the first
  time), or Studio's `GET /api/kosi/body`.
- Asks: Studio's `POST /api/kosi/ask`. The window shows **how Kosi planned**
  (the tools it picked, each connected or not, by the Brain or word rules, and
  why), then **each step as it was done**, with its time, then what the tools said.
- Studio's parts (Home, Coders, Agents, Runs, Brain, Models, Services,
  Software, Study, Kosika AI, Tools, Skills): `GET /api/kosi/part?view=...`
  (`kosika/kosi_parts.py`). An ask about a part opens it in Kosi's side panel;
  the row of parts along the bottom opens them directly.
- Designs answers are drawn in the panel from the points Kosika placed (`svg.go`
  paints lines, circles, rects, polylines, paths and text; blur and clip are
  left out).

## Keys

Enter asks · F11 full screen · scroll (or Ctrl+Up/Down) dives into Kosi ·
click Kosi or Ctrl+1..7 changes shape · Esc closes a part, then the dive,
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
from a part's panel (Keep, run an agent: ask Kosi or use `--web` for now),
the dive's inner-wall panels, swarm overlays, glass.
