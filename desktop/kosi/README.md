# Kosi, native (test)

Kosi drawn by Go on the GPU, with no web view. A first test of a Kosi window
that does not use WebView2, HTML or JavaScript. It uses
[Gio](https://gioui.org): pure Go, Direct3D 11 on Windows, one `.exe`, no C
compiler needed.

**Kosika still does the thinking.** The window computes no point of Kosi:

- Kosi's body (162 cells, 7 shapes, nucleus) comes from
  `examples/front_door/kosi_orb.kos`, run by Kosika's Go engine, or from
  Studio's `GET /api/kosi/body`. Kept on disk after the first time.
- Every ask goes to Studio's `POST /api/kosi/ask`, which plans and answers
  with Kosika's own programs.

The window only turns, breathes, glows, melts between shapes, dives in and
paints, and takes the typing.

## Build (from this folder)

    go build -ldflags "-H=windowsgui -s -w" -o kosi.exe .

From Linux or macOS: `GOOS=windows CGO_ENABLED=0 go build ...` works too.

## Run

    kosi.exe                                  body from the engine; asks need -studio
    kosi.exe -studio "http://127.0.0.1:PORT/?token=..."   Studio's address, as it prints it
    kosi.exe -fullscreen
    kosi.exe -shot kosi.png                   draw one frame to a picture and stop

It finds `kosika-native(.exe)` and `kosi_orb.kos` beside an install
(`engine\`, `app\examples\front_door\`) or in a checkout; `-engine` and `-orb`
say where they are otherwise.

Keys: **Enter** asks, **F11** full screen, **scroll** (or Ctrl+Up/Down) dives
into Kosi and back, **click Kosi** or Ctrl+1..7 changes shape, **Esc** comes
back out.

## Not yet

This is a test, not Studio's interface yet. Not built here: voice (WebView2
gave speech for free; native needs Windows speech), the dive panels, plan
cards, Designs drawings, swarm overlays and glass. Studio's launcher
(`desktop/app`) still opens the web Kosi page; the next step is a setting
that opens this window instead. The web Kosi page stays for the phone and
the website.
