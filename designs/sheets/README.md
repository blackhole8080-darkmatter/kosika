# Kosika Designs test sheets

A fixed set of asks, each with a saved recipe, so every change to Designs has
a before and an after on the same pictures.

- `phase0-seen.json`: the six BEFORE asks (seen; phase 1 may be tuned on them).
- `phase1-unseen.json`: six asks written on 2026-12-08 before any phase 1
  code. Do not edit it, and do not change code to make these asks look
  better. Phase 1 is measured on them once; after that they count as seen,
  and phase 2 gets six new ones.
- `scores-LABEL.json`: automatic scores, written by `tools/design-sheet.py`.
- `ratings-LABEL.json`: Aryan's 1 to 5 ratings of the blind sheet. Written
  empty once, never overwritten by the script.
- `out/LABEL/`: pages, SVGs, pictures, `contact.png`, `blind.png` and
  `blind-key.json` (not kept in git).

Make a sheet (from the repository folder):

    python tools/design-sheet.py --label before

The scores are worked out from each SVG alone (`tools/design_scores.py`),
on a 96 by 60 grid, with no model and no network. Out of 100:

| part       | points | full points when                                                        |
|------------|--------|-------------------------------------------------------------------------|
| contrast   | 20     | the upper quarter of marks (by area) are 3:1 or more against what is behind them; halved if over 80% of marks are fainter than 1.5:1, or page text is under 4.5:1 |
| hues       | 15     | 2 to 5 colour families (black, white and greys count as one); 8 for 1 or 6 |
| empty      | 15     | 30% to 75% of the frame, read in 4 by 4 cell blocks, has no marks        |
| focal      | 20     | one cluster stands out (1.6 times the mean, 10 points) and its centre is on a thirds or golden-ratio crossing (10 points, falling to 0 at 15% of the diagonal away) |
| balance    | 15     | visual weight is even left against right and top against bottom         |
| repetition | 15     | no other piece on the sheet is 0.6 alike or more; 0 points at 0.85 (a repeat) |

The scorer does not see CSS animation (a piece is scored as its SVG is
written), filters, blur, masks or clip paths, and reads a gradient as the
average of its stops.

## Chalkboard fidelity (phase C0)

Does the default line style keep what a diagram says? Measures only.

    py -3.12 tools/chalk-fidelity.py --label before

- `chalk-smoke.json`: the 14 smoke structures from `std/designs_draw.kos` (seen).
- `chalk-unseen.json`: 6 diagram structures, FROZEN 2026-12-08. Never edit, never tune on them.
- `tools/chalk-line.kos` draws a structure in lines the way `designs.kos` does today.
- Four checks, each 0 to 1, fidelity = mean x 100: words (labels, notes, link labels, sentences, aspects, mark labels written; links drawn as arrows between the right boxes), apart (no box on box, words on words, words under a box, arrow through a box), frame (inside the picture, words fit their box), form (flow as flow, cycle as loop, tree as tree).
- `chalk-before.json`: BEFORE, Python engine (Go gives the same 20 of 20).
- Test: `py -3.12 -m pytest -q tests -k chalkfidelity`

## Chalkboard C1: curves and sentences

    py -3.12 tools/chalk-fidelity.py --label after

- Chalk lines now come from `std/designs_chalk.kos`: curved links, link words beside the curve, sentences under the picture.
- `chalk-after.json`: AFTER, Python engine (Go gives the same 20 of 20). All 74.4 -> 82.3, passing 0 -> 6 of 20.

## Chalkboard C2: rows and lanes

    py -3.12 tools/chalk-fidelity.py --label c2-after

- Layers, timeline, sequence and compare are drawn in their own chalk form, and the checker judges these four by their geometry, not only by name.
- `chalk-c2-after.json`: all 82.3 -> 88.8, passing 6 -> 11 of 20 (Go gives the same 20 of 20).

## Chalkboard C3: hubs, rings and boxes in boxes

    py -3.12 tools/chalk-fidelity.py --label c3-after

- Hub, orbit, nested and containers are drawn in their own chalk form and judged by their geometry.
- `chalk-c3-after.json`: all 88.8 -> 95.0, passing 11 -> 16 of 20 (Go gives the same 20 of 20).
