# Kosika virtual specialists

A virtual specialist is a **model-slot wrapper**, not a newly trained set of
weights. It calls the base model the host has authorized, retrieves relevant
passages from configured local Kosika sources, and adds the passages to that
request with source/line citations. The specialist cannot add tools or bypass
Kosika's model-call, approval, input, or output checks.

The starter profile `kosika-specialist.json` points at the language guide,
getting-started guide, Python/Go runtime, and example programs. `.kos` files
are checked before they are indexed. In a directory, intentionally invalid
`.kos` examples are skipped; if a single file is configured directly and it
does not check, profile loading fails. Retrieval is lexical and bounded, not
embedding-based in this first version.

Run a declared agent with an offline fixture to verify the wiring:

```sh
kosika agent examples/test_host.kos --agent monitor \
  --task "Explain how Kosika model calls are bounded" \
  --model-fixture answers.json \
  --virtual-model examples/virtual_models/kosika-specialist.json
```

For a live provider, replace `--model-fixture answers.json` with
`--model qwen2.5:7b` (or another host-authorized model), and optionally set
`--model-url` / `KOSIKA_MODEL_URL`.

## Verified examples

To make a prior answer available to the specialist, add it to
`verified_examples` in the profile only after a person or a deterministic
acceptance check has verified it. Every example requires a task, answer,
`"verified": true`, and at least one evidence object:

```json
{
  "task": "Explain model call budgets",
  "answer": "They cap model invocations.",
  "verified": true,
  "evidence": [
    {
      "source": "../../KOSIKA.md",
      "line": 120,
      "quote": "An execution budget limits model calls."
    }
  ]
}
```

The evidence source must be among the configured sources, the line must exist,
and the quote must match that exact line. Answers are never added automatically
from agent output. To review a candidate JSON file containing `task`, `answer`,
and `evidence` (the evidence objects above), run:

```sh
kosika virtual-model add-example \
  examples/virtual_models/kosika-specialist.json candidate.json
```

Kosika prints the answer and exact source quotes, then requires an interactive
yes before saving. Non-interactive runs are refused. Acceptance rechecks the
profile and source snapshot under an exclusive lock and writes atomically; if
either changed after review, the candidate must be reviewed again. A changed
source snapshot changes the agent plan identity, so durable resumes and
approval hashes cannot silently carry over to different specialist knowledge.

## Trained ranking

A profile can read its passages with learned weights instead of shared words.
Training uses the profile's own verified examples: each cited passage is a
positive and passages with no citation are negatives, so nothing is learned
from model output.

```sh
kosika train ranker examples/virtual_models/kosika-specialist.json \
  --output examples/virtual_models/kosika-specialist.ranker.json
```

Before keeping a checkpoint, score it on examples it was not trained on:

```sh
kosika train eval examples/virtual_models/kosika-specialist.json \
  --holdout 1 --min-accuracy 0.8 \
  --output examples/virtual_models/kosika-specialist.ranker.json
```

Whole verified examples are held out (never split by passage), the rest are
trained on, and the gate fails with exit code 1 when held-out accuracy is below
the threshold. A checkpoint that misses the gate is not written. The same run
scores the lexical rule Kosika used before training -- read only passages that
share a word with the question -- on those same held-out pairs, so the trained
number is reported next to its baseline and the difference between them. At
least two verified examples must remain for training; `--min-train-examples`
can lower that on purpose, but a ranker fitted on one example is refused by
default, because its held-out score measures that example rather than any
ability to generalize.

## Virtual model OS

`kosika vmos` is the layer that turns trained weights into something an agent
can run on. Each model is a card naming its artifact, a sha256 of the weights,
the capabilities and tools it serves, and the cost it measured here:

```sh
# train, gate, and register in one step
kosika vmos adapt examples/virtual_models/kosika-specialist.json \
  --name kosika-specialist --capability retrieve --root .kosika/vmos

kosika vmos list
kosika vmos resolve --capability retrieve --record
kosika vmos bench examples/virtual_models/kosika-specialist.json
```

Speed is measured, never assumed. `adapt` times the new ranker over the
profile's own passages and records milliseconds per question; `resolve` picks
the fastest card that has a measurement and refuses to choose between cards
that have none. A `--lexical` card has no weights at all, so an agent can run
with no model, and a ranker card runs inside this process with no GPU and no
service.

A card can also be a model that answers somewhere else. The card names the
model and the endpoint, and names the environment variable holding its key,
never the key itself:

