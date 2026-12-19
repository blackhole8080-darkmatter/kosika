# Publish and install a Kosika specialist locally

This example is a local package format and registration pattern, not a hosted index, a package manager, or runtime loading of third-party code. It includes two different installed capabilities: Cue Window (deterministic) and Shot Cues (checked model proposal, optional exact lesson storage). The Studio shell is unchanged.

## Publisher: release a reviewed version

- Copy the shape of `cue_window.kos`: a namespaced ID with a pinned major API version (`publisher.name/v1`), an exported card, explicit input/output record types and a named workflow. Metadata describes the program and grants nothing. No service owns the `example.*` namespace here.
- Ship the `.kos` source, dependencies, boundary tests and example I/O at a reviewed, pinned revision. Both engines must pass `kosika test path/to/publisher.kos --with-imports` before a consumer adds it. Include an invalid-input case and, for model agents, an offline fixture plus the verifier's refusal case. A breaking schema or behavior change gets a new capability version, and each installed copy pins the source revision separately. This sample does not automate signing, submission, or enforcement of those release checks.

## Consumer: install, discover and call

- Review source and actual tool/model declarations as well as the card. Pin/copy the reviewed release under the project module root. Deliberately import it and add an exact-ID card plus a typed call in `../agent_catalog.kos`; run the gate below again with imports. Never add capabilities just because a card claims it has no permissions. Runtime credentials and tools remain explicitly bound by the host.
- `discover_agents` accepts `{ "q": { "id": "", "topic": "film" } }`. Empty fields are wildcards; other values match literally. It returns only installed cards. A local `entry` is documentation for a call already wired into this project, **not** an executable string. Unknown IDs, versions and other capabilities cannot call the wrong workflow.
- `../catalog_consumer.kos` is a separate Kosika caller. It discovers the installed Cue Window and calls its typed workflow. No model, network, script or permissions are needed for this example.

Run from the repo root, using a Python-installed `kosika` and the Go build `kosika-native`:

```text
kosika test examples/catalog_consumer.kos --with-imports
kosika-native test examples/catalog_consumer.kos --with-imports
kosika run examples/agent_catalog.kos --workflow discover_agents --input examples/agent_catalog/query.json --json
kosika run examples/catalog_consumer.kos --workflow plan_cue_window --input examples/agent_catalog/consumer.json --json
python -m pytest -q tests/test_agent_catalog_example.py
```

## Lessons: private by default

Discovery, publishing and installation never copy or grant access to a lesson book. Without a host store, nothing is retained across runs. For a learning specialist, a trusted host provides a separate directory per owner/project and installed capability/version. Take that scope from trusted project configuration, not chat text or a path inside a card. Do not mount another project's store or use a shared directory as a shortcut. This example's Python test gives two projects the same input: the first project can reuse its rechecked answer offline; the other gets `unavailable` without a provider. A native Go binary rebuilt with the checked-lesson fix also keeps and rechecks verified lessons. Use separate trusted project books on either engine.

Future sharing should be a separate operation, off by default: approve specific records for a named destination and capability version, review/redact prompt details, and make a reviewed copy the destination can reject and recheck. Do not mount a source store, share credentials, or silently combine lesson pools. Signed public listings, download/install automation, and cross-project transfer are not implemented here.
