# A whole app from one brief

    kosika app-from-brief plan BRIEF.txt      what would be built, wish by wish
    kosika app-from-brief build BRIEF.txt     build it and check it
    kosika app-from-brief replay RUN          build it again from its record, with no model

In Kosi's window, ask for it: "make me an app that ...". Kosi shows the plan and
asks once. The result is `app.html`: one page that needs no internet and keeps
what you type on your own device.

It needs a model in Ollama (`ollama pull qwen3:4b-instruct`), Edge or Chrome for
the checks, and the Go engine.

## Who does what

1. **The brief is read** (`kosika/app_reader.py`). Code cuts it into wishes. A
   small model says what the app keeps and which part answers each wish. It can
   only answer with things that can be built. Code then removes what the wish
   does not say, because a small model fills in every blank.
2. **Nexus writes the rules** (`kosika/app_nexus.py`), such as a grade from a
   score. Its function must agree with examples worked out in a separate
   question. That is good evidence and no proof, since one model did both.
3. **Kosika writes the app** (`kosika/app_assets/app_builder.kos`) with its own
   tests, which must pass in both engines.
4. **A checker uses it** (`kosika/app_check.py`). It shares no code with the
   builder. It types things in, does its own sums, and compares them with what
   the page shows: every list, figure and bar, after closing the page, on the
   next day, and on a phone's width.
5. A part that fails is taken out, and everything is checked again. The record
   keeps both attempts.

## What the checks prove, and what they do not

They prove that the app does what the *plan* says. Whether the plan is what the
person meant is not proved. In the first round of unseen briefs, 10 of 29 asks
called built had been misread (`benchmarks/app_briefs/README.md`). That is why
the plan goes through the person's own words, wish by wish, and says how each
will be met. Read it before saying yes.

## What it can build

Things with words, numbers, days, choices, ticks and links between them; lists,
figures, goals, charts by day, week, month or by another thing, days in a row,
missed days, a daily plan until a due day, a timer, cards, a random pick, and
rules.

It cannot send alerts while it is closed, use the internet, photos, sound or
maps, share between people, or give advice. Games are not built this way yet.
