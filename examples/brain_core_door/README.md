# Brain Core: one typed door, one checked plan at a time

The Core uses the eight existing Brain v2 skills. It is separate from the legacy `std/brain_core.kos` working/episodic memory and does not change Studio. This is a local typed routing foundation, not free-text interpretation, autonomous planning or unrestricted access to other projects.

## The request and its receipts

`brain_core` takes `{q:{single,plan}}`. Exactly one mode is non-null. In single mode, name exactly one installed versioned ID and supply exactly one matching typed slot; the other seven slots are `null`. Wrong versions, missing/extra selections or payloads, and mismatches refuse before a skill runs. Strict schema errors (for example, a string where Maths needs a number) can be reported by the language runtime before this workflow starts. The dispatcher calls one named typed workflow, not a workflow or path from input. `core_discover` returns the Core's own card separately from the eight allowed skill cards; the Core is not a skill it can recursively call.

The envelope includes route, state, reason, a plain summary, and `steps`. Each step has the selected exact skill, why it was selected, check status, check name, provenance and the original typed receipt inside `result.receipt`. The Core does not reinterpret a successful check as truth beyond its domain. Test Medic findings are evidence only, with suggestions unverified.

## One registered two-skill plan

`area_to_strip_height` expresses a concrete composition: supply two boxes and a positive integer strip width. If `ids` is empty, the typed intent picks its registered order, Vision v1 then Maths v1. A nonempty order must match those exact IDs; arbitrary sequences and workflow name strings are never executed. The demo passes two overlapping boxes to Vision. It reports 900 square units. The adapter checks the tagged Vision result, requires checked positive whole overlap within Maths' coefficient cap, and builds the typed equation `30 × height = 900`. Maths returns height 30 with a substitution check. If Vision returns touching, separate, invalid geometry or too large an area, the Core stops after Vision and shows why Maths did not run. These are supplied coordinate units, not observations from an image.

```text
kosika test examples/brain_core_door.kos --with-imports
kosika run examples/brain_core_door.kos --workflow core_discover --input examples/brain_core_door/discover.json --json
kosika run examples/brain_core_door.kos --workflow brain_core --input examples/brain_core_door/held-out.json --json
kosika run examples/brain_core_door.kos --workflow brain_core --input examples/brain_core_door/compose.json --json
kosika run examples/brain_core_door.kos --workflow brain_core --input examples/brain_core_door/touching.json --json
python -m pytest -q tests/test_brain_core_door_example.py
```

Expect 55/55 tests including the original 49. The held-out single equation returns x = 9/2. The composition has two receipts and height 30. The touching control has one receipt and `stopped`. `wrong-order.json`, `ambiguous.json`, `ambiguous-payload.json`, `mismatch.json`, `missing.json` and `stale.json` are refusals. In PowerShell pipe JSON to `ConvertFrom-Json | Select-Object -ExpandProperty summary` for the sentence. Tests compare all eight wrapped receipts with the independently invoked original entries and use 27 grid-count/exact-fraction compositions to check the handoff independently.

## Remember only in a trusted project scope

Raw Kosika CLI runs leave Learning provenance as `see_trace`: a successful result cannot itself tell whether it was new or recalled. The local Python adapter inspects the actual runtime event and wraps the result with `fixture` (only if this host bound its explicit offline fixture), `verified_recall`, or `no_checked_answer`. It does not read provenance or storage paths from the input, persist raw traces or accept arbitrary providers. A `--project-root` is the trusted local caller's selection of a distinct project folder. The adapter uses its `private-brain-lessons/learning-v1` child. With no root it does not persist lessons. A deployment must resolve owner/project identity before calling this host; this local script is not an authentication layer. Do not reuse a project's path for another project.

```text
python examples/brain_core_door/run_core.py --input examples/brain_core_door/learning.json --project-root new-core-project-a --demo-fixture
python examples/brain_core_door/run_core.py --input examples/brain_core_door/learning.json --project-root new-core-project-a
python examples/brain_core_door/run_core.py --input examples/brain_core_door/learning.json --project-root new-core-project-b
```

Use fresh root names. In order, the first step receipts should show `fixture` and checked 42; `verified_recall` and checked 42 without the fixture; `no_checked_answer` and unavailable from the empty second project. No model service, automatic training or cross-project lesson sharing. Native Go supports the same raw Core workflows and private checked recall with a host-selected `--memory` path; the local convenience adapter in this example is Python. This prototype does not wire the existing Studio chat loop.

## Step 13: versioned typed extensions

`brain_core_v2` accepts `{q:{legacy,extension}}` with exactly one non-null. `legacy` is the complete v1 request (`{single,plan}`); v2 routes it unchanged. `extension` is a tagged choice, initially `{"$case":"core_movement","request":{...}}`, and carries the Movement skill's typed request and exact ID. `core_discover_v2` advertises all nine skills. Old `brain_core` and `core_discover` stay on the eight-skill v1 contract, so earlier JSON does not need a new key. Both versions return the same envelope. The Movement result carries its frame receipt, or its checked refusal and empty frames. See [Movement](../brain_v2/movement/README.md).

Step 14 adds the tagged `core_senses` extension to the same v2 contract and discovery now lists ten skills. Both the Step 12 request and the Movement extension keep their existing layouts. See [Senses](../brain_v2/senses/README.md).
