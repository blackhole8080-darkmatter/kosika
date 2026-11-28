<!-- gitnexus:start -->
# GitNexus — Code Intelligence

This project is indexed by GitNexus as **kosika**.

> Index stale? Run `node .gitnexus/run.cjs analyze --index-only` from the project root — it auto-selects an available runner. No `.gitnexus/run.cjs` yet? Bootstrap with `npx`, `bunx`, or `pnpm dlx` — e.g. `bunx gitnexus@latest analyze` (npm 11 npx crash; #1939).

## Always Do

- **MUST run impact before editing.** Use `impact({target: "symbolName", direction: "upstream"})` or `node .gitnexus/run.cjs impact "symbolName" --direction upstream --repo .`; report callers, processes, and risk. Never substitute grep for graph analysis.
- **MUST analyze graph changes before committing.** Use `detect_changes({scope: "all"})` (MCP) or `node .gitnexus/run.cjs detect-changes --scope all --repo .` (CLI fallback). `partial: true` or `truncated: true` is not a clean check — a zero means unseen, not unaffected; re-run it. For regression review: `detect_changes({scope: "compare", base_ref: "main"})` or `node .gitnexus/run.cjs detect-changes --scope compare --base-ref "main" --repo .`.
- MUST warn on HIGH/CRITICAL `risk` pre-edit; never use `riskSharedAxes` to waive a HIGH/CRITICAL `risk` warning. Compare File/symbol: MCP File omits axes; Graph-RAG expands File.
- **MUST treat `risk: UNKNOWN` as unresolved, not as low.** An empty caller set is not evidence the symbol is unused — it can also mean the callers are not resolvable by the index (plain-object property access, dynamic dispatch, cross-language calls). `impact` pairs `UNKNOWN` with a `riskNote` saying so. Confirm with a text search before treating the symbol as safe to change or delete; do not proceed on the strength of a zero.
- **MUST use `query({search_query: "concept"})` for concepts/flows, `context({name: "symbolName"})` for a named symbol, or `impact` for blast radius, on read-only callers, dependencies, imports, or execution flow.** Graph first; text search only for empty/`UNKNOWN`/literals.
- For security review, `explain({target: "fileOrSymbol"})` lists taint findings (source→sink flows; needs `analyze --pdg`).

## Never Do

- NEVER edit a function, class, or method before MCP/CLI impact analysis.
- NEVER ignore HIGH or CRITICAL risk warnings from impact analysis, and never read `UNKNOWN` as an all-clear — it means the walk could not answer, which is the one verdict that requires confirming by other means.
- NEVER rename symbols with find-and-replace — use `rename` which understands the call graph.
- NEVER commit before MCP/CLI graph change analysis.

## Resources

| Resource | Use for |
| --- | --- |
| `gitnexus://repo/kosika/context` | Codebase overview, check index freshness |
| `gitnexus://repo/kosika/clusters` | All functional areas |
| `gitnexus://repo/kosika/processes` | All execution flows |
| `gitnexus://repo/kosika/process/{name}` | Step-by-step execution trace |

## CLI

| Task | Read this skill file |
| --- | --- |
| Understand architecture / "How does X work?" | `.claude/skills/gitnexus-exploring/SKILL.md` |
| Blast radius / "What breaks if I change X?" | `.claude/skills/gitnexus-impact-analysis/SKILL.md` |
| Trace bugs / "Why is X failing?" | `.claude/skills/gitnexus-debugging/SKILL.md` |
| Rename / extract / split / refactor | `.claude/skills/gitnexus-refactoring/SKILL.md` |
| Tools, resources, schema reference | `.claude/skills/gitnexus-guide/SKILL.md` |
| Index, status, clean, wiki CLI commands | `.claude/skills/gitnexus-cli/SKILL.md` |

<!-- gitnexus:end -->

> **Bootstrap GitNexus:** pin it — `npm i -g gitnexus@1.6.12`. npm 12 crashes on
> `gitnexus@latest`; the reason is under *Bootstrapping GitNexus on npm 12* below.
>
> **Scale:** ≈21.6k graph nodes, 51.8k edges, 747 flows — `gitnexus status` has live figures.

## Kosika and the graph

GitNexus has no parser for `.kos`, so the whole Kosika layer -- `kosika/std`,
`site/tools`, every page builder -- is invisible to it. `impact` on a `.kos`
symbol answers `"error": "Target '<name>' not found"` with `risk: UNKNOWN`, and a
`.kos` file never appears among `detect_changes`' changed symbols.

That is a gap in the index, not a finding. Do not read it as "nothing calls
this". For a `.kos` symbol, establish its callers with a text search
(`grep -rn "name" --include=*.kos kosika site`) and report that the graph could
not answer, exactly as the `UNKNOWN` rule inside the block above requires.
Python and JavaScript symbols do resolve, so the graph still answers for
`kosika/*.py`, `site/tools/*.py` and the site's scripts.

This section sits outside the generated block on purpose: `gitnexus analyze`
rewrites everything between the markers and leaves this untouched.

## Bootstrapping GitNexus on npm 12

`gitnexus@latest` crashes the npm resolver under npm 12 (`npm error Invalid
Version:`), so the `npx`/`npm exec` bootstrap in the block above never reaches
the CLI. Pin it once instead: `npm i -g gitnexus@1.6.12` — user-level prefix, no
admin needed. The pin also puts a real `gitnexus` on PATH, which is the runner's
preferred path, so hooks and `node .gitnexus/run.cjs` stop shelling out to npx.
This note is outside the generated block for the same reason as the one above:
`gitnexus analyze` rewrites everything between the markers.

## Corrections for gitnexus 1.6.12

Four claims the generated block still makes that do not hold here:

- It blames the bootstrap failure on "npm 11 npx"; npm 12 is what is installed
  and the failure is the `@latest` spec itself, not the npm version.
- It suggests `bunx gitnexus@latest analyze`; pin the version instead, for the
  same reason.
- `rename`, `query`, `context` and `explain` are MCP tools. The CLI has no
  subcommand for any of them: use `gitnexus impact` and `gitnexus
  detect-changes`, or the MCP server when the editor has one configured.
- `partial` and `truncated` are MCP result fields. The CLI's `detect-changes`
  prints prose, so a clean CLI run means no changed symbols in the diff, not
  those flags.
