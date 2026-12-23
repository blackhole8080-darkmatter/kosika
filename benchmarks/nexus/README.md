# Nexus: outside AI software beside Kosika

Nexus does the same job twice, once with current outside agent software and
once with Kosika, so that each round shows what Kosika should learn.

| File | What it is |
| --- | --- |
| `run.py` | The duel. Same jobs, same scripted model answers, both sides scored by code. No key or network. |
| `core.py` | Nexus's first working mind: Pydantic AI for the conversation, Kosika's MCP server for the tools. Saving a file waits for a yes. |
| `tasks/` | The outside solutions of two jobs from `benchmarks/compare`. |
| `test_nexus.py` | Tests with scripted answers. |

## Round 1 · 23 December 2026 · broken model answers

8 broken answers over two jobs (route a ticket, read an invoice), Pydantic AI 2.84.0.

| | Kosika | Pydantic AI as it comes | Pydantic AI, strict |
| --- | --- | --- | --- |
| Broken answers refused | 8 | 5 | 8 |
| Finished right with one retry | 8 | 5 | 8 |
| Lines of code, both jobs | 34 | 41 | 41 |

As it comes, Pydantic AI takes "yes" for true, takes a number written as text,
and drops fields nobody asked for. That is its documented lenient mode, a
choice more than a fault; `strict=True, extra="forbid"` turns it off. So the
honest reading is that both can be equally safe, and Kosika is safe by default.

**What Kosika should learn.** For a choice, Pydantic AI puts the allowed labels
in the answer schema it sends (`enum`), so a server that enforces the schema
cannot return anything else. Kosika's `classify` sends `label: string` and only
checks afterwards, which costs a retry. This matters most for small models.
Not changed here: it touches both engines and should be measured on a real model.

**Limits.** Scripted answers score the software around a model, not a model.
Two jobs are few, and they were written for Kosika's own comparison.

## The parts, checked 23 December 2026

| Part | Choice | Why | State |
| --- | --- | --- | --- |
| Agent loop | Pydantic AI 2.84 (MIT) | typed answers, built-in approvals, runs with Ollama, few dependencies | in `core.py` |
| Tool links | MCP, Python SDK 2.4.1 | the common standard; Kosika already has a server | in `core.py` |
| Local model | `granite4.2:3b` (Apache 2.0, about 2.2 GB) | tools and JSON answers, fits a 16 GB laptop with no GPU | default, not run yet |
| Smaller model | `lfm3:1.7b` (about 1.1 GB; free below 10 million dollars revenue) | for speed | to compare |
| Cloud, free plan | Groq | 1,000 requests a day for each model | optional |
| Hearing and voice | Moonshine, Kokoro | both run on a processor alone | not built |

Kosika's MCP server speaks the 2025-11-25 version. The newest is 2026-07-28,
which drops the opening handshake. The current SDK still falls back, so
nothing is broken today, but the server should learn the new version.