```sh
kosika vmos register --name fast-llm \
  --model qwen2.5-coder:7b --endpoint http://127.0.0.1:11434 \
  --protocol ollama --capability answer --key-env KOSIKA_MODEL_API_KEY

kosika vmos call --capability answer --prompt "Explain the retry policy" --record
kosika vmos bench --card fast-llm
```

`call` resolves a need and asks the chosen model; `bench --card` asks one real
question and keeps the latency it measured on the card, so a provider competes
for "fastest" with evidence rather than a guess.

A provider card can also be measured against answers a person already verified:

```sh
kosika vmos score --name fast-llm \
  --profile examples/virtual_models/kosika-specialist.json --limit 5
```

`score` asks the model each verified question and measures how much of the
verified answer's content words it actually said. That number is kept on the
card, with the latency it took, and written to `scores.jsonl` so the
measurement can be replayed. It is a recall measure: a paraphrase that reuses
none of the verified words scores low, an empty answer scores zero, and every
card is asked the same questions, so `resolve --prefer smartest` compares like
with like. `--min-accuracy` exits 1 below a threshold but still records the
measurement -- a miss is a fact worth keeping, not a discarded attempt.

Every answer also feeds a latency ledger, `latency.jsonl`, with the
milliseconds it measured and nothing else: no prompt, no answer text. A card's
speed is the median of its last 20 measured calls for the model it names, so a
single probe on a cold endpoint moves the number rather than becoming it, and
pointing a card at a different model starts its history over instead of
lending it the old model's speed. The card records how many calls the median
covers, and `vmos list` prints it as `median of N` once there is more than
one. A hand-written `--latency-ms` is a claim, not a sample: the first real
call replaces it.

The p95 of that same window is kept on the card beside the median, because a
median hides the calls that made someone wait: a model at 40 ms that stalls
for two seconds occasionally looks fast by median alone. It is nearest rank,
not an interpolated quantile, so with only a few samples it lands on the
slowest one seen rather than inventing a number nobody measured. `vmos list`
and `vmos resolve` print it as `p95 N ms`; ordering for `--prefer fastest`
still uses the median, so the tail is visible to whoever is choosing -- and to
the `dispatch.jsonl` entry they replay -- rather than silently rewriting what
"fastest" means.

When a slow call costs more than average speed saves, ask for the tail
directly:

```sh
kosika vmos resolve --capability answer --prefer steady
```

`steady` orders on the measured p95 and breaks ties on the median, so a card
that is quick on average but stalls now and then loses to one that is merely
consistent. It refuses when no candidate has a tail from at least two calls:
a preference that needs a measurement says so instead of falling back to the
median and calling it steady.

Selection also watches the shape of the tail, not just its position. When the
chosen card's measured p95 is more than twice its median, `resolve` and `call`
print a warning naming the spread and, when one exists, a candidate with a
calmer tail; the warning is recorded in `dispatch.jsonl` beside the decision.
The guardrail reports rather than overrides: a stalling card is sometimes the
only one that serves a capability, so refusing it would leave the capability
unserved, while saying nothing would let a model that occasionally stalls pass
for a smooth one.

The default is twice the median, and `--tail-spread` sets it per call:

```sh
kosika vmos resolve --capability answer --tail-spread 3
```

A larger factor warns only about wider stalls, which suits a workload where a
brief pause is tolerable; `--tail-spread 1` warns about any gap at all. The
factor used is written to `dispatch.jsonl` with the decision, so a replay can
tell a quiet choice from one whose threshold was loosened. Values below 1 are
refused -- a p95 is never smaller than its median, so a lower limit would
warn about every card and mean nothing.

Set the default once for a registry with:

```sh
kosika vmos config --tail-spread 3
```

It is stored in `registry.json` under the model root, and `resolve`, `call`,
`run --capability` and `virtual-model serve --capability` use it whenever a
call gives no factor; `vmos config` on its own prints the current setting, and
`--tail-spread` on a single call still overrides it. A `registry.json` that
exists but cannot be read, or names an unknown field or schema, is refused
rather than treated as absent: a guardrail quietly reverting to 2x is a policy
change nobody asked for. `vmos list` prints the setting above the cards and
includes it as `tail_spread` in `--json`, so the guardrail in force is visible
without asking `config` separately.

The guardrail can also refuse. With `--require-calm`, a card whose measured p95
exceeds the factor is removed from candidacy before ranking; if that leaves no
candidate the resolution fails with the spread of every card it rejected, and
the reason names what it skipped:

```sh
kosika vmos resolve --capability answer --require-calm
```

A card with no measured tail is not rejected -- there is no evidence against
it -- so lexical and ranker cards keep working under the flag. Refusing is
opt-in because a stalling card is sometimes the only one that can answer at
all, and the default warning leaves that choice with the operator.

