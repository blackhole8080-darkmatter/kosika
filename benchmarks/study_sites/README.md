# Study sites from a brief: the proof

Kosi reads a brief, proposes a plan, waits for a yes, builds a small offline
study website in a folder of its own, checks it in a real browser, mends it
once if a check fails, and keeps a record from which the run can be replayed.
No model is asked at any point.

## The test

Can it build a working site from two briefs it has not seen, and does each run
come out the same when replayed from its record alone?

- The briefs were written by another model (Qwen3 4B, `write_briefs.py`), which
  was not told what the builder can do. Six were sealed: only their SHA-256
  sums were committed (`sealed/SHA256SUMS`) before any was opened.
- A round freezes the builder in a commit, opens the next two and runs each
  once. A round with a failure is reported, its briefs become practice, and the
  next round uses new ones.

| Round | Builder | Brief | Checks | Mends | Replay | Result |
|---|---|---|---|---|---|---|
| 1 | 7eaaf76 | sealed-1, computer networks | 11 of 11 | 1 | same | passed |
| 1 | 7eaaf76 | sealed-2, circuits | 11 of 12 | 1 | same | **failed**: one quiz question had two right answers |
| 2 | 39c339e | sealed-3, ancient Egypt | 12 of 12 | 1 | same | passed |
| 2 | 39c339e | sealed-4, grammar | 11 of 11 | 1 | same | passed |

Round 2 is the proof. Both its runs were also replayed in a fresh clone of
39c339e from `record.json` alone; every file of both sites was identical.
sealed-5 and sealed-6 are still unopened and not in the repository.

An earlier batch was thrown away unread: its prompt mostly produced practice
briefs that asked for plain notes, so the prompt now asks for three to six
things the site should do. No sealed brief had been opened at that point.

## Round 3: every part of the brief accounted for

Round 2 passed its checks, yet its plans dropped two wishes without a word (a
box for pasting more notes; a note beside each fact). So the plan now lists
every part of the brief, in its own words, as built, partly built, left out,
can't do, not understood, or for you to judge. The record keeps the list with
what the checks found for each part. A new check compares the list with the
brief itself and fails if any word of the ask is in no line.

| Round | Builder | Brief | Checks | Mends | Replay | Result |
|---|---|---|---|---|---|---|
| 3 | bb11c48 | sealed-7, Spanish verbs | 13 of 13 | 1 | same | passed |
| 3 | bb11c48 | sealed-8, astronomy | 11 of 11 | 0 | same | passed |

Read by eye against both briefs: every request is in the list, and nothing is
called built that is not there. The list errs on the careful side, so some lines
say "not understood" where a person would see no request. That commit's test file
had merge marks left in it by mistake; the builder and checker did not change
afterwards. Briefs 5, 6 and 9 to 12 are unopened.

Records from rounds 1 and 2 replay with the builder of their own round. With the
newer builder their plans differ, because they have no such list.

## Limits

- The reader works by word rules, in English. Unusual wording ends up under
  "I did not understand", or is missed as above.
- Everything on a site comes from the notes in the brief: no pictures, sound,
  outside facts or internet.
- Checks need Edge or Chrome. Without one a run ends as "unchecked", never as
  "passed".
- Both briefs were written by a model. No person's brief has been tried.
- The proof runs were on Linux only. The tests also pass on Windows on GitHub.

## Run it

    python benchmarks/study_sites/run.py benchmarks/study_sites/sealed --out NEW_FOLDER
    python -m kosika.cli study-site replay benchmarks/study_sites/results/round-3/sealed-7 --out NEW_FOLDER

`practice/` holds the briefs the builder was fitted to: 19 by the same model, 3
written by hand, all passing. With sealed-1 and sealed-2 that makes 24. Their
passes prove little.
