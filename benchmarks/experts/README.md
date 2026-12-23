# Language experts: Kosika as the pseudocode

    kosika translate FILE --to python|go [--function NAME] [--output FILE]

`std/expert.kos` writes a Kosika function in Python or Go. `kosika/experts.py`
then runs the original and the translation on the same made-up inputs. A
translation counts only when every answer is the same.

What an expert knows about a language is its book,
`kosika/app_assets/expert_book.json`: one small function for each of 64
built-in methods, per language. A model can teach these. An answer is kept only
when it does what Kosika's own method does, on inputs the model mostly never saw.

## Results, 2026-12-23

**The teacher** was Qwen3 4B (instruct 2507, Q4_K_M) on a 4-core CPU, with an
empty book and up to three tries per phrase.

| | Python | Go |
|---|---|---|
| Passed the first lesson test | 57 of 64 | 50 of 64 |
| Kept in the book after the stricter tests | 54 | 48 |
| Written by a person (`"by": "person"`) | 10 | 16 |

The first test was too easy. On 300 functions with the book it produced, 37
Python and 11 Go translations came out different, and most of the Python ones
went back to two taught phrases: 1 written as "1.0", and decimals cut off
instead of rounded. Lessons now also use long decimals, whole numbers held as
floats and both ends of a text or list, with more than one set of inputs. Eight
taught phrases failed that. The teacher was asked again: six passed, two were
refused, and one of the six failed a later set and was dropped. Two more Python
phrases asked a whole number for `is_integer`, which it has only from Python
3.12, so they were replaced too.

**The experts**, with the final book, on 300 of the 4,181 functions in
`kosika/std` (seed 4242, first run on this seed):

| | Python | Go |
|---|---|---|
| Same on every input | 267 | 263 |
| Different, so refused | 1 | 5 |
| Not covered yet | 18 | 18 |
| Cannot tell: Kosika answers too few of the inputs | 14 | 14 |

The prompt wording was changed once, after watching the first 14 or so Python
lessons, so the Python lesson score is not from an untouched test.

## What this does not show

- The same on 40 inputs is evidence, not a proof for every input.
- `sin`, `cos`, `log`, `exp` and `power` phrases in Go may differ in the last
  digit. Kosika's own two engines do too. Whole functions get no such allowance.
- Not covered: `try`, choices, maps, functions as values, `sort_by` and other
  `field:` methods, matrices, loops with a limit, `ensures`, nested functions,
  records with functions of their own, workflows, agents and tools.
- Go numbers are float64, so whole numbers past 2^53 lose digits. Kosika's
  limits on size and recursion are not carried over.
- It goes one way. Reading Python or Go back into Kosika is not built.

## Run it again

    python benchmarks/experts/check.py --count 300 --seed 4242
    python benchmarks/experts/teach.py --model M --model-url URL --out FILE.json