Each resolution that reports a stall, or rejects one under `--require-calm`,
counts a trip in `stalls.json`: one small entry per card with its count, its
last spread, and when it last happened -- never the prompt or answer. The file
is rewritten atomically and bounded by the number of cards that have stalled,
not by the number of requests, so a server resolving for months reads the same
bytes as on its first day. `vmos list` prints `tail trips: N (last Xx)` on the
card's line, and `--json` carries the same counts under `guardrail_trips`.
Counting happens on the guardrail's action rather than on `--record`, so a
flagless `resolve` still counts. Deleting `stalls.json` resets the counts, and
a file that cannot be understood is refused rather than read as zero trips.

Cards live under `--root` (default `.kosika/vmos`). Weights are copied in and
checked against their digest on every scan; a card whose weights changed is
reported as unusable rather than used, and `resolve` refuses while any card is
unusable. `resolve --record` appends each choice to `dispatch.jsonl`, so a
decision can be read back afterwards.

Add `"ranker": "kosika-specialist.ranker.json"` to the profile to use it. The
checkpoint carries its hyperparameters, its training metrics and a digest over
the weights: a hand-edited weight is refused on load, and a different digest is
different knowledge, so an agent's plan identity changes with it. This trains a
few thousand weights -- a ranking model, not a language model.

Profiles use schema `kosika.virtual-model/v1`; their paths are relative to the
profile file. Supported source files are `.kos`, `.md`, `.py`, and `.go`. Keep
sources limited to material you intend to send to your configured model
provider; a hosted provider receives retrieved content as part of the model
request.

## Kosika-authored generative-model proof

`tiny_char_model.kos` uses `std/nn.kos`—a neural network and gradient-descent
trainer written in Kosika—to train a small character-level next-symbol model.
The `main` workflow evaluates and returns a typed artifact candidate. The
`generate` workflow accepts a model record, while `sample_saved` accepts the
complete saved artifact produced by `--result-json`, without retraining.

Reproduce the proof from the repository root with the installed Python 3.12
runtime if Strawberry's bundled Python cannot start:

```sh
python -m kosika.cli check examples/virtual_models/tiny_char_model.kos
python -m kosika.cli test examples/virtual_models/tiny_char_model.kos
python -m kosika.cli run examples/virtual_models/tiny_char_model.kos \
  --input examples/virtual_models/tiny_char_model.input.json \
  --trace examples/virtual_models/tiny_char_model.trace.jsonl \
  --result-json examples/virtual_models/tiny_char_model.artifact.json
python -m kosika.cli run examples/virtual_models/tiny_char_model.kos \
  --workflow sample_saved \
  --input-result examples/virtual_models/tiny_char_model.artifact.json \
  --trace examples/virtual_models/tiny_char_model.generate.trace.jsonl \
  --result-json examples/virtual_models/tiny_char_model.sample.json
```

The network, training loop, artifact eligibility rule, evaluation record, and
saved-weight sampling are Kosika workflows. `main` refuses promotion unless
the training loss falls and the fixed, seeded sample is exactly
`abababab`. The CLI’s generic `--result-json` serializer is a runtime boundary,
not model policy: it exports the checked result, exact inputs, workflow name,
program identity, and SHA-256 digests. `--input-result` verifies that envelope,
then passes its typed result only to a one-record-input workflow whose declared
record type matches the source workflow’s output. The envelope digest detects
accidental edits; it is not a signature or proof of who produced it.

The fixture uses a 16-character `abab...` corpus, seed 7, 20 passes, and a
one-hidden-layer network with 42 trainable parameters. In the current Python
reference run, training-set loss fell from about `1.29147` to `0.00760` in
`7.20` seconds, and the saved-artifact Kosika workflow generates `abababab`.
This pipeline is not a speed improvement: it proves language-level lifecycle
logic. These are toy-corpus checks, not held-out validation. They do not
establish generalization or foundation-model ability.

This is only an end-to-end language/runtime proof on a tiny repeated two-symbol
pattern. The loss is training-set loss, not held-out validation; the sample
does not establish useful generalization, broad language ability, or
foundation-model capability. MayaOS can now inventory and locally load this toy artifact through the pinned
Kosika policy described below. General model serving and agent dispatch are
not implemented by this slice.


## MayaOS local Kosika-artifact store

