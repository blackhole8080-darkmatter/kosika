# What Kosika remembers, and where

Kosika keeps memories in several stores. Each one is written by its own part
and has its own rules, and they stay separate on purpose: Brain v2
(`examples/brain_v2/README.md`) keeps the Brain's episodes and working memory
apart from checked lessons, and each project's lessons stay private to that
project.

One door reads them all, **read only**: `kosika memory` (`kosika/memory_door.py`).
It merges nothing, writes nothing and moves nothing. A project's folder is read
only when the caller names it, so one project's lessons never show up while
you work on another.

```text
kosika memory map --project path/to/project-memory
kosika memory recall "parse dates" --project path/to/project-memory
kosika memory recall "parse dates" --no-brain --no-kosi --project A --json
```

Every hit says which store it came from and how far it was checked, in that
store's own terms. Matching uses words only: no model is called and nothing
leaves the computer.

## The stores

| Store | Where | Written by | Checked? (what the door says) |
|---|---|---|---|
| Brain episodes | Brain folder `timeline.json` (`KOSIKA_BRAIN_MEMORY`, else `~/.kosika/ai/lessons`) | `std/brain_core.kos` `brain_record`; Kosi via `kosika/kosi_memory.py` | `passed` / `failed` / `unchecked`, as kept. `passed` only with a checker |
| Brain talk (working memory) | Brain folder `working.json`, one talk per day | `brain_core.kos` | `unchecked` |
| Kosi's taught lessons | Kosi home `memory/brain.json` (`KOSIKA_KOSI_HOME`, else `~/.kosika/kosi`), `kind: lesson` | Kosi window's Remember | `taught by you` |
| Program memories | `run --memory DIR` → `DIR/<name>.json` | `remember … in NAME` (`kosika/memory.py`) | `not checked here` |
| Learned answers (lessons) | `DIR/lessons/<step>-<hash>.json` | `learn` steps (`kosika/lessons.py`); Brain v2 Learning (`examples/brain_v2/learning`) | `kept after acceptance; rechecked before reuse`. The engines check a lesson again before reusing it, so seeing it here is not reusing it |
| Remembered step results | `DIR/steps/<digest>.json` | `step` units (`kosika/remembered.py`), same format in both engines | `not checked here` |

A Brain v2 project store, such as `run_core.py --project-root X` →
`X/private-brain-lessons/learning-v1`, is a memory folder like any other: name
it with `--project` to read it.

### Not stores on disk

* The Mind layer (`kosika/mind.py`) works on a knowledge graph that the host
  passes in for one run. It writes files only when asked to share a change
  with peer folders (`mind-delta-*.json`).
* Brain v2's Core door (`examples/brain_core_door.kos`) routes typed requests
  to skills. It keeps nothing except Learning's lessons, which are listed
  above.

## Modules with no runtime users

These modules are imported only by demos and tests, not by any runtime path:
`memory_tiers`, `maths_memory`, `graph_store`, `cognitive`, `brains` (used only
by `networks.py`, which nothing imports), and `brain_skills`. They are left in place. Retiring them
waits for Aryan's yes.
