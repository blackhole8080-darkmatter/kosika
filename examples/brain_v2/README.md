# Kosika Brain v2: Logic first

This standalone example tests one skill. It is not AGI, a free-text planner, a new Studio feature or model training. It leaves Studio's Brain and its memories unchanged. The demo uses the developer catalog's shared card type and an exact-ID call with typed inputs and outputs. A card describes the skill, not a permission grant. This one uses no model, tools or lesson storage.

## The Logic skill

A problem is a list of clauses over numbered Boolean variables. Each clause has to contain at least one true literal. `1` means variable 1 must be true for that literal to pass; `-1` means it must be false. The solver tries all assignments if needed, at most 32 for five variables, and checks every clause. It returns a readable receipt: skill, source, result, verifier, number of candidates checked and the assignment if found. Contradiction means **no assignment for the supplied constraints**, not that an arbitrary claim is false. Inputs must use 1–5 variables, 1–12 clauses, and 1–5 valid signed literals per clause. Invalid input and unavailable versions stop with `tried: 0`.

In `plan.json`, four variables represent Open, Wait, Checked and Logged. A plan must open or wait, opening requires checking, waiting is ruled out, and checking requires logging. The inferred answer is Open, not Wait, Checked, Logged. `contradiction.json` also forbids logging: all 16 combinations fail. Both inputs are separate from the in-file unit tests.

From the repo root (run the same `test` with a freshly built `kosika-native` for the other engine):

```text
kosika test examples/brain_v2.kos --with-imports
kosika run examples/brain_v2.kos --workflow discover_brain_skills --input examples/brain_v2/discover.json --json
kosika run examples/brain_v2.kos --workflow use_logic --input examples/brain_v2/plan.json --json
kosika run examples/brain_v2.kos --workflow use_logic --input examples/brain_v2/contradiction.json --json
kosika run examples/brain_v2.kos --workflow use_logic --input examples/brain_v2/invalid.json --json
kosika run examples/brain_v2.kos --workflow use_logic --input examples/brain_v2/stale.json --json
python -m pytest -q tests/test_brain_v2_logic_example.py
```

Step 3 initially passed 7 tests per engine and listed `kosika.brain.logic/v1`. With Step 4 the combined gate passes 13 tests and discovery also lists Vision. The plan reports `satisfied`, `[true,false,true,true]`, 14 tried. The second result reports `contradiction`, no assignment and 16 tried. The last two report `invalid_input` and `unavailable` respectively with no assignment and zero tried. The Python integration test checks 60 additional inputs against an independent truth table.

## Design boundary

The next areas are Vision, Creativity, then Learning. Add each as another named card plus a typed entry and its own proof. No arbitrary entry name from chat. Keep Brain episode/working memory (`brain_sense` and `brain_record`) separate from any future verified lesson store. For a learning skill, let the host choose a private owner/project/capability-version and check-policy scope; recheck a stored answer before using it. No automatic sharing, and no lesson path in this Logic example. Test new cross-skill behavior against held-out problems before claiming broader intelligence.

## Area 2: Vision

Step 4 adds `kosika.brain.vision/v1`, another independently typed demo skill. The same discovery call now lists Logic and Vision; `use_logic` and all Logic fixture outputs stay unchanged. See [Vision from supplied boxes](vision/README.md) for its gate and a readable PowerShell demo.

## Area 3: Creativity

Step 5 adds `kosika.brain.creativity/v1`, with two constraint-checked storyboard structures and no taste rating. See [Creativity from bounded briefs](creativity/README.md). Logic and Vision inputs and answers remain the same. With Step 5 discovery lists all three and the combined gate passes 19 tests.

## Area 4: Learning

Step 6 adds `kosika.brain.learning/v1`. The catalog now lists all four skill areas and the combined language gate passes 25 tests. The [Learning demo](learning/README.md) tests checked exact recall in a private store on Python, not retraining or experience transfer. Logic, Vision and Creativity remain deterministic and unchanged.

## Trial agent: Test Medic

Step 7 adds `kosika.brain.test-medic/v1`, a log triage skill with evidence lines and clearly unverified suggestions. See [Test Medic](medic/README.md) for the read-only demo and the proposed test-runner and benchmark hookup. Discovery lists five skills; the combined language gate passes 31 tests.

## Area 6: Maths

Step 9 adds `kosika.brain.maths/v1`, solving bounded linear equations with exact fractions and checking the result by substitution. See [Maths](maths/README.md). The catalog now lists six skills and the combined language gate passes 37 tests.

## Strategy Portfolio

Step 10 adds `kosika.brain.portfolio/v1`. It builds and checks three different scene strategies, then ranks them by one metric the caller names, retaining all tied leaders. See [Strategy Portfolio](portfolio/README.md). The catalog now lists seven skills and the combined language gate passes 43 tests.

## Language

Step 11 adds `kosika.brain.language/v1`, bounded IAST ↔ Devanagari transliteration with a round-trip check and external reference vectors. See [Language](language/README.md). The catalog now lists eight skills and the combined language gate passes 49 tests.

## One Core door

Step 12 keeps these eight direct skill workflows and adds a [typed Brain Core door](../brain_core_door/README.md) over them. It supports single-skill dispatch and one registered multi-skill recipe with checked hand-offs. It does not modify the existing Studio or its legacy Brain memory.

Step 13 adds the ninth skill, [Movement](movement/README.md), for checked animation hinge trajectories. The v2 Core takes typed extensions while keeping the complete Step 12 request format available unchanged.

Step 14 adds the tenth skill, [Senses](senses/README.md), for calibrated, supplied light sample windows. It verifies the exact mean, extrema and classification, or refuses the whole window. No sensor is activated.
