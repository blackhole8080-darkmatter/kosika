# The service officer

An agent with no recipe. It is told what is known and what is wanted, and
finds its own way there, with no model.

    kosika run examples/officer/main.kos --input examples/officer/ask.json --memory officer-memory

The ask is for a month's total bill and for how many requests are in flight.
The log is broken, so the officer's first idea fails. It estimates the peak
from the day's traffic instead, and gives the bill. It has never been taught
how to work out requests in flight, so it says which lesson it lacks and does
not guess.

## Being taught

    kosika run examples/officer/main.kos --workflow study --input examples/officer/ask.json \
        --memory officer-memory --model MODEL --model-url URL

A model is asked for that one lesson. What it answers is a formula, and
Kosika works out four examples with it, two of which the model never saw. A
formula that misses one is sent back, at most twice, then given up. One that
gets them all is kept in `officer-memory`. Run the first command again and
the officer answers both, alone.

## How it is made

- `skills` says what each skill needs and gives. No order is written anywhere.
- `std/planner.kos` finds the order, and after each skill looks at what is
  true, not at what the skill says of itself.
- `std/taught.kos` marks what a teacher says.
- Going to the teacher is one more skill, at a high cost, so the plan has it
  only when nothing the officer can already do will get there.

## What it cannot do yet

- It takes its goal as names from a list, not as a sentence.
- A lesson teaches a formula. It does not yet teach a skill of several steps
  or a piece of code.
- Four examples prove a formula on four examples. A wrong formula that fits
  all four would be kept.
- The person who writes the examples has to be right. The teacher never marks
  its own work.

`benchmarks/officer/run.py` is its exam. Results are in
`benchmarks/officer/README.md`.
