# Nexus improves Kosika by itself

Once a day a free GitHub machine wakes Nexus for one round. The laptop can be
off. GitHub starts scheduled work when it has room, so the hour varies.

1. **Read.** Nexus reads open libraries, new arXiv papers and new versions of
   the software it uses. Sanjaya (kosika-agents) reads the news feeds of Go, Rust,
   Hugging Face, OpenAI and Ollama for it. The full list is in `kosika/nexus_sources.py`.
2. **Choose.** Rules written in Kosika (`kosika/app_assets/nexus_round.kos`)
   pick the small functions that help most: the Brain, networks, the language,
   science. What Kosika already has is left out. Beside them it takes small parts of
   Kosika itself that are still Python (`kosika/nexus_own.py`), so that Kosika can one day
   stand without Python.
3. **Write.** A free model on that machine (qwen3 4B) writes each one in Kosika.
4. **Test.** The examples the original authors published are the exam. For a part of
   Kosika, the exam is what the Python function answers today. The
   model never sees every third one. Both engines must get all of them right.
5. **Merge.** What passed goes to `std/found.kos` on the branch `nexus/work`. All
   of Kosika's tests and the Windows installer check run on that commit. If every
   one passes, Nexus adds it to `studio`. If Kosika changed meanwhile, it tries
   again next round.
6. **Tell.** A summary goes to the issue "Nexus's work log", and GitHub sends it to your
   phone and laptop. The first round after a week or a month ends adds a report on
   it: what changed in Kosika, what was thrown away and why, what was learned, and
   what went wrong.

A part that is written again in Kosika is not used in place of the Python one by itself.
That switch is a change people make and merge.

Papers, news and new versions are only told, with their source. Nexus does not act on them.

## On the laptop too

`python -m kosika.nexus_laptop` runs a turn on the laptop, on up to four functions.
GitHub takes the best six finds on the shelf and the laptop the ones after them, so the
two never write the same one. The laptop saves each try on the branch `nexus/laptop`
and changes nothing else. The next round on GitHub puts those programs through the whole
exam again, and only that round merges.

A turn does nothing on battery, with less than 4.5 GB of memory free (1 GB
once the model is loaded), while Kosika's
smallest model is being trained, or when the work log is closed. If Ollama is off, the turn
starts it and stops it again. Nothing starts a turn by itself: it needs a scheduled task, which its owner has to allow.

## The one permission

Nothing runs until `nexus/permission.json` is merged into `studio`. Nexus reads
that file only from `studio`, so it cannot give itself anything.

| Nexus may, without asking | Nexus may not |
| --- | --- |
| read the sites on its list | merge anyone else's work, or skip a check |
| write small functions in `std/found.kos` | change any other part of Kosika |
| run Kosika's tests | install anything on your laptop or phone |
| push to its own branches, `nexus/work` and `nexus/laptop`, and merge its own files once every check passes | spend money or use a paid service |
| write one public summary after each round | post anywhere else, sign in, or read private things |
| run once a day on GitHub | delete anything, or change its own permission |

The limit to its own files is kept by Nexus's own code. GitHub's key for the job could
write to other branches too, so the steps where the model works never get it.

## Stop it

Close the issue "Nexus's work log". It is checked when a round starts and again
before anything is saved. Open it again to let the rounds go on. Removing
`nexus/permission.json` from `studio` stops them too.

## See it

- Ask Nexus "what have you built?" in its window, or "what have you built this week?".
- Run one round now: GitHub, Actions, "Nexus round", Run workflow.
- `nexus/journal.jsonl` on `nexus/work` holds every round, the failures too.
