# Brain v2, area 3: Creativity from bounded briefs

One structured prompt (subject, goal, mood and duration) produces two storyboard **plans**, not two finished scenes. An authored Place first strategy goes wide → close → reveal, while Person first starts close → wide → reveal. Both adapt to the entered subject, goal and timing. `quiet` lingers; `urgent` moves the first cut earlier in each. The route rejects other moods, missing/oversized text, or duration outside 4,500–18,000 whole milliseconds. No model, tools, lessons, rendering or automatic edit.

The program checks each proposed plan before returning it: distinct openings, three ordered shots, at least 750 ms per shot, no overlap or gap, and the exact requested total. It does not rate artistic merit or claim these authored strategies are open-ended creativity. A person chooses which to try. The plain summary and detailed receipt are both available.

```text
kosika test examples/brain_v2.kos --with-imports
kosika run examples/brain_v2.kos --workflow discover_brain_skills --input examples/brain_v2/discover.json --json
kosika run examples/brain_v2.kos --workflow use_creativity --input examples/brain_v2/creativity/quiet.json --json
python -m pytest -q tests/test_brain_v2_creativity_example.py
```

Discovery lists Logic, Vision and `kosika.brain.creativity/v1`. The quiet 8,000 ms demo starts wide for 3,600 ms or starts close for 2,400 ms. Switch to `urgent.json`: the openings shorten to 2,000 and 1,600 ms, but the total remains 8,000 ms. `held-out.json` tests a different subject/goal and 6,937 ms duration. `invalid.json` and `stale.json` return `not_run`, no plans. In PowerShell, pipe the `run` line to `ConvertFrom-Json | Select-Object -ExpandProperty summary` to show only the plain sentence. The independent Python oracle checks occupancy for 48 briefs (96 timelines); it does not judge the stories. Learning is next after Creativity.
