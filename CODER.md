# The Kosika coder: how it is built and what it can do

Written 13 October 2026. Everything here was measured or read from the
code on that day; where something is not known, it says so.

## In one paragraph

The coder is a Kosika program of about four thousand lines
(`examples/agents/coder/main.kos`), most of them its own tests. You give it
one small task in a Python project. It finds out what to change, checks its
own plan before you see
it, shows you every file it will write as one list, writes only after you
say yes, runs the project's tests, and tells you what really happened. It
gets its intelligence from a model. Its reliability comes from everything
around the model, and that part is written in Kosika.

## How one task goes

1. **You ask.** "add a function subtract(a, b) to calc.py, with a test".
2. **It asks a stronger helper first, if you allowed one.** An outside
   agent such as devin or omp does the task in a *copy* of your project.
   It can only edit files there. What it changed comes back as a list.
3. **The plan is checked, in Kosika.** A function called `plan_check`
   reads every file the plan would write, beside the file as it is now.
4. **If something is wrong, it goes back.** The helper is asked once more
   and told exactly what was wrong. If that fails too, or no helper is
   allowed, the coder does the task itself with the local model. Its own
   plan is checked the same way and may go back twice.
5. **You see one list and say Allow or No.** Nothing in your real folder
   has changed up to this point.
6. **The files are written and the tests are run.** Running the tests is a
   second question, because it starts a program.
7. **It reports.** What was written is taken from Kosika's own record of
   what happened, never from what the model says it did.
8. **You land it, if it is worth keeping.** Say `land` and the coder runs
   the tests for the files that changed, then puts the change on a branch
   of its own and commits it there.

Say `fix` after a failing run and it tries again, shown what the tests
printed. Say `test` to only run the tests. Say `land` to commit the
change (below).

## What makes it trustworthy

These are the parts that do not depend on how clever the model is.

**It cannot change anything without you.** Writing files and starting
programs are tools marked `access: execute`. The language itself refuses
to run them without a recorded approval for exactly that action.

**It cannot claim work it did not do.** Its answer has a field `did`. The
model leaves it empty and Kosika fills it in from the changes that really
ran. A model that says "I created greet.py" without writing it is reported
as "No file was written."

**Its plan is checked before you are asked.** The checks, and where each
one lives:

| What is caught | Written in |
|---|---|
| A function the file has now and the plan drops | Kosika, in the coder |
| Tests put in the source file, not a test file | Kosika, in the coder |
| A task that asks for a test and writes none | Kosika, in the coder |
| The new text is not valid Python | the engine |
| A name used but never defined or imported | the engine |
| An import of something the other file does not have | the engine |
| An empty file, a file written twice, a file that only repeats the request | the engine |

The first three only read lines of text, so they are in Kosika and you can
change them. The next three need a Python parser, so they are in the
engine.

**A wrong plan that survives is shown with its faults.** If the model
still gets it wrong after being told, the plan reaches you carrying plain
warnings, such as "calc.py: it no longer has add and double, which the
file has now".

**An outside agent never touches your folder.** It works in a copy, it is
shown only folders inside the one root you named (`Aryan_Private`), and
its work passes the same check and the same Allow or No as the coder's
own.

## What it measured

Six small tasks in a scratch Python project, each run for real with its
tests. A task counts only if the tests pass, the change is there, and
everything the project had before is still there.

| Setup | Done right | Time for all six |
|---|---|---|
| Local model (qwen2.5:7b), no checks | 2 of 6 | 34 min |
| Local model, with the checks | 5 of 6 | 53 min |
| devin helping, with the checks | 6 of 6 | 12 min |

Two things in that table are worth saying out loud.

The checks, not a better model, took the local coder from 2 to 5. Its
typical mistake was to write a file again with only the new function in
it, then rewrite the tests to match. The tests passed and the project was
damaged. My first scoring missed this and reported 3 of 6; reading the
files showed the truth.

The outside agent is the big jump in speed: five of the six tasks took 25
to 48 seconds. The sixth showed a fault in my own check, which refused a
correct rename because the function's test had been renamed with it. The
coder fell back to the local model and still finished. The check was
fixed, and that task then took 30 seconds.

## How it was built, in the order it happened

1. **A plain version.** List the folder, read files, write files, run
   pytest. Two writing tools confused the model, so it became one.
2. **Plan first.** All changes are requested together and shown as one
   list. This is a feature of the language (`plans_first`), not of the
   coder.
3. **`did`.** After a run where the model claimed files it never wrote.
4. **Skills.** Short notes beside the program (`skills/python.md`,
   `skills/tests.md`) that are picked by the words of the task and added
   to what the model is told.
5. **Real measurement.** Six tasks, real files, real tests. This is where
   the weaknesses became visible.
6. **Checks in code.** First written in the Python engine.
7. **Checks in Kosika.** You asked why Python was doing what Kosika could.
   The language gained `check: NAME` on an agent, and `Text.lines()`, and
   three checks moved into the coder's own file.
8. **Outside agents.** The language gained a tool to ask one, and a way to
   write several files with one approval, so that the whole flow could be
   written in the coder's program.

## How intelligent is it, honestly

- **With an outside agent**, it is as able as that agent on small tasks,
  with Kosika's checks and your approval on top. This is the setup to use.
- **With the local 7b model alone**, it handles one small function at a
  time and needs its checks. It is slow, 4 to 13 minutes a task on this
  laptop, because the model writes every file out whole.
- **It does not understand a project.** It reads the files it thinks it
  needs. It has no map of the code and no memory beyond its last run.

### JavaScript and TypeScript

The same six-task measure, in JavaScript and TypeScript. Stricter than the
Python one: after each run a test file the coder never saw was added, and
Node ran every test. A task counts only if all of them pass and everything
the files had is still there.

