# Kosika-authored code-ranking pilot

Status: fixture-first feature/scoring slice, structural dataset manifest, cross-file
baseline alignment, and explicit label-review recording implemented. No model has
been trained, promoted, or connected to an agent. Updated 2026-11-10.

`examples/virtual_models/code_ranker/README.md` has the executable commands and
current API. `ranker.kos` owns bounded eight-value feature extraction, one-layer
sigmoid scoring, stable ID tie-breaking, exact canonical named-file priority,
and five-second cooperative workflow deadlines. The supplied nine-parameter
zero-weight model is explicitly `fixture_untrained`.

`dataset.py` checks read-only source integrity and partition structure. The
manifest has 24 PROPOSED label sets, zero verified sets, 12 candidate units in
12 distinct Python files, and 12/4/8 task partitions. Each task has four
candidates from four files; no file or task group crosses partitions. The actual
coder-context comparison is reproduced by `baseline.py` using `build()` and
`brief()` with benchmark files excluded to prevent answer-key leakage. Its real
top-eight results are kept separate from candidate-pool ranks. `LABEL_REVIEW.md`
shows all four source candidates and actual baseline selections per task.

The set remains a small review fixture, not a verified benchmark: task wording
and relevance judgments are author-proposed; semantic disjointness is not
provable from structural checks; the default index is specific to this dirty
checkout; and canonical import relations are unavailable. All 24 labels remain
PROPOSED, so training is not authorized and the loader refuses training
readiness. Do not interpret provisional baseline metrics as model-quality
evidence. User review is the next gate.

`review.py` records those reviews without judging relevance itself. `list`
prints every task's status; `approve` writes one explicit verification record
bound to the task's query, grouping, candidate source hashes, and accepted
answers, requires a reviewer name and at least a sentence of evidence, refuses
a second approval of the same task, and re-validates the whole manifest,
restoring it if validation fails. Approving development or test labels never
opens the training gate: `assert_training_ready()` still refuses until all
twelve training labels carry their own record. A record is declared evidence,
not an authenticated identity. No training workflow is included, so the only
effect of completing the reviews is that the existing gate would then allow a
future training slice to start deliberately.

Validation: all 32 dataset integrity/partition tests pass, all manifest
requests pass the Kosika feature workflow, and the baseline report consistency
test passes. The review suite adds 9 tests for bound approval, refusals,
rollback, CLI exit codes, and the per-split training gate. The combined
scorer/dataset/baseline/review set passed 54 Python tests; Ruff, focused
formatting, MyPy on the dataset, baseline, and review helpers, and five Kosika
self-tests passed. The real coder-context report is
saved at `examples/virtual_models/code_ranker/coder_context_baseline.json` and
is tied to the manifest and checkout revision. On this dirty checkout, the
actual top eight included the proposed target in 2/12 train, 0/4 dev, and 3/8
test tasks. The top target in the forced four-file pool was 8/12, 1/4, and 6/8
respectively. These figures reflect only the existing baseline against
unreviewed proposals, not the Kosika ranker’s quality. Full candidate-level
judgments and selections are in `examples/virtual_models/code_ranker/LABEL_REVIEW.md`.
Training is still refused until labels are reviewed and accepted.

Verification so far: 190 targeted Python tests passed, including 44 new scorer
and dataset tests and all-24-request feature/rank integration. Five in-language
Kosika tests passed. Ruff, focused formatting, helper MyPy, and CLI fixture
runs passed. The zero-weight fixture produced 0.5 scores and zero model/tool
calls. No dependency, registry change, commit, or push was needed.

## What it should help with

Given a coding task and four bounded source snippets, rank the snippets most
likely to contain the code the developer needs to inspect. Return snippet IDs,
scores, and source references. Do not generate patches, execute code, or give an
agent new permissions. Better retrieval is a hypothesis to test, not a claim
that the model understands or writes code.

## Existing work to reuse

- `kosika/std/nn.kos`: Kosika-authored seeded network initialization, prediction,
  gradient-descent training, and loss. It supports a single sigmoid output.
- `examples/agents/notebook/main.kos`: a working pattern for compact feature
  vectors, labeled feedback, and model scoring authored in Kosika.
- `kosika/coder_context.py`: current deterministic coder-context retrieval.
  Explicitly named files are hard-priority context; learning must not displace
  those files or bypass context-size and source-root limits.
- `kosika/training.py`: existing Python ranker with hashed features, Adam,
  checkpoint validation, and whole-example holdout. Reuse its evaluation and
  integrity lessons, not its Python training loop as a substitute for Kosika.
- `kosika/virtual_model.py`: lexical and learned passage-ranking integration.
- `kosika/run_results.py`: generic versioned JSON export and integrity checks.

The starter `kosika-specialist.json` has zero verified examples. Its source list
is not itself a labeled training dataset. Existing test fixtures demonstrate
mechanics, not production relevance or generalization.

