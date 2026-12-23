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

Rules: never teach from `unseen2.json`. To teach, add asks to `kh_school()`,
then write a new unseen sheet and move the old one to practice. In the Kosi
window, Remember teaches it your own wording.
