# Kosika / Tejas offline studies

This is an opt-in example set, not a change to Studio, the desktop app, or
MayaOS. Frosted Light is the default here. The Projection Lab has transparent
panes and gold Kosi, cyan ORION (Orchestrated Reasoning and Intelligence Over
Networks), and sage Test Medic. Its agent indicators are scripted UI, not
live agents or model inference.

## Build and open

From the repository root with Python 3.10+ and Go 1.22+ installed:

```powershell
py -3.12 examples/tejas/build.py --output-dir "$env:TEMP\Kosika-Tejas-Preview"
Start-Process "$env:TEMP\Kosika-Tejas-Preview\Kosika-Maya-Transparent-Roster.html"
```

On Linux or macOS, use `python3 examples/tejas/build.py --output-dir /tmp/tejas`.
Open the roster in a current Chrome or Edge. Keep the three HTML files in the
same folder so the links work. The roster links to Basin HD; the Kosi portrait
links to the morph study. There is no server, online service, model download,
new binary dependency or new package installation. The build uses vendored Go
code and generates the WebAssembly and packed frames locally. It does not
rewrite the product engine. Do not commit the generated HTML files.

## Computed vs. rendered

- **Kosi morph:** Kosika computes 2,400 stable particle IDs in four forms.
  Dust has 12 phases of a periodic, grain-specific drag response. The three
  other forms have five phases each. Liquid is procedural motion, not a fluid
  solver. Crystal and knot are surface samples. There are no dust collisions
  or feedback. The browser interpolates, projects and shades the samples.
- **Closed Basin HD:** Kosika runs the shallow-water solver on the existing
  32 × 24 grid with reflective walls and 768 passive midpoint tracers. The
  browser draws 2,961 interpolated surface splats and traces existing samples
  in Trails view. Splats do not add physical resolution, and tracers do not
  influence the water. Vertical displacement is exaggerated on screen.
- **Projection Lab:** the WASM build uses a dedicated example overlay and
  fixed local geometry workflows. It has no model or tool bindings. Browser
  color, perspective and role lights are presentation, not simulation data.

## Verification

Run the existing Go tests from `native/` with `go test -mod=vendor ./...`.
The `.kos` programs under `roster/`, `morph/` and `basin/` include focused
native tests. The build also checks dust sample continuity before packing.
For offline Chromium smoke checks, if you already have Python's
`websocket-client`, run `python3 examples/tejas/verify_browser.py /tmp/tejas
--evidence-dir /tmp/tejas-evidence` as one command. The extra package is only
for this optional browser test, not for building or viewing the examples.
