# The language's numbers

How fast Kosika runs, what it costs to check a file, and how much of the
language is written twice. Every program here comes twice: `NAME.kos` and
`NAME.py`, doing the same work and printing the same number, so a number that
looks good can be trusted.

    python benchmarks/lang/scoreboard.py
    python benchmarks/lang/scoreboard.py --runs 3 --json-out benchmarks/lang/baseline.json
    python benchmarks/lang/scoreboard.py --only text

`check` is timed apart from `run`: parse and check is what an editor pays on
every keystroke, and execution is what a program pays. The floor — starting
an engine at all — is printed once, and the ratios at the bottom take it off
so they compare interpreters rather than launchers.

That floor is most of the `check` column. Measured in one process, loading and
checking a program is milliseconds: 2 ms for a twenty-line program, 36 ms for a
356-line one, and ~440 ms for the 4,277-line `examples/agents/coder/main.kos`.
Parsing is the largest single step of that (170–400 ms of the same file, best of
three, on a machine whose timing swings with the load); by profile share, sugar
lowering is ~36% and checking ~11%. Spawned as a process the same check costs
~1.9 s, because this machine needs 0.4–1.6 s to start Python and another ~0.44 s
to import `kosika.cli`. So the `check` column is mostly the launcher, not the
checker — and a checked-AST cache keyed on content would save at most the parse
of an unchanged file: the largest step of a real check, but nothing at all after
an edit. What pays instead is not starting a process per file.

The ten programs, in the order they run:

| program | what it costs |
| --- | --- |
| `01_loop_sum` | one plain loop iteration |
| `02_list_build` | append and read a list |
| `03_list_slice` | copying the tail of a list |
| `04_records` | building and reading records |
| `05_recursion` | a function call, recursively |
| `06_text_build` | text concatenation |
| `07_text_split` | split and per-word work |
| `08_nested_loop` | nested iteration |
| `09_text_search` | searching a growing text |
| `10_calls` | a one-line function called 20000 times |

A row that fails a check, a run, or a number the Python twin does not agree
with is reported as a problem and the scoreboard exits 1, so this can gate a
change to either engine.
