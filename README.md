<p align="center">
  <img src="docs/images/kosika-logo.png" alt="Kosika Studio" width="540">
</p>

<p align="center">
  <b>Agents that can prove what they did.</b><br>
  A language for AI agents: checked before it runs, granted tool by tool,
  recorded second by second — and replayed without asking a model anything.
</p>

<p align="center">
  <a href="https://blackhole8080-darkmatter.github.io/kosika-site/"><b>Website</b></a> ·
  <a href="GETTING_STARTED.md">Getting started</a> ·
  <a href="TUTORIAL.md">Tutorial</a> ·
  <a href="KOSIKA.md">Language contract</a>
</p>

An early prototype (earlier codename: Synapse). Not ready to depend on — see
[Status](#status-a-prototype-not-a-released-language).

## Start here

```text
python -m pip install https://github.com/blackhole8080-darkmatter/kosika/archive/refs/heads/studio.zip
kosika new hello && cd hello          # a complete agent, with its own test
kosika test main.kos                  # the test supplies the model's answers
kosika run main.kos --input input.json --model-fixture responses.json
kosika replay run_trace.jsonl         # no model, no bill, the same answer
kosika studio . --model qwen2.5:7b    # watch a run, then read what it did
```

`kosika new lab --kind researcher` starts the fuller example: the model extracts
claims from sources, code verifies every quote, and four tests plus a recorded
`responses.json` run it without a model.

`kosika new lab --project` also writes `kosika.toml` (so `kosika build` works)
and `AGENTS.md`, a short note that tells an AI agent which commands check its
work and which limits it keeps. It grants nothing.

A run needs the model *granted*: `--model` names one, `--model-fixture` answers
from a file. [GETTING_STARTED.md](GETTING_STARTED.md) is the fifteen-minute
version; [TUTORIAL.md](TUTORIAL.md) ends with a run you can replay.

## What the language enforces

Three claims, and the checker is what makes them true.

**Checked before it runs.** A model's answer is accepted only if it is a
complete record of the type you declared. A program that does not check does
not run.

```kosika
record Question { text: Text }
record Answer { text: Text confidence: Number }
model writer { input: Question output: Answer }

workflow answer(question: Question) -> Answer {
  step respond {
    let result: Answer = use_model writer(text: question.text)
    return result
  }
}
```

**Granted, tool by tool.** Commands and file access happen only through a
declared `system` tool, and only when you grant and approve it. Declaring a
model grants no network — that is `--model`.

```kosika
tool save_note {
  source system "files"
  operation: "write"
  access: execute
  input: FileWrite
  output: FileWritten
}
```

`--approve` stops before each such call, shows the tool and its arguments, and
asks `Approve this one action? [y/N]`. Anything but yes skips that call; with no
terminal to ask in, the run pauses.

**Recorded, run by run.** Every step, answer, and the exact words sent to the
model are in the trace. Replay validates it and returns the same result without
a model, so a bug report can carry its own reproduction.

```text
kosika run main.kos --trace run.jsonl
kosika replay run.jsonl
```

## Bring your Python tools

Existing Python code does not have to be rewritten. Decorate a function; the SDK
turns its parameters and return annotation into the same closed records the
checker uses, and `component describe` pins the artifact:

```python
from dataclasses import dataclass
from kosika.component_sdk import ErrorSpec, ToolFailure, component, serve

@dataclass(frozen=True)
class Answer:
    text: str

@component(
    id="example.uppercase-python",
    version="1.0.0",
    access="analyze",
    effects=("cpu:compute",),
    errors=(ErrorSpec("input:invalid"),),
)
def uppercase(text: str) -> Answer:
    if not text.strip():
        raise ToolFailure("input:invalid", "Text must not be blank")
    return Answer(text.upper())

if __name__ == "__main__":
    serve()
```

```text
kosika component describe uppercase.py --output uppercase.component.json
kosika component declaration uppercase.component.json --output tools/uppercase.kos
kosika run main.kos --component-manifest uppercase.component.json \
  --component-runtime python --allow-component-effect cpu:compute
```

`component declaration` writes the enums, closed records, and `tool` block the
checker needs from that same contract, and exports them, so the workflow only
needs `import "tools/uppercase.kos"`. It parses and re-checks its own output and
refuses a shape Kosika cannot express — an `integer` field, an open record, an
enum value that is not an identifier — instead of guessing.

The contract pins the file's SHA-256; the host re-hashes it before every call,
checks both schemas against the declared Kosika tool, and accepts only the
error codes it declares. Generated declarations grant nothing on their own: the
host still grants the manifest, effects, and capabilities at run time. The SDK
is standard-library only, so it can be vendored beside a tool whose Python
environment does not install Kosika. See
[DEVELOPMENT.md](DEVELOPMENT.md#cross-language-component-contracts) and the
[Python uppercase example](examples/components/uppercase_python.py).

## Live apps and games

An app is three plain functions: how it starts, what each event changes, and
what to show.

```kosika
import "std/live.kos"

record Counter { count: Number }

fn start() -> Counter { return {count: 0} }

fn on(app: Counter, event: Event) -> Counter {
  return if event.name == "add" { {count: app.count + 1} } else { app }
}

fn look(app: Counter) -> View {
  return stack([words(f"Clicked {app.count} times"), button("Add one", "add")])
}
```

    kosika play examples/live/lanterns.kos
    kosika play examples/live/lanterns.kos --save lanterns.html

One style can dress an app, a website, a poster and an anime scene
(`std/style.kos`). Name one, or change a colour of it, and all of them follow:

    kosika play examples/live/many_looks.kos
    node software/styled.mjs out --style hologram

The first opens it on this computer. The second writes one page of about 8 MB
that holds the app and Kosika itself, so it opens on another computer or a
phone with no server and no network. The functions cannot reach a file, the
network or a model, and `kosika test` can play a whole game without a screen.
Both commands need Go, and Kosika
installed from its whole folder with `python -m pip install -e .`, because the
Go engine is built from the source in that folder.

## The same functions in Python or Go

    kosika translate examples/translate/shop.kos --to go

Kosika is the pseudocode. Each function is written in the other language, then
the original and the translation are run on the same inputs. Only those that
answered alike are given to you; the rest are named, with the reason. See
[benchmarks/experts](benchmarks/experts/README.md) for how much this covers.

    kosika translate examples/translate/grades.py --output grades.kos

This goes the other way, for `.py` and `.go` files. It reads fewer functions:
see [benchmarks/reading](benchmarks/reading/README.md).

## Evidence, and its limits

`kosika compare-python` runs six tasks written three ways — Kosika, plain
Python, and Python that also rejects wrongly shaped data. All three return the
same answers:

| | Kosika | Python, plain | Python, checked |
| --- | --- | --- | --- |
| Lines of code, all six tasks | 84 | 81 | 108, plus 35 shared helper lines |
| Lines, four data tasks | 50 | 38 | 47 |
| Lines, two model tasks | 34 | 43 | 61 |
| Tokens, all six tasks | 817 | 633 | 899, plus 286 in helpers |
| Bad-data cases refused, of 20 | 20 | 9 | 20 |

Kosika is about the size of plain Python and heavier in tokens, mostly for record
declarations. The advantage is not size: it refused every bad case, where plain
Python accepted 11 of 20. Those cases were chosen by the author, so read that
row as "what Kosika checks for free", not an error rate. Details in
[KOSIKA_PLAN.md](KOSIKA_PLAN.md).

`benchmarks/researcher` (in [kosika-agents](https://github.com/blackhole8080-darkmatter/kosika-agents)) asks forty questions about a folder of notes, nothing
scripted. Last run: `qwen2.5:7b` was right 39 of 40 with no false answer;
`qwen2.5:1.5b` was right 32 times with 8 false answers. Its README has the
tables and what the numbers do not show.

```text
python ../kosika-agents/benchmarks/researcher/run.py --model qwen2.5:7b --embed-model nomic-embed-text
```

`spec-eval` asks whether a model can write Kosika from
[AGENT_GUIDE.md](AGENT_GUIDE.md) alone: 40 specs (20 short, 20 project-sized), each judged by the checker, its
required declarations and an exact fixture-backed result.

```text
kosika spec-eval
kosika spec-eval --solver model --base-url URL --model NAME
```

## Studio

```text
kosika studio FOLDER --model MODEL --allow-folder FOLDER
```

It opens its own window and shows every agent under `FOLDER`. During a run each
step lights up; afterwards you read what it did in plain words, what went to the
model and came back, what it remembers, the agent's map, and the code with the
checker's first problem under it.

![Kosika Studio, showing a recorded run](docs/images/site-studio.jpg)

Studio does only what its command allowed: it listens on 127.0.0.1, requires a
token on every request, and without `--model` it shows and tests but runs
nothing. A recording replays at one, two or four times speed.

## The Kosika family

This repo is the language: the checker, the two engines (Python and Go), the
standard library, Studio, the example agents and the tests. Everything built
on top of it lives in its own repo, so each one stays small and easy to read.

| Repo | What you'll find |
| --- | --- |
| [kosika-designs](https://github.com/blackhole8080-darkmatter/kosika-designs) | Ask a question, get a drawing that explains it. Hover a sentence and the part it talks about lights up. |
| [kosika-app](https://github.com/blackhole8080-darkmatter/kosika-app) | Kosika Chat, which answers in words and draws beside them, and MayaOS. |
| [kosika-site](https://github.com/blackhole8080-darkmatter/kosika-site) | The website and its film. |

![A sunflower drawn from the Fibonacci angle, from Kosika Designs](docs/images/sunflower-fibonacci.jpg)

The drawing code itself is part of the standard library here
(`kosika/std/designs*.kos`), so any Kosika program can draw.

## Gallery: what Kosika draws

Kosika draws its own mathematics as white lines in 2D and 3D, from
`std/designs_plot.kos`: curves, surfaces, implicit shapes found by marching
tetrahedra, knots as tubes, Platonic solids, and drawings that move. Ask an
agent for maths and it draws it. The guide for agents is
[docs/KOSIKA_MATH_DRAWINGS.md](docs/KOSIKA_MATH_DRAWINGS.md).

<table>
<tr>
<td><img src="docs/images/art/s-gyroid.gif" width="260" alt="A gyroid turning"></td>
<td><img src="docs/images/art/a-black-hole.gif" width="260" alt="A black hole"></td>
<td><img src="docs/images/art/m-taylor-growing.gif" width="260" alt="A Taylor series growing term by term"></td>
</tr>
<tr>
<td>Gyroid: sin x cos y + sin y cos z + sin z cos x = 0</td>
<td>A black hole: space-time as a funnel</td>
<td>A Taylor series, one more term each beat</td>
</tr>
<tr>
<td><img src="docs/images/art/s-trefoil.gif" width="260" alt="A trefoil knot drawn as a tube"></td>
<td><img src="docs/images/art/s-seashell.webp" width="260" alt="A seashell surface"></td>
<td><img src="docs/images/art/p-complex-modulus-3d.webp" width="260" alt="The modulus of a complex function as a 3D landscape"></td>
</tr>
<tr>
<td>A trefoil knot, as a tube</td>
<td>A seashell, a spiral that grows as it turns</td>
<td>|f(z)| of a complex function, in 3D</td>
</tr>
</table>

<img src="docs/images/art/b-brain-maths-3d-lit.webp" width="520" alt="The Kosika Brain drawn in 3D: sense, recall, think, check, act and learn">

The Kosika Brain (sense, recall, think, check, act, learn), drawn in 3D.

**See all of it moving, and some of it live in 3D, in the
[Kosika Gallery](https://blackhole8080-darkmatter.github.io/kosika-site/gallery/).**

## Use it from an AI assistant

`kosika-mcp` is a Model Context Protocol server: an assistant can read the guide,
then write, check, repair, test, run, replay, map and declare Kosika programs
itself.

| Tool | What it does |
| --- | --- |
| `kosika_guide` | Returns `AGENT_GUIDE.md` |
| `kosika_check` | Checks a program; returns codes, messages and lines |
| `kosika_repair` | Names the token to change for a typo, and returns a patch that checks clean |
| `kosika_test` | Runs the program's own `test` blocks and reports each by name |
| `kosika_run` | Runs a workflow with the inputs and scripted answers supplied |
| `kosika_replay` | Validates a trace from `kosika_run` and returns its result |
| `kosika_map` | Describes what a checked program declares |
| `kosika_declare` | Turns a pinned component contract into Kosika declarations |

```text
claude mcp add kosika -- kosika-mcp
```

No power of its own: programs arrive as text and are checked in a temporary
folder, no tool takes a file path, address or command, and `kosika_run`,
`kosika_test` and `kosika_repair` never call a real model or tool.

## Status: version 1.0.0, a young language

Version `1.0.0` is the first numbered release line. The design is still young
and the API can change, so every change is listed in `CHANGELOG.md`.

- **Works today.** A parser, checker and runtime; typed records, functions,
  bounded loops, modules and workflows; declared models, bounded agents, tools
  and capabilities; approval-gated execution; deterministic mindmaps; structured
  diagnostics; an LSP backend; installable `kosika` and `kosika-lsp` commands; a
  local `.kos` workbench; offline replay of recorded traces.
- **Incomplete.** A demonstrated live-model setup, published releases and remote
  delivery, swarm messaging and consensus, component sandboxing,
  expression-precise checker spans, and the full author/check/repair/run loop.
  Some features are declared or exposed as host experiments without being
  integrated end to end.
- **[KOSIKA_VISION.md](KOSIKA_VISION.md) is a design target, not a description of
  this codebase** — tensors, memory bubbles, personality policies, an extension
  ecosystem, consensus. Most of it is not built.

If you are evaluating Kosika for real use, it is not there yet. If you are
evaluating the *idea* — authority, evidence and replayability enforced by the
language, not convention — read on.

## Where the detail lives

| Read | For |
| --- | --- |
| **[docs/LANGUAGE_DETAIL.md](docs/LANGUAGE_DETAIL.md)** | Every feature in full: thinking steps, planning agents, skills, sessions, vectors and graphs, parallel steps, the Python SDK, environments, manifests, the MCP adapter, swarms, mindmaps |
| [GETTING_STARTED.md](GETTING_STARTED.md) | Install and a first agent in fifteen minutes |
| [TUTORIAL.md](TUTORIAL.md) | Nothing to a running, replayable model workflow |
| [KOSIKA.md](KOSIKA.md) | The versioned contract: grammar, typing, execution, capabilities, replay |
| [AGENT_GUIDE.md](AGENT_GUIDE.md) | The language guide written for AI authors |
| [DEVELOPMENT.md](DEVELOPMENT.md) | Examples, APIs, security boundaries, limitations |
| [KOSIKA_PLAN.md](KOSIKA_PLAN.md) | Capability matrix, verification record, backlog |
| [KOSIKA_VISION.md](KOSIKA_VISION.md) | The long-term target — argued for, not claimed |
| [docs/SELF_DEVELOPMENT.md](docs/SELF_DEVELOPMENT.md) | Kosika improving Kosika: the survey, the check, the ledger |
| [docs/notes/](docs/notes/README.md) | Plans, reviews and research notes from building Kosika, each with what happened since |

## Repository

| Path | What it holds |
| --- | --- |
| `kosika/` | The language: lexer, parser, checker, runtime, and tools |
| `kosika_lsp/`, `editors/` | Editor support (language server, VS Code extension) |
| `examples/`, `benchmarks/`, `tests/` | Example programs, the spec benchmark, the test suite |
| `native/` | The Go engine, `kosika-native` |
| `network/`, `ui/`, `hive/` | Manifests, UI styles, agent notes |
