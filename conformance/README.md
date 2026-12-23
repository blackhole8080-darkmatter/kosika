# Kosika conformance suite

What Kosika means, written as programs with the results they must give.
An engine is an implementation of Kosika if it passes this suite. The
suite, not any one engine, is the judge.

Today there are two engines: the reference engine in `kosika/` (Python)
and the native engine in `native/` (Go). The native engine exists so that
Kosika can run on a machine with no Python.

## What is here

    cases/NAME.kos             a program whose tests must all pass
    cases/NAME.expected.txt    what `test` prints for it
    failing/NAME.kos           a program whose tests fail on purpose
    failing/NAME.expected.txt  what `test` prints for it, failures and all
    refused/NAME.kos           a program the checker must refuse
    refused/NAME.expected.txt  the one line `test` prints for it

Every program here gives the same result on any machine. It reaches no
file and no real model; where a workflow asks a model or uses a tool, the
test scripts what it answers.

`builtin_answers.jsonl` holds about 2,000 calls of the built-in methods and
operators, on inputs chosen to be awkward, each with its answer or failure.
Both engines are held to it, to the last digit, by
`tests/test_builtin_answers.py` and `native/builtin_answers_test.go`.

## What an engine must do

For each `.kos` file, `ENGINE test FILE` must print exactly the text in
the file beside it, and end with exit code 0 when every test passed, 1
when one failed, and 2 when the program was refused before it ran. A
refused program prints `Check failed: ` and the reason, and nothing else. Line ends may be `\n` or `\r\n`.

An engine must also split every `.kos` file in this repository into the
same tokens as the reference: `ENGINE tokens FILE` prints one JSON object
a line, `{"kind", "value", "line", "column"}`.

A program whose first line is `// requires: NAME` is checked only on an
engine that claims `NAME`. Both engines print what they read with
`ENGINE capabilities`, one a line. `tests/test_conformance.py` holds the
native engine to the reference's list: a capability it claims must pass
the suite's cases, and one it does not claim is skipped by name.

`tests/test_conformance.py` holds both engines to this.

## How a case is added

Write `cases/NAME.kos`. Then let the reference engine say what it prints:

    python -m kosika.conformance write

Read the new `.expected.txt` before committing it. It becomes the law, so
it must be what Kosika should do, not merely what one engine happens to do.

## What the suite does not cover yet

- Swarms.
- Stores and tables: `store ... at ... { table ... }` and the database file
  behind it.
- A change that waits for an approval and then runs: `require approval` is
  refused and checked by these programs, but none carries an approval
  through to the tool that runs.
- Vectors and matrices, and `std/nn.kos` beyond loading it.
- 38 passing programs, 12 failing ones and 95 refused ones are a beginning. A method or rule
  that no case uses is not held to anything.

## Every other program: `agree`

`python -m kosika.conformance agree ENGINE` holds every `.kos` file elsewhere
in the repository to one rule: what one engine checks, the other checks,
and its tests come out the same. An engine that lacks a feature refuses it
by name. The exceptions, with reasons, are in `known_gaps.txt`; a listed
program the engines come to agree on fails the gate until its line is
taken out, so the list only shrinks. See `docs/proposals/0005-check-means-run.md`.
