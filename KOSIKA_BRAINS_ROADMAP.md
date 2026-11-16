# Kosika Brains — Unified Roadmap

**Goal:** Transform the existing `projects/kosika` codebase into a **modular intelligence substrate** where "Kosika Maths", "Kosika Networks", and other capabilities are **first-class skills** orchestrated by a skill-aware runtime.

---

## Current State (projects/kosika/)

| Component | File | Status | Notes |
|-----------|------|--------|-------|
| **Language Runtime** | `runtime.py`, `agent.py` | ✅ Mature | Workflow + agent execution, tracing, approvals |
| **Knowledge Graph** | `knowledge_graph.py` | ✅ Functional | Entities, relations, triples, semantic search, inference |
| **Memory** | `memory.py` | ✅ Declarative | `recall`/`remember`/`like`, embedding similarity |
| **Networks** | `network.py` | ✅ Manifest-based | Nodes, links, memory graphs, policies, tabs |
| **Skills** | `skills.py` | ✅ Deterministic | Catalog, router, selection, notes, checks |
| **Intelligence** | `intelligence.py` | ✅ Adaptive | Pattern extraction, error prediction, resource optimization |
| **Stdlib** | `std/*.kos` | ✅ Rich | Math, NN, science, paths (A*), search (BM25), evidence |

---

## Missing Pieces (from Kosika Maths SPEC)

| SPEC Concept | Current Gap | Priority |
|--------------|-------------|----------|
| **Contextual Hypergraph** (n-ary, not triples) | Only RDF-style triples | 🔴 High |
| **5-Tier Memory** (Working→Episodic→Semantic→Procedural→Collective) | Only 1-tier (declarative) | 🔴 High |
| **Kosika Logic (KL)** query language | Only Python API queries | 🟡 Medium |
| **Upper Ontology** (BFO-aligned) | Ad-hoc entity types | 🟡 Medium |
| **Versioning/Migration** (Merkle, schema version) | None | 🟡 Medium |
| **Conflict Resolution** (CRDT, governance) | None | 🟡 Medium |
| **Neural-Symbolic Bridge** | Separate `nn.kos` | 🟢 Low |

---

## Architecture: Skills as Brain Regions

```
┌─────────────────────────────────────────────────────────────┐
│                    KOSIKA AGENT RUNTIME                     │
│  (workflow execution, tracing, approvals, model calls)     │
└───────────────────────────┬─────────────────────────────────┘
                            │
              ┌─────────────┼─────────────┐
              ▼             ▼             ▼
        ┌──────────┐ ┌──────────┐ ┌──────────┐
        │ kosika.  │ │ kosika.  │ │ kosika.  │
        │ maths    │ │ memory   │ │ networks │
        │ skill    │ │ skill    │ │ skill    │
        └────┬─────┘ └────┬─────┘ └────┬─────┘
             │            │            │
        ┌────┴─────┐ ┌────┴─────┐ ┌────┴─────┐
        │ Hypergraph│ │ 5-Tier   │ │ Manifest │
        │ + KL     │ │ Memory   │ │ + Sync   │
        └──────────┘ └──────────┘ └──────────┘
```

---

## Phase 1: Core Data Model Upgrade (Week 1-2)

### 1.1 Replace Triple Store with Contextual Hypergraph
**File:** `kosika/knowledge_graph.py`

```python
# NEW: Hyperedge = n-ary relation (event, rule, compound concept)
@dataclass
class Hyperedge:
    id: str
    facts: List[Fact]           # Each fact: (head, relation, tail, context)
    context: Context

@dataclass
class Fact:
    head: str
    relation: str
    tail: str
    context: Context            # source, time, certainty, scope, version

@dataclass
class Context:
    source: str
    timestamp: int              # unix micros
    certainty: float            # 0.0-1.0
    scope: ContextScope
    version: int
    provenance: List[str]

# Keep backward-compat: triples = hyperedges with 1 fact
```

### 1.2 Implement 5-Tier Memory
**File:** `kosika/memory.py` → **new** `kosika/memory_tiers.py`

