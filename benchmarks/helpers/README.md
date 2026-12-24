# Can Kosi pick the right helper?

Kosi hands an ask to the agent made for it (`kosika/app_assets/kosi_helpers.kos`).
It learns this from example asks, with no model. These sheets mark it.

    python3 benchmarks/helpers/run.py --agents ../kosika-agents
    python3 benchmarks/helpers/run.py --agents ../kosika-agents --exam benchmarks/helpers/unseen.json
    python3 benchmarks/helpers/run.py --agents ../kosika-agents --picker words   # Studio's older word matcher

| Sheet | What it is | Pass | Older word matcher | Kosi, first try | Kosi now |
| --- | --- | --- | --- | --- | --- |
| `exam.json` | 40 asks, written before the picker | 34 | 12 | 39 | 39 |
| `practice.json` | 30 looser asks, taught from since | 24 | 6 | 17 | 29 |
| `unseen.json` | 35 looser asks, taught from since (Dec 23) | 28 | 7 | 17 | 34 |
| `unseen2.json` | 40 asks as you would say them, never taught from | 32 | 4 | **16** | 16 |

Read the last row. On asks it has never seen, the lessons alone get well under
half right and **do not pass**. 220 more lessons on December 23 did not change
that: they fixed the old sheet and not the new one. More lessons are not the
way to a pass; understanding new wording needs a model.

That is what "unsure" is for. Of the 24 misses on `unseen2.json`, 17 were
unsure: Kosi does not guess on those, it asks a free model when one is running,
and that choice must name a helper that exists. 7 of 40 were wrong outright.
Measure the model with `--model unsure` (what the window does) and
`--model all` (the model alone), on a computer where the model router runs.

How the model is asked matters. On December 24 the task and the list of helpers
moved into the model's instructions, with the ask alone as the question. With
Qwen3 4B on a cloud processor, asked every time, over `unseen2.json` and 40
other new asks: 58 of 80 right before, 67 after (30 of 40 on `unseen2.json`, 10
wrong). When only the unsure asks went to it, `unseen2.json` was also 30 right
and 10 wrong, still under the pass mark. So on a laptop's own model Kosi keeps
asking you which helper you meant.

Rules: never teach from `unseen2.json`. To teach, add asks to `kh_school()`,
then write a new unseen sheet and move the old one to practice. In the Kosi
window, Remember teaches it your own wording.
