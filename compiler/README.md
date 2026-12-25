# The Kosika compiler, written in Kosika

It turns a Kosika program into a file the computer runs by itself, with no
Python, no Go and no Kosika engine there.

    python compiler/make.py examples/standalone/primes.kos primes
    ./primes

The compiler itself still runs in one of the two engines, and `make.py`, which
is Python, writes the finished bytes to a file. So this is a first step
towards Kosika standing alone, not the end of the road. See
[docs/STANDING_ALONE.md](../docs/STANDING_ALONE.md).

| File | What it does |
| --- | --- |
| `lexer.kos` | text to words, the same words as both engines |
| `parser.kos` | words to a tree, or a reason with its line |
| `machine.kos` | the tree to instructions for a 64-bit Intel or AMD processor |
| `program.kos` | the instructions to a Linux program file |
| `main.kos` | the four together |
| `make.py` | runs the compiler and writes the file |
| `random_programs.py` | holds built programs to the engines |

## What it can build

Functions of `Number` and `Bool`, with recursion and its limits; `let`, `var`,
`if`, `while`, `repeat`, `for ... in a to b` and `until`, `break`, `continue`,
`return`, `fail`; whole number arithmetic, `(a / b).floor()`, `abs`, `min` and
`max`; and a `main()` that takes nothing and gives a record of `Number` and
`Bool`. Failures use the engines' own words.

## What it cannot build yet

Texts, lists, decimals, other records, `match`, `try`, imports, an input for
`main`, agents, workflows, models and tools. It refuses these by name and line.
It does not have the engines' full type checker, so check a program with
`kosika check` first. It writes for Linux only, not Windows or phones.

Two things differ from the engines on purpose. A whole number past 64 bits
stops the program with a reason, where the engines go on. And there is no
budget of loops or calls, so an endless loop does not end by itself.

## How it is checked

`tests/test_compiler.py` runs with the other tests. For a longer check:

    KOSIKA_NATIVE=path/to/kosika-native python compiler/random_programs.py 250 10000

On 2026-12-25, 1,000 programs (seeds 10000, 20000, 30000 and 40000, 250 each)
went like this:

| | |
| --- | ---: |
| same answer as both engines | 368 |
| same failure as both engines | 233 |
| stopped at a number past 64 bits | 388 |
| the two engines differ from each other | 3 |
| not a fair program, or too slow for the engines | 8 |
| **wrong** | **0** |

The three where the engines differ are one fault: the Python engine cannot
write a number of more than 4,300 digits, and the Go engine can.
