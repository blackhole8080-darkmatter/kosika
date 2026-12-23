# The officer's exam, 2026-12-23

`run.py` marks `examples/officer/`. The answer key is written separately, in
Python.

## Finding its own way, with no model

    python benchmarks/officer/run.py plan --engine ENGINE

| 100 goals, fixed seed 20261223 | |
|---|---|
| handled correctly | 100 |
| everything asked for was reached | 53 |
| could not be fully reached, and it named what was missing | 47 |
| changed its plan after a skill failed | 5 |
| different plans used | 24 |
| time for all 100, Go engine | 7.7 s |

No plan is written in the program. The skills are, and so are their rules:
this is an exam in putting known skills together, not in inventing new ones.

## Being taught by a small free model

    python benchmarks/officer/run.py teach --engine ENGINE --model M --model-url URL

Eight lessons, up to three tries each, on a computer with 4 processor cores
and no graphics card. Each formula is worked out on four examples and the
model is shown two of them.

| Teacher | Lessons kept | New questions right afterwards, with no model |
|---|---|---|
| Qwen3 4B instruct 2507 (Q4_K_M) | 8 of 8 | 8 of 8 |
| Qwen2.5 3B instruct (Q4_K_M) | 4 of 8 | 4 of 4 |

A lesson took 24 to 40 seconds with the 4B, once. Using it later takes no
model. The 3B's wrong formulas were refused, and none got into the memory.

One run of each. The wording of the lesson was adjusted while looking at the
first three lessons and the 3B, then left alone.

## Not finished

`ask` puts the same goals straight to a model, for comparison. It was stopped
after 2 goals of 12 because each took minutes here. Both answers were right,
so nothing here shows that the officer is more accurate than a model.
