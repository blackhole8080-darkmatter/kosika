# Kosika standing alone

The aim, set by Aryan on 2026-12-24: Kosika is one piece that does not depend
on Python or Go, and can still write other languages when that is useful.

## What it depends on today

Counted on 2026-12-25.

| Part | Written in | Lines |
| --- | --- | ---: |
| First engine, Studio, most commands | Python | 91,585 |
| Second engine | Go | 26,070 |
| Desktop windows | Go | 10,326 |
| Kosika's own library | Kosika | 65,117 |

- **Without Python** the Go engine already checks, tests, runs, replays and
  serves programs. Studio, training, translating and most project commands
  still need Python.
- **Without Go** the Python engine does all of its work. The desktop windows
  need Go.
- **Without both**, nothing ran until the compiler in [`compiler/`](../compiler/README.md).
  It builds programs of numbers, texts, lists and records that run by
  themselves, and it builds itself.

## The way there

1. Small number programs that run by themselves. **Built.**
2. Texts, lists and records, and an input. **Built.**
3. The compiler builds itself. **Built**, sooner than planned: it needs no
   decimals. An engine is needed once, to make the first one.
4. Decimals, `try` and imports, a way to write a file, and the type checker in
   Kosika. After this neither engine is needed to check, make or run plain
   Kosika programs.
5. Windows and phones as targets.
6. Agents, tools, models and run records, then Studio.

The two engines stay until each step gives the same answers as they do. They
are how we know the new one is right.

## What will always be outside

The operating system, for files, windows and the network. Encrypted
connections are safest left to well-tested outside code. Models run in
programs such as Ollama.
