# Changelog

Changes to the Kosika language, runtime and Studio. Newest first. The longer,
task-by-task log of what was tested is `CHANGELOG-claude.md`.

## Unreleased: discrete maths

`std/discrete.kos` works with graphs, which are points and the joins between
them: a walk over every join exactly once, or why there is none; the fewest
colours for the points; connected parts and trees. Play with it, from the seven
bridges of Königsberg to your own: `kosika play examples/live/graph_board.kos`.

## Unreleased: quantum physics

`std/quantum.kos` moves a quantum particle as a wave along a line, with any
wall in its way, and gives the exact theory beside it. Ask Designs for
"quantum tunnelling through a wall 2.5 high and 1 thick at speed 2" to see it
drawn, or play with it: `kosika play examples/live/quantum_wall.kos`.

## Unreleased: one style for everything

`std/style.kos` describes a look once and gives it to a web page, a live app
(`dressed` in `std/live.kos`), a poster and an anime scene. There are 18 styles:
the hologram, the shadow, the six film looks and the ten palettes. Kosika
measures that words can be read and that nothing looks like a warning by
accident. `node software/styled.mjs OUTDIR` makes all of it for one film.

## Unreleased: borrowing

A record can use another record's functions in one visible line:
`borrow gallop, tired from Horse`. Only what is named is borrowed, and it is
checked as if it had been written in the borrowing record. See
`examples/borrowing.kos`.

## Unreleased: live apps and games

`std/live.kos` and `kosika play FILE.kos`: a program with `start`, `on` and
`look` answers clicks, keys, typing and the clock. `--save PAGE.html` writes
one page that runs by itself, offline. Two examples are in `examples/live/`.

## Unreleased: Python and Go read into Kosika

`kosika translate FILE.py` or `FILE.go` writes the file's functions in Kosika.
Each is run beside the original on the same inputs, and only those that answer
alike are written, with tests made of the original's answers. On functions not
seen while building it: 134 of 423 in Python, 152 of 673 in Go. See
`benchmarks/reading/README.md`.

## Unreleased: the two engines give the same answers

Every built-in method and operator was called in both engines on tens of
thousands of awkward inputs, and what differed was fixed. About one answer in
35 differed before; about one in 100,000 did after, all with numbers of
hundreds of digits.

Answers that change:

- `days_until` was wrong in the Go engine for dates more than 292 years apart.
- `inverse` gave an empty matrix in the Python engine for a matrix too close
  to having no inverse. It now fails, and says so.
- A whole number that came from a division, such as `6 / 2`, now works as a
  size or a position everywhere: `truncate`, `identity`, `zeros`, `one_hot`,
  `top_words`, graph nodes and matrix powers refused it in the Python engine.
- `round` is right for numbers above 2^52 and just under a half.
- `to_fixed` never writes minus zero: `(-0.04).to_fixed(1)` is "0.0".
- `upper`, `lower`, `capitalize` and `title` follow the whole Unicode rules in
  the Go engine: "ß" in capitals is "SS".
- `sin` and `cos` take whole turns off first, so large angles keep their digits.
- `exp`, `log` and `power` agree to the last digit, whatever the computer.
- `sum`, `average` and `sum_by` add in order, as `+` does, on every Python
  version. Python 3.12 had changed what they gave.
- Very large and very small decimals, and minus zero, are written in traces the
  same way by both engines.

`conformance/builtin_answers.jsonl` keeps them equal: about 2,000 calls with
their answers, which the tests of both engines must match.

## 1.0.0

The version number moves from 0.1.0 to 1.0.0. Nothing in the language, the
runtime or the tools changed in this release; only the number and the places
that show it.

- Package version (`pyproject.toml`, `kosika.__version__`) is 1.0.0.
- The language contract identifier is `kosika-language/1.0.0` (it is built from
  the package version).
- The MCP server version, the language server version, the VS Code extension
  and the Studio desktop build identity all say 1.0.0.
- `README.md`, `KOSIKA.md`, `GETTING_STARTED.md` and `EXAMPLES_GUIDE.md` use the
  new number.

Left alone on purpose: the version numbers of example manifests, the phone MCP
tool (`phoneMCPVersion`), the older design notes that describe the language as
it was at 0.1.0, and the package name in `pyproject.toml`.

## 0.1.0

The first public prototype.