## Smallest model

Start with `net([8, 1], 7)`: eight learned weights and one bias. This is a small
logistic relevance scorer, not a language model. Do not start with a large
embedding model or port the full Python ranker.

Keep feature extraction, training, ranking, evaluation, and the promotion rule
in `.kos`. Host work is limited to bounded source reads, fixed metadata
extraction, hashing, runtime dispatch, and storage.

Proposed eight bounded features, frozen before final evaluation:
1. Query-term coverage in declared symbol names.
2. Query-term coverage in the source path.
3. Query-term coverage in snippet text.
4. Exact explicitly requested symbol match.
5. Test-file indicator.
6. Whether the snippet defines a function or workflow.
7. Import relation to an explicitly named file.
8. Normalized snippet length.

No task IDs, relevance labels, split names, or answer keys enter the feature
vector. Preserve explicit file selection as a rule outside the learned scorer.
Inspect existing tokenization helpers before implementing equivalent bounded
Kosika tokenization; do not assume every Python text helper exists in Kosika.

## Dataset and unseen evaluation

Prepare 24 source-grounded tasks, each with four candidates: 12 training tasks,
4 development tasks, and 8 final test tasks. This gives 48 training pairs if each
task has one relevant candidate; support multiple relevant IDs when evidence
requires them rather than forcing a false negative.

Use real functions/workflows from a frozen Kosika checkout, with task wording,
source path, unit identifier, line range, and an exact source quote. Include
plausible distractors, not merely unrelated text. Candidate labels are proposals
until reviewed or supported by an explicit deterministic acceptance rule.
An uncited snippet is not automatically irrelevant. Validate all references
against the frozen source and report unresolved labels rather than marking
assistant judgments as verified.

Freeze partitions before fitting. Group paraphrases, owning source units,
near-duplicate code, and their test siblings. No unit or duplicated body may
cross partitions, including as a negative candidate. Assert group, query,
source-unit, and exact-body disjointness; do not rely on a pair-level random
split. Do not tune on final test results.

## Compare against meaningful baselines

Run every scorer on the same fixed candidate sets:
- deterministic lexical overlap;
- the existing coder-context ranking, with its explicit-file priority intact;
- the Kosika-trained scorer.

Report Top-1 accuracy, mean reciprocal rank, and relevant-item recall at 2,
with exact task counts and per-task ranks. Pair-classification accuracy alone
can reward rejecting everything and is not the selection metric.

Use the development partition to decide whether to freeze one candidate model.
Score that frozen model on the final partition once. Promote only if final
Top-1 is strictly better than the existing coder-context baseline and MRR does
not regress, with no explicit-file-priority regressions. Publish the result if
it loses or ties; keep the current baseline. Eight final tasks are a pilot,
not statistical evidence of general coding ability. Any later tuning requires
a fresh untouched final set.

## CPU and runtime bounds

Initial fixed settings: seed 7, 20 training rounds, 48 labeled pairs maximum,
one 8-to-1 network. No downloads, remote inference, GPU dependency, or silent
hyperparameter search. Limit snippets to 2,000 characters, four candidates per
task, and the serialized dataset to 1 MiB. Add finite-number, label, vector-width,
and size checks before training.

Give the initial training run a 30-second cooperative deadline and explicit
function/loop budgets. Measure elapsed time and actual runtime counters; these
bounds are not a claim the workload will fit. If it exceeds the limit, report
that result before changing architecture or the predeclared budget. Record
scoring latency separately from data loading and validation. Measure process
memory where available; otherwise label memory usage unmeasured.

## Implementation sequence

1. Add bounded Kosika records and deterministic feature/ranking helpers under
   `examples/virtual_models/code_ranker/`, with fast fixture-first tests.
2. Build and validate the source-backed dataset and frozen partition manifest.
   Keep final labels outside the training workflow input.
3. Add separate Kosika training and evaluation workflows. Export typed weights
   and measured reports with the existing generic result envelope.
4. Run the baseline comparison. Record failure and non-improvement honestly.
5. Only after the gate passes, add a versioned ranker artifact policy and a
   separate typed rank-call contract. Do not push ranks through the toy
   character-sampling schema or weaken its policy pins.
6. Integrate in shadow mode with read-only coder context: compare choices without
   replacing existing retrieval. Broader rollout needs evidence from coding
   tasks, not only retrieval scores. Agent and swarm permissions stay unchanged.

## Deliverables and checks

Deliver the `.kos` source, source-backed manifest, train/dev/test fixtures,
weight artifact if eligible, baseline report, and exact reproduction commands.
Test deterministic vectors and tie-breaking, duplicate/split leakage rejection,
finite and bounded input handling, train/evaluation separation, failed promotion
without replacing an active artifact, and saved-weight rank equivalence.
Run exact focused tests and update this status with measured results. Do not
claim the pilot has been trained, evaluated, or connected to an agent until
those steps actually pass.
