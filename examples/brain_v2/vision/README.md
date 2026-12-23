# Brain v2, area 2: Vision from supplied boxes

This skill measures **two supplied axis-aligned rectangles**. It does not open a photo, detect objects, infer depth, or assert which object is in front. No model, tool, access grant or lesson store is used. Logic remains unchanged and discoverable alongside Vision.

Send `a` and `b` boxes in the same coordinate system. Each has `left`, `top`, `right`, `bottom`, whole numbers from 0 to 4096 with positive width and height. Kosika compares edges and reports `overlap` (positive area), `touching` (edge or corner, zero area), or `separate` (gap). The receipt supplies overlap dimensions, shared and union area, and a plain-language summary. An invalid box or a wrong skill ID is `not_run`, not a claim of no overlap. The `union_area` counts the shared rectangle once.

```text
kosika test examples/brain_v2.kos --with-imports
kosika run examples/brain_v2.kos --workflow discover_brain_skills --input examples/brain_v2/discover.json --json
kosika run examples/brain_v2.kos --workflow use_vision --input examples/brain_v2/vision/overlap.json --json
python -m pytest -q tests/test_brain_v2_vision_example.py
```

Instead of reading raw JSON in PowerShell, pipe the Vision `run` command to `ConvertFrom-Json | Select-Object -ExpandProperty summary`. That displays only Kosika's own sentence; this is not a new terminal shell. The raw receipt remains available for callers and traces. Swap in `touching.json`, `separate.json`, `invalid.json` or `stale.json` to see the boundary cases.

The demo overlap is 30 x 30 (900 square coordinate units, union 6900). The same-sized boxes in `touching.json` share an edge but zero area; in `separate.json` the gap is one unit. The independent Python test paints the small boxes onto sets of unit cells (and lattice points for edge contact), comparing 90 seeded pairs both ways, not trusting the receipt's own label. This is bounded test evidence, not a claim of correctness on every input. Vision is the second approved area: Logic, Vision, Creativity, then Learning.