```python
class WorkingMemory:      # Seconds-minutes, LRU, small capacity
class EpisodicMemory:     # Hours-years, append-only, episodes, auto-summarize
class SemanticMemory:     # Indefinite, versioned, rule inference, diff/merge
class ProceduralMemory:   # Skills, compiled rules, parametric
class CollectiveMemory:   # CRDT-sync, governance-gated
class MemoryStack:        # Orchestrates consolidation: Working → Episodic → Semantic → Procedural → Collective
```

### 1.3 Add Upper Ontology
**File:** `kosika/ontology.py` (new)

```python
# Core BFO-aligned types
Entity → Continuant → IndependentContinuant → MaterialEntity/ImmaterialEntity
                    → DependentContinuant → Quality/Role/Function
         → Occurrent → Process/Event/TemporalRegion

# Core relations with axioms
part-of (transitive), participates-in, causes, knows, communicates-with, version-of, governed-by
```

---

## Phase 2: Kosika Logic (KL) Query Language (Week 2-3)

### 2.1 Parser + Interpreter
**File:** `kosika/kl.py` (new)

```python
# KTF syntax (S-expression)
(query
  (find ?agent ?skill ?prof)
  (where
    (has-skill ?agent ?skill)
    (proficiency ?agent ?skill ?prof)
    (>= ?prof 0.8))
  (order-by (desc ?prof))
  (limit 10))

# Operators: match, filter, project, aggregate, join, union, diff, recurse, infer, counterfactual
# Modes: materialized, on-demand, streaming, probabilistic, causal
```

### 2.2 Integrate with Runtime — ✅ DONE (see Progress)
- Add `kl_query` tool to stdlib — **done** via `knowledge_tools.py` + `system:knowledge` / `operation: "query"` (grant-free `observe`)
- Expose in agent skills — **done**: a `.kos` program declares the tool, an agent `can:` it, and calls `execute agent.kl_query(...)`
- Compile to optimized query plans — *deferred* (KL interpreter runs the query directly; no plan compiler yet)

---

## Phase 3: Skill Orchestration (Week 3-4)

### 3.1 Skill Registry Enhancement — ✅ DONE (see Progress)
**File:** `kosika/skills_framework.py` → extend *(refined from `skills.py`)*

> **Refinement:** `skills.py` is the active *notes* catalog/router (selects skill
> rules for a task). `skills_framework.py` already holds an *executable*
> `SkillRegistry` (`Skill.execute` calls a Python implementation). Routing was
> added to the executable registry rather than `skills.py`, to avoid a duplicate
> `SkillRegistry` class and to keep message routing out of the notes system.

```python
class SkillRegistry:
    def load_skill(self, skill, *, tick=None)   # register + optional background tick
    def route(self, msg: SkillMessage)          # cross-skill call → reply (or error)
    def tick_all(self, dt)                      # run every registered background tick
```

### 3.2 Wrap Existing Capabilities as Skills — ✅ maths + memory DONE (see Progress)

**File:** `kosika/brain_skills.py` (new) — `load_brain_skills(registry, graph, stack)`

| Skill | Wraps | Message Types | Status |
|-------|-------|---------------|--------|
| `kosika.maths` | `knowledge_graph.py` + KL | `query`, `infer`, `assert`, `consolidate` | ✅ done |
| `kosika.memory` | `memory_tiers.py` | `recall`, `remember`, `consolidate` | ✅ done (`like` deferred — needs an embedding model) |
| `kosika.networks` | `network.py` | `sync`, `discover`, `publish`, `subscribe` | future |
| `kosika.reasoning` | `intelligence.py` | `predict`, `optimize`, `analyze` | future |
| `kosika.perception` | (new) | `encode`, `segment`, `detect` | future |
| `kosika.action` | (new) | `plan`, `execute`, `monitor` | future |

> **Composition:** `kosika.maths : consolidate` reads the graph's facts and
> `route`s a `remember` message to `kosika.memory`, which writes them into the
> tier stack — a real cross-skill call, not a direct method call.
> `like` (similarity recall) is deferred because it needs `memory.py`'s embedding
> model; the deterministic demo does not fake it.

---

