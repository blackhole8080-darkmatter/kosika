# Chalkboard gap: all 14 diagram shapes in the line style

Plan written 8 December 2026, measured on `studio` at 4bc03de.

## Status, 9 December 2026: C0 to C3 done, C4 left

| Phase | PR | Fidelity (all 20) | Pass |
| --- | --- | --- | --- |
| Before | | 74.4 | 0 / 20 |
| C0 measure | #101 | 74.4 | 0 / 20 |
| C1 sentences, curves | #102 | 82.3 | 6 / 20 |
| C2 ordered shapes | #103 | 88.8 | 11 / 20 |
| C3 rings and groups | #105 | 95.0 | 16 / 20 |

Both engines give the same result on all 20. Left for C4: graph, mindmap and
sketch, plus a flaw in the checker itself (two messages between the same pair
are matched to the first arrow, so unseen `c6-login` fails its form check).

## The gap

The default chalkboard look drew Kosika's 14 diagram shapes as only 3 (flow,
loop, tree), drew a sketch as nothing, and dropped the explanation sentences
from every shape. Each shape's own smoke structure (`designs_draw.kos`) was
drawn two ways, in colour with `draw_page` and in the default look with
`dz_from_line`, using the Go engine.

| Shape | Chalkboard drew it as | Lost besides the shape |
| --- | --- | --- |
| flow | flow | sentences |
| cycle | loop | sentences |
| layers | flow | the stack; sentences |
| hub | loop | the centre and spokes; sentences |
| nested | flow | rings inside rings; sentences |
| tree | tree | sentences; the bottom row was cut off |
| mindmap | tree | radial branches; sentences |
| graph | tree | cross links bent through boxes; sentences |
| timeline | flow | spacing by date; sentences |
| compare | tree | columns and aspect rows; sentences |
| sketch | nothing | everything: marks were ignored |
| sequence | flow | lifelines; message labels overlapped |
| orbit | tree | rings round a centre; sentences |
| containers | tree | boxes inside boxes; sentences |

The cause was one function: `dz_line_shape` in `designs.kos` mapped every
shape to flow, loop or tree, and `dz_line_figure` copied only parts and links,
never steps, marks, aspects or looks.

## Phases

Each phase is one PR, smallest first, the next only after the last is merged.
New drawing code lives in `kosika/std/designs_chalk.kos` (prefix `lc_`),
copied to `native/std`; `designs.kos` changes only in its two routing functions.

1. **C0 Measure.** A line-fidelity check on the design sheet: every part label,
   link and sentence appears in the chalkboard SVG, no two boxes overlap,
   nothing leaves the frame, and the drawn form matches the asked shape.
   `designs/sheets/chalk-unseen.json` holds 6 structures never used for tuning.
2. **C1 Sentences and sketch.** Numbered sentences beside the drawing; hovering
   one lights its parts in the one accent. Sketch marks drawn as outlines.
3. **C2 Ordered shapes.** layers, timeline, sequence, compare.
4. **C3 Rings and groups.** hub, orbit, nested, containers.
5. **C4 Networks.** graph in layers with links routed round boxes, mindmap as
   curved radial branches, and the tree's bottom row fixed.

## Rules

- A phase passes when every shape it touches scores full fidelity on the 14
  smoke structures, no unseen structure gets worse, and the after sheet is
  rated at least as good as the before.
- The 6 unseen structures are measured after each phase and never tuned on.
- Colour only by meaning: ink for everything, one accent for the focus,
  green or red only for a real pass or fail.
- Kosika's test budget stays 10,000 calls: one smoke test per shape.
