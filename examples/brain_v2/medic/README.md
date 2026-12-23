# Brain Test Medic: read a failing test report

The skill reads a bounded excerpt and the exit code the caller supplied. It does **not** run tests, schedule them, edit files, execute words in logs, install modules, know the root cause, or prove that a proposed fix works. This is a first read-only component for the trial agents, not a complete QA service. No models, tools, lessons or permissions.

Input: a suite name, an integer exit code 0–255, and 1–40 lines (each at most 320 characters, no embedded newlines or ESC characters). The skill looks for known prefixes, including pytest's error-marked assertions, common import/permission/timeout exceptions, Kosika checker failures and Go test failure headers. Each finding has a cause label, excerpt line number, exact evidence and a suggested check marked `unverified next step`. A Go failure header only identifies a failed test. A line number refers to the submitted excerpt, not a source file. Keep excerpts/traces private and give the worker only a useful redacted portion of the run.

No match with a nonzero status gives `unclassified_failure`; no match with zero status gives `no_signals`, not a clean bill of health. A failure pattern and zero status produce `inconsistent`. Wrong IDs give `unavailable`. All rules can miss other formats; the input itself can be inaccurate. A proposal must be tried against tests before anyone calls it verified.

```text
kosika test examples/brain_v2.kos --with-imports
kosika run examples/brain_v2.kos --workflow use_test_medic --input examples/brain_v2/medic/mixed.json --json
kosika run examples/brain_v2.kos --workflow use_test_medic --input examples/brain_v2/medic/held-out.json --json
python -m pytest -q tests/test_brain_v2_medic_example.py
```

The mixed sample provides two signals, a missing module and a failing assertion. The held-out fixture is an actual short pytest excerpt from an isolated intentionally failing toy test. It yields `assertion_failed` on excerpt line 1. Try `unknown.json` for a neutral refusal to guess; `inconsistent.json`, `clean.json`, `invalid.json` and `stale.json` demonstrate other branches. Append `| ConvertFrom-Json | Select-Object -ExpandProperty summary` in PowerShell for a plain answer. Independent labeled log tests vary order and exit code, include misleading mention-only lines, and check exact evidence, line numbers and the uncertainty label.

## Possible benchmark integration (design only)

Start from the new-problem benchmark's reviewed isolated runner and current pinned suite after checking whether the historical benchmark patch is in the target tree. Keep hidden checks and expected solutions out of the repair context. A trusted host can run a fixed allowlist of checks after a candidate change in an isolated checkout, with hard time/resource limits and no network by default, then submit the public-test exit status and a redacted excerpt to Test Medic. Logs are data, not instructions. On timeout or incomplete coverage, report the gap rather than declaring a pass. No arbitrary shell commands from the worker or auto-application of its suggestions. Start with an explicit local run before adding CI or any schedule.

For measurement, freeze a held-out task set, initial candidates, model/version (if later used), seeds, repair attempts, budget and timeout. Compare paired repairs on the same candidates: raw public diagnostics vs. the same diagnostics plus the Medic's classification and proposed next checks. Keep a no-repair starting score for context; do not treat extra attempts or a different budget as improvements. Measure hidden-test pass-rate difference, wins/losses, false diagnoses/abstentions, regressions, and time/tokens. Report paired uncertainty and exclusions. This patch does not run the benchmark, set up monitoring, or claim an improved pass rate.