## Phase 4: Distributed Brains (Week 4-5)

### 4.1 Network Sync for Collective Memory
- CRDT-based fact merging in `CollectiveMemory`
- Gossip protocol over `kosika.networks` skill
- Governance policy language (Rego-like)

### 4.2 Multi-Agent Coordination
- Shared `CollectiveMemory` across agents
- Skill-level message routing (not just tool calls)
- Emergent behavior from skill composition

---

## Phase 5: Developer Experience (Ongoing)

| Tool | Purpose |
|------|---------|
| `kosika brain init` | Scaffold agent with skill manifest |
| `kosika brain repl` | Interactive KL query shell |
| `kosika brain visualize` | Graph/Mermaid export |
| `kosika brain benchmark` | Query/inference/sync perf |

---

## Migration Strategy

1. **Don't break existing `.kos` programs** — hypergraph is internal; triples remain valid API
2. **Add KL as optional query tool** — `use_model kl_query(...)` or native tool
3. **Memory tiers opt-in** — `memory customers of CustomerNote tier=semantic`
4. **Skills backward-compat** — existing `skills.py` router works unchanged

---

## Progress (as of 2026-11-08)

### ✅ Phase 1.1: Hypergraph Upgrade — DONE
**File:** `kosika/knowledge_graph.py`
- Added `Context`, `ContextScope`, `Fact`, `Hyperedge` dataclasses (SPEC §4)
- `KnowledgeGraph` now stores hyperedges alongside triples
- `add_hyperedge()`, `query_facts()`, `find_hyperedges_with_context()`, `hyperedge_to_triples()`, `all_triples_from_hyperedges()`, `get_facts_for_entity()`
- `find_path()` traverses both relationships AND hypergraph facts
- `get_statistics()` includes hyperedges and facts count
- `KnowledgeBase.merge_graphs()` merges hyperedges
- Backward-compatible: triples API unchanged
- Verified: imports OK, functional test passed

### ✅ Phase 1.2: 5-Tier Memory — DONE
**File:** `kosika/memory_tiers.py` (new)
- `WorkingMemory`: LRU + TTL, indices by head/relation/tail/source
- `EpisodicMemory`: episodes with start/end time, fact tracking
- `SemanticMemory`: versioned, Merkle snapshots, diff/merge with resolvers
- `ProceduralMemory`: skills, success rate tracking
- `CollectiveMemory`: peer sync, pending facts, CRDT-ready
- `MemoryStack`: consolidation pipeline (Working→Episodic→Semantic→Procedural)
- Verified: imports OK, consolidation test passed

### ✅ Phase 2.1: Kosika Logic (KL) Parser + Interpreter — DONE
**File:** `kosika/kl.py` (new)
- KTF S-expression parser (`parse_ktf`, `parse_query`)
- AST: Query, MatchPattern, And/Or/Not/Filter/Exists/ForAll, FactPattern, FilterExpr
- `KLInterpreter`: executes queries with projection, ordering, limit/offset, aggregates
- `RuleEngine`: forward-chaining inference
- Verified: query test passed (3 agents with rust skill, Alice knows bob)

### ✅ Phase 1.3: Upper Ontology — DONE
**File:** `kosika/ontology.py` (new)
- BFO-aligned core: Entity → Continuant/Occurrent → MaterialEntity/ImmaterialEntity/Agent/Device/Skill/Knowledge/Context
- Core relations with axioms: part-of (transitive), has-part, participates-in, causes (transitive), knows, communicates-with (symmetric), version-of (transitive), derives-from (transitive), governed-by, compliant-with
- `is_subtype()` for hierarchy checking
- `validate_fact()` for domain/range constraint checking
- `DomainOntology` + `OntologyRegistry` for extensible domains
- Example domains: robotics, research
- Global registry with auto-registered domains
- Verified: all ontology tests passed

### ✅ Integration Test — DONE
Verified hypergraph + memory tiers + KL + ontology work together:
- Ontology validation of facts
- Hyperedge storage + KL querying
- Memory consolidation pipeline
- All cross-module interactions correct