| Setup | Done right | Time for all six |
|---|---|---|
| Local model (qwen2.5:7b) alone, with the checks | 1 of 6 | 50 min |
| omp helping, with the checks | 6 of 6 | 4 min |

The local model's five misses, read one by one: twice it answered as if
it had written files and had written none (Kosika's own record said so,
and the report said "No file was written"); once its TypeScript did not
run; once its fix passed its own test and failed on an edge the hidden
test tried; once it renamed a function in the test file but not in the
source, and its own tests still passed. The last two were reported to the
person as passing. A second agent reading the change is what catches
that kind, and there was none in the "alone" runs.

## Landing a change in git

Say `land` (or `commit`) when the work is done. In the coder's words:

```
$ kosika run main.kos --input land.json --allow-folder PROJECT --allow-shell --memory FOLDER --approve
Landed on branch kosika/add-is-even-to as 57f5d86, in /home/you/PROJECT.
The tests pass.
Files:
changed calc.py
new test_calc.py
Nothing was pushed.
```

What is fixed, and what the model does not get to decide:

- **The tests come first, for the files that changed.** The coder already
  knows how to narrow a run from a list of files, so it runs only the tests
  that have to do with them. A failing test means no branch and no commit.
- **The branch is its own.** `kosika/<the task in five words>` is made from
  the branch you are on, and that branch is never committed to. A name
  already taken is not overwritten: one more name is tried, and then the
  coder says it could not be done and changes nothing.
- **The message is built from facts.** The task in one line, then the files
  git listed, in words (`new`, `changed`, `deleted`, `renamed`). No model
  writes any part of it.
- **Nothing is pushed.** The commit is on this computer. `git switch -`
  goes back to where you were; `git push -u origin <branch>` shares it.

Landing needs `git` allowed (`--allow-shell`) and the folder granted. In a
session (`--in-session`) git runs inside the copy, so the commit goes with
the copy when the session is thrown away; land in the real folder.

## What it cannot do yet

- **Large files or many files.** It replaces whole files, and an outside
  agent's change is refused above 40 files.
- **Languages beyond four.** Python (pytest), Kosika (its own tests),
  JavaScript and TypeScript (Node's own test runner, nothing installed).
  A JavaScript project that tests with a library and a build step is not
  served. Nothing checks HTML or CSS beyond a skill's rules.
- **Choose tests by meaning.** It runs the tests named after the files it
  changed, and all of them if it finds none. A change that breaks a test
  named after something else is not seen until all are run.
- **Work on your real projects, proven.** The table above is from a
  scratch project of two tiny files. One real job has been done since: on
  a copy of Kosika itself, devin's change was checked, written and tested
  in 97 seconds. One job is not yet a track record.
- **Review.** Nothing reads the change for sense, only for the faults the
  checks know. A second agent reviewing the first is planned.

## The terminal assistant: `kosika coder`

The coder above is an agent inside a program. `kosika coder` is the same
work as a command you run in a terminal, the way a coding assistant is
usually met:

```text
kosika coder                            one line is one task, in this folder
kosika coder ../project --model qwen2.5-coder:7b
kosika coder -p "add a test for add"    one task, then exit
kosika coder . --read-only              read and explain; nothing to approve
```

It is built the same way the rest of the language is: the assistant is
a Kosika program (`kosika/coder_cli.py` holds its source), parsed and
checked before it runs, so its tools and its bounds are declared rather
than assumed. A session is granted tools the way a run is:

- `--read-only` declares only the four tools that look, and the
  instructions given to the model name only those. There is nothing to
  approve because nothing that writes is reachable.
- Otherwise the eight tools are granted and every action that changes
  something stops and asks, showing the exact tool and arguments (one
  action, or the whole plan the model asked for) and the folder it would
  happen in. `splice_body` and `splice_lines` replace a declaration body or
  an exact line span in a Kosika file; both are checked against the whole
  program before they write, and both are recorded as changes.
- A turn's writes share `.kosika/edit/journal.json`, written before the file
  changes and removed when the turn finishes. If the process stops after an
  approval, the next turn refuses to start until `kosika edit recover` puts
  every pending file back; `kosika edit --apply` uses the same journal.
- `--yes` answers every question without asking, for a script or a test
  with nobody watching. Without it, an unanswered question is a no.
- Every call is appended to `.kosika/coder/session.jsonl` -- the tool, the
  arguments, and whether it worked -- so what happened can be read without
trusting the model's account.
- A turn is reported from those calls, not from the model's words. A run
  that writes a file and then answers with nothing still reports the file
  (`the model gave no closing answer that could be read`); a run that
  called no tool at all, or whose every call failed, is reported as
  nothing done; and a write that leaves its file exactly as it was is
  reported as nothing changed. What the model says it did is never taken
  for a change.
- A turn that asks for the same failing call three times is stopped, with
  what it tried, instead of paying for the same error step after step.

Slash commands work without a model at all: `/files`, `/read`, `/brief`
(what the assistant would be shown for a task, and why), `/diff` and
`/gate` (compile, import, lint and test what changed). A task with no
`--model` says what is missing instead of failing obscurely.

It reads the folder through `kosika.coder_context`, the deterministic
index used since the earlier coder, so a task arrives with the files that
name it and lines the index chose, not with every file pasted in.

## How to use it

In Kosika Studio, open the coder, grant it a folder on the Permissions
page, allow starting programs, and give it a task.

From the Kosi pill: right-click, choose a folder for agents, then type
`ask the coder to add a function is_even to calc.py, with a test`.

Outside agents are on for you: devin and omp, inside `Aryan_Private` only.
`kosika outside` shows the setting and `kosika outside --off` turns it
off.
