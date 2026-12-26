# The Kosika compiler, written in Kosika

It turns a Kosika program into a file the computer runs by itself, with no
Python, no Go and no Kosika engine there.

    python compiler/make.py examples/standalone/primes.kos primes
    ./primes

A program whose `main` takes a record reads it as JSON from its input:

    python compiler/make.py examples/standalone/words.kos words
    echo '{"ask": {"text": "the cat saw the other cat", "most": 2}}' | ./words

## It builds itself

    KOSIKA_NATIVE=path/to/kosika-native python compiler/itself.py kosika-compiler

An engine runs the compiler once, on the compiler's own source. The compiler
that comes out needs no engine: it builds the same source again, and the one it
makes builds it a third time. All three files are the same to the last byte
(627,610 bytes, on 2026-12-25). With `KOSIKA_COMPILER=./kosika-compiler`,
`make.py` uses it in place of an engine, and builds the example above in under
a tenth of a second.

Three things still come from outside. An engine makes the very first one, which
takes about 13 GB of memory for half a minute, because an engine records every
call. `make.py`, which is Python, puts the finished bytes in a file. And
`kosika check`, the type checker, is still part of the engines. See
[docs/STANDING_ALONE.md](../docs/STANDING_ALONE.md).

| File | What it does |
| --- | --- |
| `lexer.kos` | text to words, the same words as both engines |
| `parser.kos` | words to a tree, or a reason with its line |
| `library.kos` | what built programs use for texts, lists, records and input, in Kosika |
| `machine.kos` | the tree to instructions for a 64-bit Intel or AMD processor |
| `program.kos` | the instructions to a Linux program file |
| `main.kos` | all of them together |
| `make.py` | runs the compiler and writes the file |
| `itself.py` | lets the compiler build itself, and compares the results |
| `random_programs.py` | holds built programs to the engines |

## What it can build

- Functions with recursion and its limits; `let`, `var`, `if`, `while`,
  `repeat`, `for` over a range or a list, with `where`, as a statement or a
  value; `break`, `continue`, `return`, `fail` and `match`.
- `Number` (whole ones), `Bool`, `Text`, lists, records and `T?`, in each other
  as deep as you like, with `==` on all of them, f-texts and `...` in records.
- Number: `(a / b).floor()`, `abs`, `min`, `max`, `to_text`.
- Text: `length`, `is_empty`, `slice`, `take`, `drop`, `chars`, `split`,
  `contains`, `starts_with`, `ends_with`, `index_of`, `replace`, `repeat`,
  `reverse`, `trim`, `trim_start`, `trim_end`, `upper`, `lower`, `to_number`.
- Lists: `length`, `is_empty`, `append`, `concat`, `slice`, `take`, `drop`,
  `reverse`, `set`, `contains`, `index_of`, `unique`, `first`, `last`, `sort`,
  `sum`, `min`, `max`, `join`.
- `T?`: `exists`, `or`, `value`.
- A `main` that takes records and gives one.

Failures use the engines' own words, except for an input that does not fit.

## What it cannot build yet

Decimals, `try`, imports, `ensures`, enums, maps, function values, default
values, agents, workflows, models and tools. `upper` and `lower` stop at a
letter outside plain English. It refuses what it cannot build by name and line.
It does not have the engines' full type checker, so check a program with
`kosika check` first. It writes for Linux only, not Windows or phones.

Three things differ from the engines on purpose. A whole number past 64 bits
stops the program with a reason, where the engines go on. And there is no
budget of loops or calls, so an endless loop does not end by itself. Memory is
not given back while a program runs, and it stops with a reason at 4 GB.

## How it is checked

`tests/test_compiler.py` runs with the other tests. For a longer check:

    KOSIKA_NATIVE=path/to/kosika-native python compiler/random_programs.py 250 10000

Even seeds make programs of numbers, odd ones of texts, lists and records.
On 2026-12-25, 1,000 programs (seeds 60000 to 60999), built by the compiler
that had built itself, went like this:

| | |
| --- | ---: |
| same answer as both engines | 371 |
| same failure as both engines | 297 |
| stopped at a number past 64 bits | 206 |
| not valid Kosika, or too slow for the engines | 126 |
| **wrong** | **0** |

Random programs only cover what their writer thinks of. Reading an input has
its own tests, and the compiler building itself is the largest one.
