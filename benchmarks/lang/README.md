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
