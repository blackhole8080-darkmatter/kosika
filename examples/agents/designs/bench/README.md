# The bench, and what in it is a record

`run.py` scores Designs on 30 fixed asks: `--choices` scores only the way each
ask is drawn (no model is asked), and a plain run draws every ask with a free
model and writes the totals to `scorecard.md` and `history.jsonl`. `stress.py`
pushes the three varieties with six deliberately hard asks and keeps the
drawings, their measurements (`report.json`) and the screenshots beside them.

Everything under `stress/`, with `scorecard.md` and `choices.md`, is a record of
runs made between 30 October and 7 November 2026, before the example moved onto
the four std palettes. The pages were drawn with the old eight-palette table, so
their markup still carries `data-palette="dark_matter"` (or `aurora`, `ocean`,
`ember`, `forest`), and the screenshots show those grounds. Nothing reads a
palette name back out of them: `run.py` asks with `palette: ""` and `stress.py`
names only a kind, so the name in a page is whatever the engine defaulted to at
the time -- Chalk now. Neither `scorecard.md` nor `choices.md` names a palette.

## Why they are not regenerated

A page is a free model's answer, not something the code can rebuild. The pages
here came from `nvidia/nemotron-3-ultra-550b-a55b:free` through OpenRouter
(2026-11-04) and from the local `qwen2.5:7b` (2026-11-06), and `results.md`
records that even `temperature: 0` did not reproduce wording exactly. Asking
again draws different figures, with different labels and different timings, so
regenerating these files would replace the evidence with a different experiment
rather than bring it up to date. The tables in `stress/results.md`, and the
before/after screenshots they cite, are the measure of these particular runs.

To see the four palettes under this load, run one afresh: a new run writes the
palette the engine defers to today (Chalk), and its pages, report rows and
screenshots are a new record with its own date. Keep it in its own `--keep`
folder, since a default `stress.py` run overwrites `stress/` for the asks it
draws.

## What can be re-run without a model

- `python run.py --choices` -- the kind chooser alone, which never reads a
  palette, so re-running it is honest and costs seconds. It rewrites
  `choices.md` and appends to `choices.jsonl`.
- `python stress.py --from-files` -- measures the drawings already in `stress/`
  with the same checks, without asking again, and writes `analysis.json`.

`choices.jsonl`, `history.jsonl` and `art/run_trace.jsonl` are working files
(`*.jsonl` is ignored). The trace is one run recorded as it happened, so the
palette names in it are part of that record too.
