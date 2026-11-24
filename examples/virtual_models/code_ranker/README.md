# Kosika code-ranker review dataset

This is still a fixture-first ranker, not a trained coding model. Its supplied
weights remain zero and `fixture_untrained`; no model has been trained, promoted,
or connected to an agent.

## Cross-file source set

`dataset.manifest.json` now contains 24 source-grounded task proposals, each
with four candidate functions from four different Python files:

- Train: 12 queries grouped under four source intents in `training.py`,
  `events.py`, `schema.py`, and `coder_context.py`.
- Development: four queries in four distinct files: `model_artifacts.py`,
  `trace_replay.py`, `virtual_model.py`, and `skills.py`.
- Final test: eight queries in four distinct files: `runtime.py`, `checker.py`,
  `agent_trace.py`, and `project.py`.

No candidate file, function body, or task group crosses partitions. Reworded
tasks about one intended function remain in that function’s partition. Each
split has a fixed four-file candidate pool. Judgments start `PROPOSED`; each
`review.py approve` records one explicit review bound to its task, and the
manifest says how many labels carry one (currently none: the three training
reviews recorded before the candidate sources changed were reset, so they must
be approved again). `LABEL_REVIEW.md` shows every query, proposed
relevant unit, all four candidate source snippets, rationale, and actual
coder-context selection. Source evidence proves where code came from, not that
the proposed relevance judgment is correct. Please review or correct the
judgments before training or treating any metric as model quality.

`dataset.py` remains a read-only source integrity/partition validator. It checks
the manifest digest, checked-out source hashes, complete AST function ranges,
exact source text, and cross-split group/body/path overlap. It refuses training
readiness while training labels remain proposed. Its lexical/AST near-duplicate
heuristics cannot prove semantic independence. The scorer request excludes
labels, task IDs, and split names. Imports are empty in scorer requests because
canonical source-file import relationships are not yet computed.

## Reviewing the labels

`review.py` records a person's decisions; it never judges relevance itself.
`list` prints every task's status. `approve` writes one explicit verification
record bound to the task's query, grouping, candidate source hashes, and
accepted answers, then re-validates the whole manifest and restores it if
anything fails. A reviewer name and at least a sentence of evidence are
required, and a reviewed task cannot be approved twice. Approving a development
or test task never opens the training gate: `assert_training_ready()` still
refuses until each of the twelve training labels carries its own record. A
record is declared evidence, not an authenticated identity, and editing a task
afterwards invalidates its record until that task is reviewed again.

```powershell
python -m examples.virtual_models.code_ranker.review list
python -m examples.virtual_models.code_ranker.review approve train-01 --relevant c001 --reviewer "Your Name" --evidence "Read kosika/training.py::_tokens and confirmed it answers this query."
```

## Actual coder-context baseline

`baseline.py` calls the real `kosika.coder_context.build()` and `brief()` over
the working repository, plus its actual `_score`, `_tokens`, and `_named`
helpers. It saves `coder_context_baseline.json`, including each real brief’s
default top eight, global rank when a candidate receives a positive score, and
results restricted to each fixed four-candidate pool. Candidates the real
brief omits are recorded as omitted, not presented as selected recommendations.

In this checkout, the child Git command needs a per-process `safe.directory`
setting; otherwise `build()` falls back to walking ignored/generated files. The
script sets `safe.directory` and disables `core.fsmonitor` only in its own
process, uses Git’s eligible project-file list, and records the index size. It
does not change global Git settings. The actual coder-context top-eight metrics
are reported separately from the forced four-candidate pool ordering. In the
current dirty checkout, the real top eight included the proposed target on 2/12
train tasks, 0/4 dev tasks, and 3/8 test tasks. Within the four-file candidate
pool, coder-context ranked the proposed target first on 7/12, 1/4, and 5/8
tasks respectively. These are provisional label-agreement counts, not verified
quality and not Kosika model results. The JSON report is bound to the manifest
and Git HEAD; regenerate it after source/index changes. The same command also
rewrites `LABEL_REVIEW.md` from that report, so the sheet's per-task baseline
ranks, index count, and digest cannot drift from it.

Regenerate and validate from the repository root in PowerShell:

```powershell
python -m examples.virtual_models.code_ranker.baseline
python -m unittest tests.test_code_ranker_dataset tests.test_code_ranker tests.test_code_ranker_baseline tests.test_code_ranker_review -v
python -m kosika.cli check examples/virtual_models/code_ranker/ranker.kos
python -m kosika.cli test examples/virtual_models/code_ranker/ranker.kos
```

The scorer’s eight features remain: query-token coverage in symbols, path, and
snippet text; exact explicitly requested symbol; test-file flag; definition
flag; import relation; normalized snippet length. The model is deterministic
lexical-feature scoring, not semantic retrieval. The five-second cooperative
workflow deadline and caller work budgets still apply. No provider/tool/agent
calls are made by these dataset and scorer examples.

Training, label approval, final test evaluation, and baseline improvement are
not part of this work. No installation, model registry change, or permission
grant is needed. If the existing baseline performs poorly on a task, that result
should remain visible for review rather than being edited away.
