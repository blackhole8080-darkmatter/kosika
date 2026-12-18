# Coder v4 research plan

Plan written 16 November 2026: teach Kosika's own 1.5B coder model to write
Go, judged by the Go compiler and tests. Kosika's digest agent read 15 arXiv
papers across 5 topics (abstracts only, free Groq), and 8 more were checked
against the failures seen. The answer was consistent: don't just give it more
data; make the compiler and tests the judge, both when building the data and
when the model answers. Budget: nothing paid (Kaggle T4 + laptop).

## Status, 9 December 2026

- The own-model scorecard stood at **1 / 8** (v2) and **0 / 8** (v3). The v4
  training set was prepared; the Kaggle run has not been done.
- Ideas 1 and 6 (feedback loop, real helpers in the prompt) moved into the
  Kosika builder rather than the Go coder: worked examples and fix hints in
  checker errors (#98, #99), shorter focused prompts (#110, #111), and Kosika
  mending a small model's shape mistakes (#112: 6 to 14 of 40 specs on a
  replay). See [small-models-new-language.md](small-models-new-language.md).
- kosika-agents #30 (open) adds the router check: small model first, escalate
  only when its Kosika program fails the check.

## Which idea fixes which Go failure

| Failure seen | Example | Fixed mostly by |
| --- | --- | --- |
| Nonexistent helpers | `undefined: strings.TitleCase` | 1 compiler loop, 6 real helpers |
| Wrong number types | `cannot use x (float64) as int` | 1, 2 checked data, 3 repair traces |
| Python-style code in Go | `for i in range(n)`, `None` | 2, 3 |
| Logic wrong but compiles | tests fail, build passes | 4 pick by tests, 5 RL reward |

## Ranked ideas, all free

1. **Compile-and-retry loop (no training).** Run `go build` and `go vet`, hand
   the exact error lines back, ask for a fix; stop at 2 to 3 rounds. A 1.5B
   writer with a 3B fixer matched a 3B doing both. Evidence: Feedback Over
   Form (2604.21950), RLEF (2410.02089); 2606.31511 found what the feedback
   says matters more than the retry itself.
2. **Only train on Go that compiles and passes tests.** Translate Python
   methods and their tests to Go; keep a pair only if it builds and passes.
   Evidence: MultiPL-T (2308.09895), CoTran (2306.06755), Lost in
   Translation (2308.03109).
3. **Teach it to repair.** Each loop round leaves broken code, the compiler's
   words and the fix; add those triples to training. Evidence: FixAudit
   (2604.05560); repair transfer (2406.14867) is uneven across languages.
4. **Write several, keep the one that passes.** 4 to 6 answers at different
   temperatures, run against tests from the working Python. Evidence:
   CodeChemist (2510.00501).
5. **Small RL run with compiler + test reward (v5 candidate).** GRPO with LoRA
   on Kaggle, curriculum syntax to runs to passes. Evidence: RLVR for small
   models (2605.30478), Agnostics (2508.04865), StepCoder (2402.01391),
   DHRCL (2607.26457).
6. **Show it the real helpers before it writes.** Put real signatures and an
   allowed-helpers list in the prompt; reject calls outside it before
   compiling. Evidence: constrained decoding (2508.15866); 2603.03306 found
   hard constraints can cost accuracy, so check after writing first.

## Suggested order

- This week: ideas 1 + 6 in the coder, rerun the 8-task scorecard, log repair triples.
- Next Kaggle run: v4 = ideas 2 + 3, same unsloth script, same 1.5B base.
- Then: idea 4, then a short GRPO run once v4 clears half the scorecard.
