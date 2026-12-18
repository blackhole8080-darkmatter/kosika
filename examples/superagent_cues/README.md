# Shot Cue specialist: a first learning worker for a superagent

The worker proposes contact, cut and answer timings in milliseconds for a shot. It cannot read a track, render, edit files, send messages or publish. Treat the numbers as a starting point for a human editor, not as a judgment about artistic quality. The first example is based on the silent timing study *The Quiet Signal*.

## How a parent calls it

1. `list_specialists` returns the versioned capability, its input, its output and access (`none`).
2. `dispatch` accepts only the listed capability ID and a bounded brief/duration, then makes a typed call to the specialist. An unsupported request returns `unavailable` rather than dispatching an arbitrary name.
3. The specialist gives its configured model one chance to repair a rejected plan. Kosika checks the integers, minimum holds, cue order/spacing and end margin. An accepted proposal can be written to a per-program lesson store; a rejected proposal is not useful evidence.
4. Python's `learn by` keeps an exact match, scoped to this workflow/model and a versioned key covering duration and brief. An exact repeat rechecks the saved proposal against the same gate. A different duration is a new request, not a license to reuse the previous answer. A rejected or unavailable result is not a cue plan. The trace records the result and a lesson hit; replay uses the trace rather than a provider.

Future integration: expose versioned, explicitly registered capability cards to Kosi; pass only the inputs needed for the task; keep lesson stores per project and verify before reuse; require review before broadening trust or sharing a lesson across workers. Don't inherit a superagent's grants. No live Kosi/Studio hooks, cross-agent memory, model training or automatic application of an edit are part of this example.

## Run without a key

From the repo root, with Kosika installed. Use a fresh path instead of `cue-eval` if it already exists.

```sh
kosika test examples/superagent_cues/main.kos
kosika run examples/superagent_cues/main.kos --workflow list_specialists --json
kosika learn-eval examples/superagent_cues/main.kos --tasks examples/superagent_cues/tasks.json --output cue-eval
```

The evaluator exercises the specialist directly because this revision's census does not count model events inside a child workflow. It verifies both cold and warm results and replays every trace. The 12-second cold case supplies one deliberately bad response, then a valid one; an 8-second case uses the same brief with its own answer. The benchmark is fixture-backed, not a test of live model quality. Its `live_model` metrics count fixture responses as model calls.

To run through the dispatcher instead, choose a new working folder or a fresh `cue-lessons` path. The second command here supplies no model binding:

```sh
kosika run examples/superagent_cues/main.kos --workflow dispatch --input examples/superagent_cues/input.json --model-fixture examples/superagent_cues/responses.json --memory cue-lessons --trace cue-cold.jsonl --json
kosika run examples/superagent_cues/main.kos --workflow dispatch --input examples/superagent_cues/input.json --memory cue-lessons --trace cue-warm.jsonl --json
kosika replay cue-warm.jsonl
```

On Python the exact repeated request returns the same proposal. Go checks the same cold proposal, but does not keep or recall verified model steps at the tested revision. An unbound warm Go run returns `unavailable`. Keep the verifier; enabling Go to recheck and reuse verified lessons is follow-up work, not claimed here.
