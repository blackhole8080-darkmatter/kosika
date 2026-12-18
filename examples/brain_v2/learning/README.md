# Brain v2, area 4: Checked Learning

A tiny study worker proposes a total for a question such as "6 groups of 7 notebooks." The answer key recomputes the total. It rejects a wrong proposal and allows one retry; if no proposal passes, it returns unavailable. We already know the arithmetic here: it is a simple, inspectable test of memory, not a use case that needs a model. A fixture supplies 41 then 42 without network access. The same exact checked question can be reused offline on Python; this is not model training, learning taste, or transfer to similar problems.

The host selects separate private folders for each project and skill version. This sample does not choose scope from the prompt or let projects share books. Project B starts empty; it cannot recall Project A's answer unless a host improperly gives it A's book. Treat the traces and books as private. `inspect_trace.py` prints only the relevant model-return status, not the input, answer or path. The workflow itself says `source: see_trace` rather than guessing whether the answer came from a fixture or a lesson.

Run from the repo root, using fresh names for the stores and traces. The stores are created by Kosika; the trace filenames below are relative to the current scratch folder for simplicity:

```text
kosika test examples/brain_v2.kos --with-imports
kosika run examples/brain_v2.kos --workflow use_learning --input examples/brain_v2/learning/question.json --model-fixture examples/brain_v2/learning/fixture.json --memory new-study-project-a --trace study-cold.jsonl --json
python examples/brain_v2/learning/inspect_trace.py study-cold.jsonl
kosika run examples/brain_v2.kos --workflow use_learning --input examples/brain_v2/learning/question.json --memory new-study-project-a --trace study-warm.jsonl --json
python examples/brain_v2/learning/inspect_trace.py study-warm.jsonl
kosika run examples/brain_v2.kos --workflow use_learning --input examples/brain_v2/learning/question.json --memory new-study-project-b --trace study-private.jsonl --json
python -m pytest -q tests/test_brain_v2_learning_example.py
```

Cold checks 42 after rejecting one fixture answer. Warm on Python checks the same 42, and the trace explicitly reports exact saved lesson reuse. An empty Project B or `not-same.json` (reversed groups/items, still 42) is unavailable without a provider. `invalid.json` and `stale.json` refuse before calling the provider. A separate held-out fixture (`held-out.json` with `held-out-fixture.json`) proposes 116 then 117. For a no-learning negative control, pass `bad-fixture.json` on a fresh store with `question.json`: two bad answers, unavailable, and no lesson. The Python tests compare 32 more cold/warm results against repeated addition and check replay, corrupted-lesson refusal, input and version refusal, and cross-project isolation with separate stores.

PowerShell: append `| ConvertFrom-Json | Select-Object -ExpandProperty summary` to any `--json` run to display only the sentence. Go checks the same cold fixtures and passes the deterministic gate, but does not persist/reuse verified answers at this revision. The Go warm result without a provider is unavailable. This patch does not change either runtime or the existing Studio Brain memory.
