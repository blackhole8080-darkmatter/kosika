# Strategy Portfolio: three valid cuts, one declared ranking rule

Same film brief, three different ways to open a scene:

- **Place first:** wide → close → reveal. Show the setting before the person.
- **Person first:** close → wide → reveal. Open with a gesture, then establish the setting.
- **Outcome first:** reveal → wide → close. Show a consequence, cut back to the setting, then explain the person's choice.

The first two come from the existing Creativity worker, not copies. Before scoring, the portfolio checks every candidate for three different required shot types, no gaps or overlaps, at least 750 ms per shot, nonempty directions, exact duration, and a genuinely different shot sequence. Renaming the same sequence does not count. The brief is still limited to a subject, goal, quiet or urgent mood, and 4,500–18,000 whole milliseconds. This is a deterministic classical comparison of authored alternatives, not quantum computing, model imagination, or proof of comparable artistic quality.

## What “wins” means

Choose `early_place` (earliest wide shot), `early_person` (earliest close shot), `early_outcome` (earliest reveal) or `few_cuts` (fewest changes between shots). Lower is better **for that metric only**. The candidate timelines stay the same when the score changes. The receipt gives each approach's full timeline, score, first wide/close/reveal times, and cut count, so the trade-off is visible. If the metric ties, `top` contains every co-winner, and the viewer picks by taste. Nothing is edited or recorded as a preference.

```text
kosika test examples/brain_v2.kos --with-imports
kosika run examples/brain_v2.kos --workflow use_portfolio --input examples/brain_v2/portfolio/place.json --json
kosika run examples/brain_v2.kos --workflow use_portfolio --input examples/brain_v2/portfolio/outcome.json --json
kosika run examples/brain_v2.kos --workflow use_portfolio --input examples/brain_v2/portfolio/tie.json --json
python -m pytest -q tests/test_brain_v2_portfolio_example.py
```

The same gardener brief ranks Place first for earliest wide shot, Person first for earliest close-up, and Outcome first for earliest reveal. `tie.json` has two cuts in all three, so no taste decision is made. `held-out.json` is a new urgent diver brief (7,231 ms). Unknown objectives and unavailable versions return no ranks. In PowerShell, pipe a JSON run to `ConvertFrom-Json | Select-Object -ExpandProperty summary` for the sentence, or inspect `outcome.ranked` for the trade-off table. The independent test paints each shot onto a millisecond grid, then recomputes the scores and all winners on 16 briefs × 4 objectives (192 timelines). No model, filesystem, memory or tool permissions are used by the specialist.