The reusable implementation now ships in `std/tiny_char_model.kos`. The example
imports that module and retains its self-tests. The bundled Kosika
`validate_artifact` workflow checks schema versions, alphabet, exact network
shape, bounded weights and biases, training configuration, and evaluation
consistency. It reproduces the recorded sample from the actual weights before
admitting the artifact. `infer_artifact` validates again and bounds the requested
prefix and generated-token count.

After the train/export commands above, use these commands from the repository
root (each command is one line, suitable for PowerShell):

~~~powershell
python -m kosika.cli vmos import-kosika --name tiny-char --source examples/virtual_models/tiny_char_model.kos --artifact examples/virtual_models/tiny_char_model.artifact.json
python -m kosika.cli vmos sample-kosika --name tiny-char --prefix a --tokens 7
python -m kosika.cli vmos list-kosika
~~~

All commands accept `--root PATH`, defaulting to `.kosika/vmos`. Use the same
root as MayaOS's `KOSIKA_VMOS_ROOT` to see the artifact in its authenticated
read-only model inventory. No writable HTTP endpoint was added. Inventory
contains neither weights nor local paths and reports damaged entries as a
problem count.

The import command prints a revision digest. A valid import atomically selects
its new revision; a rejected import leaves the previous selection untouched.
To select a retained revision, run:

~~~powershell
python -m kosika.cli vmos rollback-kosika --name tiny-char --digest DIGEST_FROM_AN_EARLIER_IMPORT
~~~

`kosika/model_artifacts.py` is the host boundary: bounded JSON reads (256 KiB),
generic export verification, hashing, atomic storage, and calls to the bundled
Kosika runtime. It never executes code named by an artifact. Snapshots pin the
Kosika policy identity; a policy change requires an explicit new import rather
than silently treating old validation as current. The generic envelope helpers
are shared with the CLI in `kosika/run_results.py`.

This store is isolated from ordinary provider/ranker routing. Its only current
capability is toy character sampling, not chat, coding, or a general model API.
The recorded loss remains a training claim checked for consistency, not an
independently reproduced experiment. Digests do not provide signatures or
protection against a malicious local writer who can replace both data and
hashes. Tests exercise rejection, snapshot integrity, explicit rollback, CLI
sampling, and MayaOS inventory without changing the user's default registry.


## Typed calls from Kosika workflows

`sample_artifact.kos` imports the request and response records from
`std/artifact_call.kos`. Its declared `local_sampler` uses the existing
`use_model` syntax. The `main` workflow samples once; `twice` feeds the first
sample into the next call under a two-model-call budget. No orchestration
script or new language syntax is needed.

The host grants one declared sampler access to one retained snapshot. Both the
snapshot digest and bundled inference-policy hash are required. After importing
the toy artifact as `tiny-char`, these PowerShell commands copy those public pins
from the inventory and run the example:

~~~powershell
$Models = python -m kosika.cli vmos list-kosika | ConvertFrom-Json
$Pins = $Models.models | Where-Object { $_.name -eq 'tiny-char' }
python -m kosika.cli run examples/virtual_models/sample_artifact.kos --input examples/virtual_models/sample_artifact.input.json --artifact-model local_sampler tiny-char $($Pins.digest) $($Pins.policy_hash) --trace sample-artifact.trace.jsonl
~~~

For another registry, add `--root PATH` to the list command and
`--vmos-root PATH` to the run command. Add `--workflow twice` to run the second
example. The fixture asks for seven new characters after `a`. The single-call
result is `abababab` together with `snapshot_digest` and `policy_hash`.

The grant never follows a later active-pointer change. Missing, modified, or
policy-incompatible revisions fail; there is no remote-provider fallback.
`--artifact-model` cannot be mixed with provider, fixture, capability, or
environment binding modes. Binding rejects agent use, derived thinking models,
plain chat, and provider/deployment configuration. The adapter rejects tool
requests and corrective conversation retries rather than treating this sampler
as a general assistant. Direct calls outside a runtime execution are refused.

Validation and inference share one local five-second cooperative deadline and
local work caps. Their function calls, loops, and steps also consume the parent
workflow's counters; cancellation and the parent's deadline apply throughout.
Each `use_model` consumes one parent model call. JSONL traces retain the typed
arguments, result identities, and parent execution counts; ordinary replay does
not need the model registry. Inner inference events are not separately merged
into that outer trace. File reads remain bounded but are not hard-interrupted.

Here `tokens` means new characters, bounded to 128 by the Kosika toy policy.
No LLM token usage is fabricated: a host total-token accounting budget fails
closed when usage is unknown. A host output cap smaller than the requested
character count is refused; that guard is not a tokenizer or a quality measure.
The sampler still cannot chat, write code, or power a useful coding swarm.
