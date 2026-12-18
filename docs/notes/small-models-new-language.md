# How small coding models learn a new language

Research note written 8 December 2026 by Kosika's research mode, first
prototype: five free sources on teaching small code models a language they
barely saw, and what Kosika needs to do the same for `.kos`.

## Status, 9 December 2026

The note's first lever, verified examples and checks, was taken up in the
engine rather than in training so far:

- **#109** scorecard for the builder (tokens read per attempt).
- **#110, #111** shorter prompts: the guide parts a spec needs plus its two
  nearest examples. Median prompt 19,010 to 11,284 characters.
- **#112** Kosika mends a small model's shape mistakes and keeps the mend only
  if it gets further. A replay of a 3B model's 3 December answers went from
  6 to 14 of 40 specs. This is a replay, not a fresh live run.
- **kosika-agents #30** (open): the router tries the small model first, checks
  its Kosika program, and only then escalates.

Still missing: the translation pipeline for hundreds of verified examples,
the LoRA export, and a Kaggle run measured on the fresh set.

## The five sources

All five agree that a verifier that runs code and checks its output is the
core, and that small models learn syntax quickly but meaning much more slowly.

| Source | What they tried | What they found |
| --- | --- | --- |
| [Syntax Without Semantics](https://arxiv.org/abs/2605.15607) (COLM 2026) | A language unseen in pretraining (PyLang, 352 problems); Qwen3 4B, 8B, 32B fine-tuned several ways | Fine-tuning taught syntax fast; nothing closed the meaning gap. Python beat PyLang by up to 19%. Models picked the right algorithm 80% of the time but could not write it in the new language |
| [Agnostics](https://arxiv.org/pdf/2508.04865) (2026) | Tasks as stdin to stdout, one verifier for any language, GRPO reward 1 only if every case passes | Qwen3-4B: Lua 11 to 23, Julia 10 to 22, Fortran 0 to 15 pass@1. Qwen3 1.7B and Llama 3.2 3B did not improve. Partial credit was gamed, so they dropped it |
| [MultiPL-T](https://arxiv.org/abs/2308.09895v4) (2023) | Translate Python with its tests into the low-resource language; keep only passing translations | Tens of thousands of checked examples; better than training longer |
| [Selective Left-Shift](https://arxiv.org/html/2607.07748) (WSO2, 2026) | Compiler and test feedback offline, LoRA fine-tune, then GRPO on difficulty-filtered tasks | Qwen3-8B Julia 68.6 on MultiPL-E; under 1,000 examples and about 500 RL tasks, about $54 of compute |
| [Survey: low-resource and domain-specific languages](https://arxiv.org/pdf/2410.03981) | Survey | Fine-tuning (often LoRA), prompting with error feedback, retrieval, constrained decoding. Gaps: little data, no standard benchmark |

## What this means for Kosika's small models

On the laptop's 3B model, verified examples and fine-tuning are the realistic
lever; reward training is for 4B and up on a free GPU.

- **Data beats prompting once the guide is in.** A longer guide helps only
  when the model starts near 0.
- **Small is a hard floor for reward training.** No gain at 1.7B or 3B, so
  fine-tuning on checked data comes before GRPO.
- **All or nothing.** A task passes only when every test passes in both engines.
- **Measure meaning, not only syntax.** Count "does not parse or check" and
  "runs but wrong answer" separately, on a fresh set never tuned on.
- **Small data is enough to start.** Under 1,000 examples per language.

## What Kosika has and is missing

Checked against `studio` 4bc03de on 8 December 2026.

| Step | Kosika then | Missing |
| --- | --- | --- |
| Guide in the prompt | AGENT_GUIDE.md; scoreboard `notes` mode | Measure a longer guide only on tasks that start near 0 |
| One verifier | `kosika test` and `kosika check`; both engines must agree | A stdin to stdout task format |
| Verified data | 30 scoreboard tasks, 40 spec-eval specs, `--grow`, `lessons` | A Python-to-`.kos` translation pipeline keeping only passes: hundreds of examples |
| Fine-tune on it | `kosika train` trains a citation ranker only | Export to a LoRA training file and one Kaggle run |
| Reward by tests | Nothing | GRPO on 4B or more, later |
| Fresh held-out set | Tasks 21 to 30, never tuned on | Split failures; a bigger `.kos` benchmark |

Left-Shift's own Julia base score disagrees with itself (44.0 in a table,
28.3 in the text), so only its final numbers are used here.
