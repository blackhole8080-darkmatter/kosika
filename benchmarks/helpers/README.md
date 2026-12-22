# Can Kosi pick the right helper?

Kosi hands an ask to the agent made for it (`kosika/app_assets/kosi_helpers.kos`).
It learns this from example asks, with no model. These sheets mark it.

    python3 benchmarks/helpers/run.py --agents ../kosika-agents
    python3 benchmarks/helpers/run.py --agents ../kosika-agents --exam benchmarks/helpers/unseen.json
    python3 benchmarks/helpers/run.py --agents ../kosika-agents --picker words   # Studio's older word matcher

| Sheet | What it is | Pass | Older word matcher | Kosi, first try | Kosi now |
| --- | --- | --- | --- | --- | --- |
| `exam.json` | 40 asks, written before the picker | 34 | 12 | 39 | 40 |
| `practice.json` | 30 looser asks, taught from since | 24 | 6 | 17 | 30 |
| `unseen.json` | 35 looser asks, never taught from | 28 | 7 | **17** | 17 |

Read the last row. The first two sheets share an author and wording with the
lessons, so their high marks say little about you. On asks it has never seen,
the picker alone gets about half right and **does not pass yet**.

What it does with the other half matters: of its 18 misses on `unseen.json`,
13 were "unsure". Kosi does not guess on those: it asks a free model when one
is running, and that choice must name a helper that exists. How well the model
does has not been measured. 5 of 35 were wrong outright.

Rules: never teach from `unseen.json`. To teach, add asks to `kh_school()`,
then write a new unseen sheet and move the old one to practice. In the Kosi
window, Remember teaches it your own wording.
