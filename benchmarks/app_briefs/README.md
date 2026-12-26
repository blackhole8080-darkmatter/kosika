# Whole apps from briefs

How well does Kosi build an app from a brief it has never seen? (See
`docs/APPS_FROM_BRIEFS.md` for how it works.)

- `planner.txt`: the study planner, the first project. Written by Claude, and
  used while building.
- `practice/`: six briefs the builder was mended on. Not a score.
- `round1/`: eight briefs written by Qwen3 4B and sealed before the builder was
  finished. Only their sums were in the repository until commit 8bf2806 froze
  the builder. They are now spent: the next round needs new ones
  (`write_briefs.py`).

## Round 1, 2026-12-25: the frozen builder, with Qwen3 4B on a computer without a GPU

| App | Its own checks | Asks | Called built | Rightly so | Said to be partly, or not, possible |
| --- | --- | --- | --- | --- | --- |
| 1 Trip budget | 23 of 23 | 4 | 2 | 1 | 2 |
| 2 Reading log | 23 of 23 | 7 | 5 | 4 | 2 |
| 3 Seeds and plants | 23 of 23 | 4 | 3 | 2 | 1 |
| 4 Practice and players | 17 of 19 | 5 | 3 | 2 | 2 |
| 5 Meals | 19 of 19 | 7 | 5 | 5 | 2 |
| 6 Shifts and care | 21 of 21 | 6 | 3 | 1 | 3 |
| 7 Training | 21 of 21 | 6 | 3 | 1 | 3 |
| 8 Projects | 22 of 22 | 6 | 5 | 3 | 1 |
| Together | 7 of 8 apps | 45 | 29 | **19** | 16 |

"Rightly so" was judged by hand, by Claude, reading each plan beside its brief.
It is one reader's opinion.

What it shows:

- **The apps work.** All eight open, keep what is typed and fit a phone. App 4
  was failed by a mistake in the checker: it wanted an empty note refused, and a
  note may be empty. With that put right, the same page passes 16 of 16.
- **Ten asks were misread and still called built.** The checks compare the app
  with the plan, so they cannot see a plan that misses the point. Often the ask
  was to be shown something ("which days I've been running behind") and got only
  a page to keep things in.
- After the round, the plan was made to say how each ask will be met, so that a
  misreading can be seen before the yes. Three causes were mended too. Neither
  has been scored on new briefs.
