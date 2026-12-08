# Kosika Designs test sheets

A fixed set of asks, each with a saved recipe, so every change to Designs has
a before and an after on the same pictures.

- `phase0-seen.json`: the six BEFORE asks (seen; phase 1 may be tuned on them).
- `phase1-unseen.json`: six asks written on 2026-12-08 before any phase 1
  code. Do not edit it, and do not change code to make these asks look
  better. Phase 1 is measured on them once; after that they count as seen,
  and phase 2 gets six new ones.
- `scores-LABEL.json`: automatic scores, written by `tools/design_sheet.py`.
- `ratings-LABEL.json`: Aryan's 1 to 5 ratings of the blind sheet. Written
  empty once, never overwritten by the script.
- `out/LABEL/`: pages, SVGs, pictures, `contact.png`, `blind.png` and
  `blind-key.json` (not kept in git).

Make a sheet (from the repository folder):

    python tools/design_sheet.py --label before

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