### ✅ Phase 2.2: KL Runtime Integration — DONE
**Files:** `kosika/knowledge_tools.py` (new), `kosika/system_tools.py` (4 additive edits)
- `bind_knowledge_tools(program, *, graph=...)` binds a `kl_query` tool declared as
  `source system "knowledge"` / `operation: "query"` / `access: observe`.
- Grant-free like `kosika:check`: reaches only the process's own knowledge graph,
  so a program that declares it may `observe` with no per-call approval.
- Reads the live `get_knowledge_base().get_active_graph()` at **call** time by
  default; an explicit `graph` (incl. `None`) is fixed for tests.
- Returns `{columns, rows, count, ok, problem}`; a bad query reports `problem`
  without crashing; no active graph is graceful.
- `system_tools.py`: added `knowledge` to `SYSTEM_KINDS`, `SHAPES["knowledge:query"]`,
  `looks_only` + operation validation in `declaration_problem`, and the binder call.
- **Verified:** `tests/test_kl_tool.py` (8 tests), `examples/knowledge_query/main.kos`
  (checks OK + 2 scripted tests pass), `examples/knowledge_query/demo.py` (real run).

### ✅ Phase 3.1: Skill Orchestration — DONE
**File:** `kosika/skills_framework.py` (extended the existing executable registry)
- `SkillMessage` dataclass: `sender`, `recipient`, `type`, `payload`, `id`, `reply_to`.
- `SkillRegistry.load_skill(skill, *, tick=None)`, `.route(msg)` (delivers to the
  recipient's `execute`, returns a `result` reply or an `error` reply on unknown
  recipient / handler failure — the bus never crashes), `.tick_all(dt)`.
- **Verified:** `tests/test_skill_orchestration.py` (6 tests, incl. cross-skill
  composition where a handler `route`s to another skill mid-call).

### ✅ Phase 3.2: Capability Skills (maths + memory) — DONE
**File:** `kosika/brain_skills.py` (new)
- `maths_skill`: `query` (reuses `knowledge_tools._execute`), `assert`, `infer`
  (builds a `RuleEngine` from rule specs), `consolidate` (**routes** `remember` to
  `kosika.memory`), `visualize` (labelled graph — see Solve → Canvas below).
  `memory_skill`: `remember`, `recall` (union across working/episodic/semantic
  tiers), `consolidate`. `load_brain_skills` wires both.
- `like` deferred — needs `memory.py`'s embedding model; not faked in the demo.
- **Verified:** `tests/test_brain_skills.py` (8 tests), `examples/skill_orchestration/demo.py`
  (real brains-loop run: query → infer → query derived → consolidate → tick → recall).

### ✅ Two engine bugs fixed (exposed by the integrations)
- **`knowledge_graph.py` `query_facts` constraint leak:** the index narrowing only
  covered some of head/relation/tail (e.g. relation alone), and the final loop
  re-checked only certainty/source — so wrong-tail facts leaked. Fixed by
  re-checking head/relation/tail per candidate. Regression tests in `test_kl_tool.py`.
- **`kl.py` `RuleEngine.infer` re-derivation:** `_instantiate_fact` regenerates the
  timestamp each pass, so source+timestamp dedup re-added the same logical fact
  every iteration (never a clean fixpoint). Fixed to dedup on the triple + source
  only. Deterministic regression test in `test_brain_skills.py` (patched clock).

### ✅ Solve → Canvas: labelled knowledge graph — DONE
**Files:** `kosika/knowledge_layout.py` (new), `kosika/brain_skills.py` (`visualize`
message), `examples/solve_to_canvas/demo.py` (new)
- Deterministic, model-free bridge: `facts_to_graph` turns hypergraph facts into
  `(nodes, edges)` for the existing `layout.py`; `render_knowledge` reuses
  `compute_layout` positions and draws its own labelled SVG (the relation written
  on every edge) plus an HTML page. Stable `digest` — same facts, same picture.
- Exposed as `visualize` on `kosika.maths` (filters head/relation/tail, optional
  title/strategy). Deliberately **not** the model-dependent `designs.py` front
  door: the brain decides what to draw, the bridge draws it without a model.
