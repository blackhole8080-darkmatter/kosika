# Kosika Designs: stroke studies

`std/designs_strokes.kos` draws tapered marks on the front of a surface of
revolution. Provide a radius profile with at least two equally spaced knots
in top-to-bottom order. For the fixed 320 × 300 preview use radii in 0–137
and a height in 1–245. `ds_taper` can also turn an ordered series of 2D
centerline points into a closed path with a pressure envelope.

The renderer projects curved bands across the surface. A fixed light and
estimated profile normals control graphite mark density and width, plus
cross-hatching in dark areas. Relief mode draws paper-colored tapered cuts
in a dark ink shape, with a small seeded variation along its edge. The
colors, fixed light, profile knots and projection are authored. It does not
simulate actual paper, a cutting tool, cast shadows, or an arbitrary mesh.

Try the sample in PowerShell from the repository root:

```powershell
py -3.12 -m kosika.cli run examples/strokes/plates.kos --workflow plates_render --input examples/strokes/pod-graphite.json --max-function-calls 1000000 --json
```

The JSON has an `svg` field. Save that field as an SVG to inspect the marks.
Change `wood` for the relief print, `baseline` for the uniform-line control,
or `repeatForm` for the vase. The baseline recreates the flat-line method,
not the exact prior atlas image. The vase changes only the input geometry.

```powershell
py -3.12 -m kosika.cli test --with-imports examples/strokes/plates.kos
```
