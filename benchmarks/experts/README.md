# Language experts: Kosika as the pseudocode

    kosika translate FILE --to python|go [--function NAME] [--output FILE]

`std/expert.kos` writes a Kosika function in Python or Go. `kosika/experts.py`
then runs the original and the translation on the same made-up inputs. A
translation counts only when every answer is the same.

What an expert knows about a language is its book,
`kosika/app_assets/expert_book.json`: one small function for each of 76
built-in methods, per language. A model can teach these. An answer is kept only
when it does what Kosika's own method does, on inputs the model mostly never saw.

## Results, 2026-12-23

500 of the 4,507 functions this can test in `kosika/std`, drawn with seed 777146 on
2026-12-24. The library had grown since that seed was first used (464 and 464 the
same, 0 and 1 different), so the seed draws other functions now:

| | Python | Go |
|---|---|---|
| Same on every input | 472 | 471 |
| Different, so refused | 0 | 1 |
| Not covered yet | 1 | 1 |
| Cannot tell: Kosika answers too few of the inputs | 27 | 27 |

This is after Kosika's two engines were made to agree. That changed how a
number that rounds to nothing is written ("0.0", never "-0.0"), and left the
`to_fixed` phrase of both languages out of date: on seed 146146, 14 Python and
13 Go translations came out different, all refused. The lesson had skipped that
question while the engines disagreed. It asks it now, and the two phrases were
rewritten. Before the engine change, seed 90210 gave 473 the same in Python and
466 in Go.

Of the 5,050 functions in `kosika/std` and the examples that open, 26 use
something the experts have no words for. Before this stage it was 297 of 5,045,
and 210 of those only needed `sort_by`.

New in this stage: `sort_by`, `min_by`, `max_by`, `sum_by`, `group_by`,
choices, maps, `try`, `ensures`, loops with a limit, `while` as a real loop,
long joined texts, and 12 more phrases. In Go a map keeps the order its keys
came in, and each kind of a choice is a record of its own.

The book now has 76 phrases per language. Qwen3 4B taught 63 of the Python ones
and 54 of the Go ones; a person wrote the other 35. On the 12 new lessons it
passed 11 in Python and 8 in Go.

A run on 500 functions with another seed (31337) came first. It showed five
phrases that had passed and were still nearly right: a sine of -0.0 where
Kosika has 0 (it shows in `to_fixed`), and 0.00000015 where Kosika writes
1.5e-07. Lessons now ask for those too, and a yes or no phrase has to be tried
on inputs that give both answers.

## The first stage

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
  digit. Whole functions get no such allowance.
- Not covered: functions held in a name, matrices and vectors, dates, a `match`
  on a value that may be missing, workflows, agents and tools.
- In Go, capitals follow one letter at a time: "ß" stays "ß" where Kosika gives
  "SS". The made-up inputs do not have such letters.
- Go numbers are float64, so whole numbers past 2^53 lose digits. Kosika's
  limits on size and recursion are not carried over.
- For the other way, from Python or Go into Kosika, see
  [benchmarks/reading](../reading/README.md).

## Run it again

    python benchmarks/experts/check.py --count 500 --seed 777146
    python benchmarks/experts/teach.py --model M --model-url URL --out FILE.json