- Edge labels go through this contained route because `motion._draw_link` renders
  only the path + arrowhead, not a link's text field.
- **Verified:** `tests/test_knowledge_layout.py` (8 tests) + the `test_brain_skills.py`
  visualize test; `examples/solve_to_canvas/demo.py` real run (query → infer
  transitive is-a → query derived → visualize): 5 nodes, 7 labelled edges, layered
  layout, digest `8c74d6635dad`, wrote `out/graph.svg` + `out/index.html`.

---

## Current File Map

```
projects/kosika/
├── kosika/
│   ├── knowledge_graph.py      # Hypergraph + triples compat (MODIFIED)
│   ├── memory.py               # Declarative memory (existing, kept)
│   ├── memory_tiers.py         # 5-tier memory stack (NEW)
│   ├── ontology.py             # Upper ontology + domains (NEW)
│   ├── kl.py                   # Kosika Logic parser/interpreter (NEW)
│   ├── knowledge_tools.py      # kl_query .kos tool binder (NEW, Phase 2.2)
│   ├── skills_framework.py     # Executable SkillRegistry + routing (MODIFIED, Phase 3.1)
│   ├── brain_skills.py         # kosika.maths + kosika.memory wrappers (NEW, Phase 3.2; visualize added)
│   ├── knowledge_layout.py     # facts → labelled SVG/HTML via layout.py positions (NEW, Solve → Canvas)
│   ├── skills.py               # Skill catalog/router (existing, notes system — unchanged)
│   ├── intelligence.py         # Adaptive execution (existing)
│   ├── network.py              # Network manifests (existing)
│   ├── runtime.py              # Workflow + agent runtime (existing)
│   ├── agent.py                # Agent loop (existing)
│   ├── std/
│   │   ├── math.kos, nn.kos, science_*.kos, paths.kos, etc.
│   └── ...
├── native/                     # Go runtime (existing)
├── examples/
│   ├── knowledge_query/        # main.kos + demo.py (Phase 2.2 real run)
│   ├── skill_orchestration/    # demo.py (Phase 3 brains-loop real run)
│   └── solve_to_canvas/        # demo.py + out/graph.svg, out/index.html (Solve → Canvas real run)
├── tests/                      # Existing suite + test_kl_tool / test_skill_orchestration / test_brain_skills / test_knowledge_layout
└── KOSIKA_BRAINS_ROADMAP.md    # This file (NEW)
```

---

## Next Immediate Steps

> Phases 2.2 (KL Runtime Integration), 3.1 (Skill Orchestration), 3.2
> (maths + memory capability skills) and Solve → Canvas (labelled knowledge
> graph) are **done** — see Progress above.

| Priority | Task | File | Estimate |
|----------|------|------|----------|
| 1 | **`like` similarity recall** — wire `memory.py`'s embedding model into `kosika.memory` | `kosika/brain_skills.py`, `kosika/memory.py` | 1-2 days |
| 2 | **Reasoning skill** — wrap `intelligence.py` as `kosika.reasoning` (`predict`, `optimize`, `analyze`) | `kosika/brain_skills.py`, `kosika/intelligence.py` | 2-3 days |
| 3 | **Networks skill** — wrap `network.py` for cross-agent sync of `CollectiveMemory` | `kosika/network.py` | 2-3 days |
| 4 | **Developer experience** — `kosika brain repl`, `visualize`, `benchmark` CLI commands | `kosika/cli.py` | 3-5 days |

---

## Design Principles Preserved

1. **Backward compatibility** — All existing `.kos` programs, triples, and memory APIs continue to work unchanged.
2. **Opt-in progression** — Hypergraph, 5-tier memory, and KL are additive; existing code doesn't need to use them.
3. **Skills as brain regions** — Each capability (maths, memory, networks, reasoning, etc.) is a composable skill with a clear interface.
4. **Deterministic** — No model guesses in skill selection or query evaluation; everything is explicit and inspectable.

---

*This roadmap aligns the existing mature Kosika codebase with the Kosika Maths SPEC, treating SPEC concepts as **skills** in the Kosika Brains architecture.*