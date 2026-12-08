"""Kosika scoreboard: 10 tasks of rising difficulty, hidden graders, several runs
per task, on a free local Ollama model. Standard library only. No keys, no cost.

What it measures, per task and model (each run is one fresh attempt):
  bare      task only, 1 try. No notes, no skeleton.
  +notes    AGENTS.md notes with the worked example, 1 try.
  +skeleton records, fn stub and workflow already written, model fills the fn, 1 try.
  +repair   same as +skeleton but the checker's error text is fed back, up to 4 tries.
            The +skeleton column is the FIRST try of that same run.
A run passes only if the file checks, the model's own test passes, and the hidden
tests (the model never sees them) pass.

Run from the kosika-lf folder, with trial-agents.md next to this file:
  py -3.12 scoreboard.py selftest              no model: checks tasks and graders
  py -3.12 scoreboard.py qwen2.5-coder:3b      full run (3 runs per task)
  py -3.12 scoreboard.py qwen2.5-coder:3b --quick     1 run, tasks 1 to 5
  py -3.12 scoreboard.py classes [--label NAME]   group saved failures by kind, say which have no fix text
  py -3.12 scoreboard.py lessons [--label NAME] [--brain FOLDER]
                                               from failures on the TRAINING tasks 1 to 10 only: kinds with
                                               no fix text that hit 2 or more tasks go to
                                               scoreboard-library/lessons.json and into the Kosika Brain
                                               (memory folder, default scoreboard-library/brain)
  py -3.12 scoreboard.py MODEL --lessons       put those lessons in the prompt as short warnings
                                               (every mode but bare); compare with a run without it
  py -3.12 scoreboard.py selftest --set heldout   same for the held-out tasks 11 to 20
  py -3.12 scoreboard.py MODEL --set heldout --label held1   run the held-out tasks (never tune hints on them)
  py -3.12 scoreboard.py selftest --set fresh     the fresh tasks 21 to 30 (written Dec 8, never tuned on)
  py -3.12 scoreboard.py debug                 why does a run fail: Ollama, timings, real errors
  py -3.12 scoreboard.py table                 rebuild the table from saved results
  py -3.12 scoreboard.py library build         save the reference of tasks 1 to 10 into scoreboard-library
  py -3.12 scoreboard.py library check         every library program must check and pass its own test
  py -3.12 scoreboard.py library show TASKNUM  print which examples a task would be given
  py -3.12 scoreboard.py MODEL --grow          save every program that passes into scoreboard-library/grown
                                               (with its task); later runs of OTHER sets may be shown it
  py -3.12 scoreboard.py MODEL --library       also run +library (notes plus the 3 closest working
                                               programs, 1 try) and +libfix (that plus skeleton and repair)
Options: --runs N  --tasks 1-5  --label NAME (default: today's date)
Results append to scoreboard-results.jsonl; the table goes to scoreboard-table.txt.
A rerun with the same label skips runs already saved, so Ctrl-C and resume are safe.
"""
import datetime, io, json, os, shutil, subprocess, sys, tempfile, time, traceback, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
ROOT_KOSIKA = ROOT if os.path.exists(os.path.join(ROOT, "kosika")) else os.getcwd()
RESULTS = os.path.join(ROOT, "scoreboard-results.jsonl")
TABLE = os.path.join(ROOT, "scoreboard-table.txt")
TEMPS = [0.6, 0.8, 0.9, 1.0]
TRIES = 4
MODES = ["bare", "notes", "skeleton", "repair"]
LIB_MODES = ["library", "libskel", "libfix"]
LIBRARY = os.path.join(ROOT, "scoreboard-library")
EXAMPLES = 3


def read_here(name):
    for candidate in (name, name + ".txt"):
        path = os.path.join(ROOT, candidate)
        if os.path.exists(path):
            return open(path, encoding="utf-8").read()
    sys.exit("missing file " + name + " (or " + name + ".txt) next to this script")


# (name, workflow, fn, param, in_type, out_type, records, stub, body, description, cases)
# cases: (input literal, output field, expected literal)
def T(name, wf, fn, param, rin, rout, records, stub, body, desc, cases):
    return dict(name=name, wf=wf, fn=fn, param=param, rin=rin, rout=rout, records=records,
                stub=stub, body=body, desc=desc, cases=cases)


PAIR = "record Pair { a: Number b: Number }\n"
TASKS = [
    T("add", "sum", "add", "p", "Pair", "Total", PAIR + "record Total { n: Number }\n", "{n: 0}",
      "  return {n: p.a + p.b}",
      "a workflow named sum that takes a record Pair with Number fields a and b and returns a record Total with Number field n equal to a plus b.",
      [("{a: 2, b: 3}", "n", "5"), ("{a: -4, b: 1}", "n", "-3")]),
    T("shout", "call_out", "shout", "x", "Name", "Line", "record Name { text: Text }\nrecord Line { text: Text }\n", '{text: ""}',
      '  return {text: f"HEY {x.text}!"}',
      "a workflow named call_out that takes a record Name with Text field text and returns a record Line with Text field text that is the word HEY, then one space, then the name, then an exclamation mark. There is no comma. Example: Ada gives HEY Ada! and Bo gives HEY Bo!",
      [('{text: "Ada"}', "text", '"HEY Ada!"'), ('{text: "Bo"}', "text", '"HEY Bo!"')]),
    T("larger", "biggest", "larger", "p", "Pair", "Big", PAIR + "record Big { n: Number }\n", "{n: 0}",
      "  let m = if p.a > p.b { p.a } else { p.b }\n  return {n: m}",
      "a workflow named biggest that takes a record Pair with Number fields a and b and returns a record Big with Number field n equal to the larger of a and b.",
      [("{a: 2, b: 9}", "n", "9"), ("{a: 7, b: 1}", "n", "7"), ("{a: -3, b: -8}", "n", "-3")]),
    T("clamp", "clamp_it", "clamp", "c", "Limits", "Clamped",
      "record Limits { value: Number low: Number high: Number }\nrecord Clamped { n: Number }\n", "{n: 0}",
      "  let a = if c.value < c.low { c.low } else { c.value }\n  let b = if a > c.high { c.high } else { a }\n  return {n: b}",
      "a workflow named clamp_it that takes a record Limits with Number fields value, low and high and returns a record Clamped with Number field n: the value, but never below low and never above high.",
      [("{value: 5, low: 0, high: 10}", "n", "5"), ("{value: -3, low: 0, high: 10}", "n", "0"), ("{value: 42, low: 0, high: 10}", "n", "10")]),
    T("grade", "judge", "grade", "s", "Score", "Verdict", "record Score { points: Number }\nrecord Verdict { text: Text }\n", '{text: ""}',
      '  let t = if s.points >= 50 { "pass" } else { "fail" }\n  return {text: t}',
      'a workflow named judge that takes a record Score with Number field points and returns a record Verdict with Text field text that is "pass" when points is 50 or more, otherwise "fail".',
      [("{points: 50}", "text", '"pass"'), ("{points: 49}", "text", '"fail"'), ("{points: 90}", "text", '"pass"')]),
    T("bill", "make_bill", "bill", "o", "Order", "Bill", "record Order { price: Number quantity: Number }\nrecord Bill { total: Number }\n", "{total: 0}",
      "  let t = o.price * o.quantity\n  let d = if o.quantity >= 10 { t - t / 10 } else { t }\n  return {total: d}",
      "a workflow named make_bill that takes a record Order with Number fields price and quantity and returns a record Bill with Number field total: price times quantity, with 10 percent off when quantity is 10 or more.",
      [("{price: 10, quantity: 10}", "total", "90"), ("{price: 5, quantity: 2}", "total", "10"), ("{price: 50, quantity: 10}", "total", "450")]),
    T("add_all", "total_of", "add_all", "b", "Box", "Sum", "record Box { values: Number[] }\nrecord Sum { n: Number }\n", "{n: 0}",
      "  var s = 0\n  for v in b.values {\n    s = s + v\n  }\n  return {n: s}",
      "a workflow named total_of that takes a record Box with a list field values (Number[]) and returns a record Sum with Number field n equal to the sum of all the values. An empty list gives 0.",
      [("{values: [1, 2, 3]}", "n", "6"), ("{values: []}", "n", "0"), ("{values: [10, -4]}", "n", "6")]),
    T("top", "highest", "top", "b", "Box", "Best", "record Box { values: Number[] }\nrecord Best { n: Number }\n", "{n: 0}",
      "  var best = b.values[0]\n  for v in b.values {\n    if v > best { best = v }\n  }\n  return {n: best}",
      "a workflow named highest that takes a record Box with a list field values (Number[], never empty) and returns a record Best with Number field n equal to the largest value.",
      [("{values: [3, 9, 2]}", "n", "9"), ("{values: [-5, -2, -8]}", "n", "-2"), ("{values: [7]}", "n", "7")]),
    T("evens", "count_evens", "evens", "b", "Box", "Count", "record Box { values: Number[] }\nrecord Count { n: Number }\n", "{n: 0}",
      "  var c = 0\n  for v in b.values {\n    if v % 2 == 0 { c = c + 1 }\n  }\n  return {n: c}",
      "a workflow named count_evens that takes a record Box with a list field values (Number[]) and returns a record Count with Number field n: how many of the values are even.",
      [("{values: [1, 2, 3, 4]}", "n", "2"), ("{values: []}", "n", "0"), ("{values: [2, 4, 6]}", "n", "3"), ("{values: [7]}", "n", "0")]),
    T("fizz", "fizz_word", "fizz", "x", "Num", "Word", "record Num { n: Number }\nrecord Word { text: Text }\n", '{text: ""}',
      '  let r = if x.n % 15 == 0 { "FizzBuzz" } else { if x.n % 3 == 0 { "Fizz" } else { if x.n % 5 == 0 { "Buzz" } else { f"{x.n}" } } }\n  return {text: r}',
      'a workflow named fizz_word that takes a record Num with Number field n and returns a record Word with Text field text: "FizzBuzz" when n divides by 15, else "Fizz" when it divides by 3, else "Buzz" when it divides by 5, else the number itself as text (7 gives "7").',
      [("{n: 7}", "text", '"7"'), ("{n: 9}", "text", '"Fizz"'), ("{n: 10}", "text", '"Buzz"'), ("{n: 30}", "text", '"FizzBuzz"')]),
]

TRAINING = list(TASKS)  # tasks 1 to 10: the only tasks the example library is built from


# Held-out set (tasks 11 to 20). Written AFTER the first full run, from different
# wording and different logic than tasks 1 to 10, and never used to design hints.
TRIO = "record Trio { a: Number b: Number c: Number }\n"
HELDOUT = [
    T("half", "halve", "half", "q", "Amount", "Share", "record Amount { n: Number }\nrecord Share { n: Number }\n", "{n: 0}",
      "  return {n: q.n / 2}",
      "a workflow named halve that takes a record Amount with Number field n and returns a record Share with Number field n that is n divided by 2.",
      [("{n: 10}", "n", "5"), ("{n: 7}", "n", "3.5"), ("{n: 0}", "n", "0")]),
    T("triple", "triple_less", "triple", "q", "Amount", "Result", "record Amount { n: Number }\nrecord Result { n: Number }\n", "{n: 0}",
      "  return {n: q.n * 3 - 1}",
      "a workflow named triple_less that takes a record Amount with Number field n and returns a record Result with Number field n: three times n, minus 1.",
      [("{n: 4}", "n", "11"), ("{n: 0}", "n", "-1"), ("{n: -2}", "n", "-7")]),
    T("sign", "sign_word", "sign", "q", "Amount", "Label", "record Amount { n: Number }\nrecord Label { text: Text }\n", '{text: ""}',
      '  let w = if q.n < 0 { "negative" } else if q.n == 0 { "zero" } else { "positive" }\n  return {text: w}',
      'a workflow named sign_word that takes a record Amount with Number field n and returns a record Label with Text field text: "negative" when n is below 0, "zero" when n is exactly 0, otherwise "positive".',
      [("{n: -5}", "text", '"negative"'), ("{n: 0}", "text", '"zero"'), ("{n: 8}", "text", '"positive"')]),
    T("smallest3", "least_of_three", "smallest3", "q", "Trio", "Small", TRIO + "record Small { n: Number }\n", "{n: 0}",
      "  var m = q.a\n  if q.b < m { m = q.b }\n  if q.c < m { m = q.c }\n  return {n: m}",
      "a workflow named least_of_three that takes a record Trio with Number fields a, b and c and returns a record Small with Number field n: the smallest of the three.",
      [("{a: 5, b: 2, c: 9}", "n", "2"), ("{a: 1, b: 4, c: 3}", "n", "1"), ("{a: 8, b: 6, c: 2}", "n", "2"), ("{a: -1, b: -1, c: 0}", "n", "-1")]),
    T("area", "area_of", "area", "q", "Rect", "Area", "record Rect { w: Number h: Number }\nrecord Area { n: Number }\n", "{n: 0}",
      "  let a = if q.w <= 0 or q.h <= 0 { 0 } else { q.w * q.h }\n  return {n: a}",
      "a workflow named area_of that takes a record Rect with Number fields w and h and returns a record Area with Number field n: w times h, except that it is 0 when w or h is zero or negative.",
      [("{w: 3, h: 4}", "n", "12"), ("{w: 0, h: 5}", "n", "0"), ("{w: -2, h: 6}", "n", "0"), ("{w: 2, h: 2}", "n", "4")]),
    T("count_over", "how_many_over", "count_over", "q", "Bag", "Tally", "record Bag { values: Number[] limit: Number }\nrecord Tally { n: Number }\n", "{n: 0}",
      "  var c = 0\n  for v in q.values {\n    if v > q.limit { c = c + 1 }\n  }\n  return {n: c}",
      "a workflow named how_many_over that takes a record Bag with a list field values (Number[]) and a Number field limit, and returns a record Tally with Number field n: how many values are strictly greater than limit.",
      [("{values: [1, 5, 9], limit: 4}", "n", "2"), ("{values: [], limit: 0}", "n", "0"), ("{values: [3, 3], limit: 3}", "n", "0"), ("{values: [10, 20, 30], limit: 5}", "n", "3")]),
    T("product", "multiply_all", "product", "q", "Bag", "Prod", "record Bag { values: Number[] }\nrecord Prod { n: Number }\n", "{n: 0}",
      "  var p = 1\n  for v in q.values {\n    p = p * v\n  }\n  return {n: p}",
      "a workflow named multiply_all that takes a record Bag with a list field values (Number[]) and returns a record Prod with Number field n: all the values multiplied together. An empty list gives 1.",
      [("{values: [2, 3, 4]}", "n", "24"), ("{values: []}", "n", "1"), ("{values: [5, 0, 7]}", "n", "0"), ("{values: [-2, 3]}", "n", "-6")]),
    T("lowest", "smallest_value", "lowest", "q", "Bag", "Low", "record Bag { values: Number[] }\nrecord Low { n: Number }\n", "{n: 0}",
      "  var low = q.values[0]\n  for v in q.values {\n    if v < low { low = v }\n  }\n  return {n: low}",
      "a workflow named smallest_value that takes a record Bag with a list field values (Number[], never empty) and returns a record Low with Number field n: the smallest value in the list.",
      [("{values: [4, 1, 8]}", "n", "1"), ("{values: [-3, -9, 0]}", "n", "-9"), ("{values: [6]}", "n", "6")]),
    T("welcome", "welcome_line", "welcome", "q", "Guest", "Note", "record Guest { text: Text }\nrecord Note { text: Text }\n", '{text: ""}',
      '  return {text: f"Hello, {q.text}. Welcome."}',
      "a workflow named welcome_line that takes a record Guest with Text field text and returns a record Note with Text field text: the word Hello, then a comma, then a space, then the guest name, then a full stop, then a space, then the word Welcome, then a full stop. Example: Eve gives Hello, Eve. Welcome.",
      [('{text: "Eve"}', "text", '"Hello, Eve. Welcome."'), ('{text: "Max"}', "text", '"Hello, Max. Welcome."')]),
    T("tag", "price_tag", "tag", "q", "Item", "Tag", "record Item { name: Text price: Number }\nrecord Tag { text: Text }\n", '{text: ""}',
      '  return {text: f"{q.name}: {q.price}"}',
      "a workflow named price_tag that takes a record Item with Text field name and Number field price and returns a record Tag with Text field text: the name, then a colon, then a space, then the price as text. Example: Pen with price 3 gives Pen: 3",
      [('{name: "Pen", price: 3}', "text", '"Pen: 3"'), ('{name: "Cup", price: 12}', "text", '"Cup: 12"')]),
]


# ---------------------------------------------------------------------------
# Example library: working Kosika programs, each with the task it solves.
# Before the model writes, it is shown the EXAMPLES programs whose task text is
# closest to its own (plain word overlap, no model, no network). A program goes
# into the library only after it checks and passes its own test. A task never
# sees its own program: the example with the same name is left out.

STOP = set("a an and the of to is it its that this with by in on for or as be at from then than "
           "when else each all one two three named workflow takes takes record returns return field "
           "fields number text list numbers values value equal gives give".split())


# Plain programming ideas, so "smallest" finds a "larger" program and "how many"
# finds a counting one. Each word also stands for its idea.
IDEAS = {
    "pick": "larger largest biggest bigger highest smaller smallest least lowest max min maximum minimum top".split(),
    "sum": "sum total add plus added adding".split(),
    "count": "count many counting tally".split(),
    "times": "times multiplied multiply product".split(),
    "choose": "when otherwise else below above exactly less greater".split(),
    "words": "word text name line hello quote colon comma space".split(),
}


def words(text):
    import re
    found = {w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP and len(w) > 1}
    for idea, members in IDEAS.items():
        if found & set(members):
            found.add("idea:" + idea)
    low = text.lower()
    if "number[]" in low or "list" in low:
        found.add("shape:list")
    if "text field" in low:
        found.add("shape:text")
    return found


GROWN = os.path.join(LIBRARY, "grown")
CURRENT_SET = "main"


def library_items(include_set=None):
    """(name, task text, program) for every .kos file in scoreboard-library and
    scoreboard-library/grown. A grown program is never shown while its own task
    set is being measured, so a set is never helped by its own earlier answers."""
    skip_set = CURRENT_SET if include_set is None else None
    items = []
    for folder in (LIBRARY, GROWN):
        if not os.path.isdir(folder):
            continue
        for f in sorted(os.listdir(folder)):
            if not f.endswith(".kos"):
                continue
            src = open(os.path.join(folder, f), encoding="utf-8").read()
            first, _, rest = src.partition("\n")
            if not first.startswith("// task: "):
                continue
            if folder == GROWN:
                second, _, rest = rest.partition("\n")
                if not second.startswith("// set: "):
                    continue
                if second[len("// set: "):].split(",")[0].strip() == skip_set:
                    continue
            items.append((f[:-4], first[len("// task: "):].strip(), rest))
    return items


def grow(t, mode, model, label, src):
    """Keep a program that passed its hidden tests, with the task it solved.
    Same program twice is kept once. The hidden tests are never saved."""
    import hashlib
    os.makedirs(GROWN, exist_ok=True)
    digest = hashlib.sha256(src.encode("utf-8")).hexdigest()[:10]
    name = "%s-%s-%s" % (CURRENT_SET, t["name"], digest)
    path = os.path.join(GROWN, name + ".kos")
    if os.path.exists(path):
        return False
    open(path, "w", encoding="utf-8").write(
        "// task: %s\n// set: %s, task %s, model %s, mode %s, label %s\n%s" % (t["desc"], CURRENT_SET, t["name"], model, mode, label, src))
    episode = {"when": datetime.datetime.now().isoformat(timespec="seconds"), "set": CURRENT_SET, "task": t["name"],
               "model": model, "mode": mode, "label": label, "passed": True, "program": name + ".kos"}
    open(os.path.join(GROWN, "episodes.jsonl"), "a", encoding="utf-8").write(json.dumps(episode) + "\n")
    return True


def nearest(desc, exclude="", k=EXAMPLES, items=None):
    """The k library programs whose task shares the most words with desc."""
    want = words(desc)
    scored = []
    for name, task, src in (library_items() if items is None else items):
        if name == exclude or name.endswith("-" + exclude) or ("-" + exclude + "-") in name:
            continue
        have = words(task)
        score = len(want & have) / max(1, len(want | have))
        scored.append((-score, name, task, src))
    scored.sort()
    return [(n, t, s) for _, n, t, s in scored[:k]]


def examples_block(desc, exclude=""):
    picks = nearest(desc, exclude)
    if not picks:
        return ""
    parts = ["Working Kosika programs for similar tasks. They all check and pass their tests. Copy their form, not their names:\n"]
    for name, task, src in picks:
        parts.append("Task: %s\n```\n%s```\n" % (task, src.strip() + "\n"))
    return "\n".join(parts) + "\n"


def library_save(name, task, src):
    os.makedirs(LIBRARY, exist_ok=True)
    open(os.path.join(LIBRARY, name + ".kos"), "w", encoding="utf-8").write("// task: " + task + "\n" + src)


def library_ok(src):
    """A library program must check and pass its own tests."""
    folder = tempfile.mkdtemp(prefix="kosika-lib-")
    try:
        open(os.path.join(folder, "main.kos"), "w", encoding="utf-8").write(src)
        rc, out = kosika(folder, "check", "main.kos")
        if rc == 0:
            rc, out = kosika(folder, "test", "main.kos")
        return rc == 0, out
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def library_command(rest):
    what = rest[1] if len(rest) > 1 else ""
    if what == "build":
        # Only the training tasks 1 to 10. Never the held-out or fresh tasks.
        for t in TRAINING:
            ok, out = library_ok(reference(t))
            if ok:
                library_save(t["name"], t["desc"], reference(t))
            print("%-9s %s" % (t["name"], "saved" if ok else "NOT saved: " + " | ".join(failing_lines(out)[:2])[:200]))
        return 0
    if what == "check":
        bad = 0
        items = library_items(include_set="all")
        for name, task, src in items:
            ok, out = library_ok(src)
            bad += not ok
            print("%-12s %s" % (name, "ok" if ok else "FAILS: " + " | ".join(failing_lines(out)[:2])[:200]))
        print("LIBRARY: %d of %d programs ok" % (len(items) - bad, len(items)))
        return 1 if bad else 0
    if what == "show":
        t = TASKS[int(rest[2]) - 1]
        for name, task, _ in nearest(t["desc"], t["name"]):
            print("%-12s %s" % (name, task[:100]))
        return 0
    sys.exit("library build | library check | library show TASKNUM")


# Fresh set (tasks 21 to 30). Written on Dec 8 by Claude, after held2 and after
# the example library, without looking at any model failure. No hint and no
# library program was made from them. They are the fair test for the library.
FRESH = [
    T("average", "mean_of_two", "average", "q", "Pair", "Mean", PAIR + "record Mean { n: Number }\n", "{n: 0}",
      "  return {n: (q.a + q.b) / 2}",
      "a workflow named mean_of_two that takes a record Pair with Number fields a and b and returns a record Mean with Number field n: the average of a and b.",
      [("{a: 4, b: 8}", "n", "6"), ("{a: 1, b: 2}", "n", "1.5"), ("{a: -6, b: 2}", "n", "-2")]),
    T("gap", "distance", "gap", "q", "Pair", "Gap", PAIR + "record Gap { n: Number }\n", "{n: 0}",
      "  return {n: (q.a - q.b).abs()}",
      "a workflow named distance that takes a record Pair with Number fields a and b and returns a record Gap with Number field n: how far apart a and b are, never negative.",
      [("{a: 3, b: 10}", "n", "7"), ("{a: 10, b: 3}", "n", "7"), ("{a: -2, b: -2}", "n", "0")]),
    T("parity", "odd_or_even", "parity", "q", "Whole", "Kind", "record Whole { n: Number }\nrecord Kind { text: Text }\n", '{text: ""}',
      '  let w = if q.n % 2 == 0 { "even" } else { "odd" }\n  return {text: w}',
      'a workflow named odd_or_even that takes a record Whole with Number field n (a whole number) and returns a record Kind with Text field text: "even" or "odd".',
      [("{n: 4}", "text", '"even"'), ("{n: 7}", "text", '"odd"'), ("{n: 0}", "text", '"even"')]),
    T("spread", "spread_of", "spread", "q", "Bag", "Spread", "record Bag { values: Number[] }\nrecord Spread { n: Number }\n", "{n: 0}",
      "  var hi = q.values[0]\n  var lo = q.values[0]\n  for v in q.values {\n    if v > hi { hi = v }\n    if v < lo { lo = v }\n  }\n  return {n: hi - lo}",
      "a workflow named spread_of that takes a record Bag with a list field values (Number[], never empty) and returns a record Spread with Number field n: the largest value minus the smallest value.",
      [("{values: [3, 9, 1]}", "n", "8"), ("{values: [5]}", "n", "0"), ("{values: [-4, 6]}", "n", "10")]),
    T("matches", "count_target", "matches", "q", "Search", "Hits", "record Search { values: Number[] target: Number }\nrecord Hits { n: Number }\n", "{n: 0}",
      "  var c = 0\n  for v in q.values {\n    if v == q.target { c = c + 1 }\n  }\n  return {n: c}",
      "a workflow named count_target that takes a record Search with a list field values (Number[]) and a Number field target, and returns a record Hits with Number field n: how many values are equal to target.",
      [("{values: [1, 2, 1, 1], target: 1}", "n", "3"), ("{values: [], target: 5}", "n", "0"), ("{values: [4, 5], target: 6}", "n", "0")]),
    T("doubled", "double_each", "doubled", "q", "Bag", "List", "record Bag { values: Number[] }\nrecord List { items: Number[] }\n", "{items: []}",
      "  var out: Number[] = []\n  for v in q.values {\n    out = out.append(v * 2)\n  }\n  return {items: out}",
      "a workflow named double_each that takes a record Bag with a list field values (Number[]) and returns a record List with a list field items (Number[]): every value times 2, in the same order.",
      [("{values: [1, 2, 3]}", "items", "[2, 4, 6]"), ("{values: []}", "items", "[]"), ("{values: [-5]}", "items", "[-10]")]),
    T("inside", "in_range", "inside", "q", "Check", "Answer", "record Check { value: Number low: Number high: Number }\nrecord Answer { text: Text }\n", '{text: ""}',
      '  let w = if q.value >= q.low and q.value <= q.high { "inside" } else { "outside" }\n  return {text: w}',
      'a workflow named in_range that takes a record Check with Number fields value, low and high and returns a record Answer with Text field text: "inside" when value is between low and high (low and high count as inside), otherwise "outside".',
      [("{value: 5, low: 1, high: 9}", "text", '"inside"'), ("{value: 9, low: 1, high: 9}", "text", '"inside"'), ("{value: 0, low: 1, high: 9}", "text", '"outside"')]),
    T("loud", "loud_name", "loud", "q", "Person", "Banner", "record Person { name: Text }\nrecord Banner { text: Text }\n", '{text: ""}',
      '  return {text: q.name.upper()}',
      "a workflow named loud_name that takes a record Person with Text field name and returns a record Banner with Text field text: the name in capital letters. Example: Ada gives ADA.",
      [('{name: "Ada"}', "text", '"ADA"'), ('{name: "bo"}', "text", '"BO"')]),
    T("positive_sum", "sum_positive", "positive_sum", "q", "Bag", "Total", "record Bag { values: Number[] }\nrecord Total { n: Number }\n", "{n: 0}",
      "  var s = 0\n  for v in q.values {\n    if v > 0 { s = s + v }\n  }\n  return {n: s}",
      "a workflow named sum_positive that takes a record Bag with a list field values (Number[]) and returns a record Total with Number field n: the sum of only the values above 0. An empty list gives 0.",
      [("{values: [3, -2, 5]}", "n", "8"), ("{values: []}", "n", "0"), ("{values: [-1, -7]}", "n", "0")]),
    T("final", "last_value", "final", "q", "Bag", "Last", "record Bag { values: Number[] }\nrecord Last { n: Number }\n", "{n: 0}",
      "  return {n: q.values[q.values.length() - 1]}",
      "a workflow named last_value that takes a record Bag with a list field values (Number[], never empty) and returns a record Last with Number field n: the last value in the list.",
      [("{values: [4, 1, 8]}", "n", "8"), ("{values: [6]}", "n", "6"), ("{values: [0, -3]}", "n", "-3")]),
]


def skeleton(t):
    return (t["records"] + "fn %s(%s: %s) -> %s {\n  return %s\n}\nworkflow %s(%s: %s) -> %s {\n  r = %s(%s)\n}\n"
            % (t["fn"], t["param"], t["rin"], t["rout"], t["stub"], t["wf"], t["param"], t["rin"], t["rout"], t["fn"], t["param"]))


def reference(t):
    own = 'test "own" {\n  r = %s(%s)\n  expect r.%s == %s\n}\n' % ((t["wf"],) + t["cases"][0])
    return (t["records"] + "fn %s(%s: %s) -> %s {\n%s\n}\nworkflow %s(%s: %s) -> %s {\n  r = %s(%s)\n}\n"
            % (t["fn"], t["param"], t["rin"], t["rout"], t["body"], t["wf"], t["param"], t["rin"], t["rout"], t["fn"], t["param"])) + own


def grader(t):
    return "".join('test "hidden %d" {\n  r = %s(%s)\n  expect r.%s == %s\n}\n' % ((i + 1, t["wf"]) + c) for i, c in enumerate(t["cases"]))


SUFFIX_FILL = " The records, fn and workflow are already written. Change only the body of the fn so the task is done, then add one test of your own. Reply with the WHOLE new main.kos only, in one code block."
SUFFIX_FREE = " Write the whole program: records, a fn for the logic, the workflow, and one test of your own. Reply with the WHOLE main.kos only, in one code block."
BARE_SYSTEM = "You write programs in a new programming language called Kosika. A program is one file named main.kos."


def ask(model, messages, temp):
    if model == "fake-reference":
        text = messages[-1]["content"] if messages[-1]["role"] == "user" else ""
        for t in TASKS:
            if "Task: add a workflow named " + t["wf"] + " " in messages[1]["content"] if len(messages) > 1 else False:
                return "```\n" + reference(t) + "```"
        return "```\n\n```"
    body = {"model": model, "messages": messages, "stream": False, "options": {"temperature": temp}}
    req = urllib.request.Request("http://localhost:11434/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=1200))["message"]["content"]


def code_of(text):
    if "```" in text:
        block = text.split("```")[1]
        first = block.split("\n", 1)[0].strip()
        if first and " " not in first and not first.startswith(("record", "fn", "workflow", "test", "model", "import", "export", "//")) and "{" not in first:
            block = block.split("\n", 1)[1] if "\n" in block else ""
        return block.strip() + "\n"
    return text.strip() + "\n"


def failing_lines(out):
    keep = [l for l in out.splitlines() if l.startswith(("FAIL", "Check failed")) or l.startswith("      ")]
    return keep or out.splitlines()


def kosika(folder, *args):
    env = {**os.environ, "PYTHONPATH": ROOT_KOSIKA, "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, "-m", "kosika.cli", *args], cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=300)
    return p.returncode, (p.stdout + p.stderr).strip()


def strip_tests(src):
    """Remove the model's own top-level test blocks, so only the answer is graded."""
    out, depth, skipping = [], 0, False
    for line in src.splitlines():
        if not skipping and depth == 0 and line.startswith("test "):
            skipping = True
        if skipping:
            depth += line.count("{") - line.count("}")
            if depth <= 0:
                skipping, depth = False, 0
            continue
        out.append(line)
    return "\n".join(out) + "\n"


def judge_hidden_only(folder, src, hidden):
    """Lenient: ignore the model's own tests. Does the answer pass the hidden tests?"""
    path = os.path.join(folder, "main.kos")
    open(path, "w", encoding="utf-8").write(strip_tests(src) + "\n" + hidden)
    rc, _ = kosika(folder, "check", "main.kos")
    if rc != 0:
        return False
    rc, _ = kosika(folder, "test", "main.kos")
    return rc == 0


def judge(folder, src, hidden):
    path = os.path.join(folder, "main.kos")
    open(path, "w", encoding="utf-8").write(src)
    rc, out = kosika(folder, "check", "main.kos")
    stage = "check"
    if rc == 0:
        rc, out = kosika(folder, "test", "main.kos")
        stage = "own tests"
    if rc == 0:
        open(path, "a", encoding="utf-8").write("\n" + hidden)
        rc, out = kosika(folder, "test", "main.kos")
        stage = "hidden grader"
    return rc == 0, stage, out


def keep_failure(name, mode, n, src, stage, out):
    """Save the last failing file and the checker's words, so we can see what the model keeps writing."""
    folder = os.path.join(ROOT, "scoreboard-fails")
    os.makedirs(folder, exist_ok=True)
    text = "// %s, mode %s, try %d, failed at %s\n// %s\n" % (name, mode, n, stage, " | ".join(l.strip() for l in failing_lines(out)[:4])[:600])
    open(os.path.join(folder, "%s-%s.kos" % (name, mode)), "w", encoding="utf-8").write(text + src)


def error_line(stage, out):
    """The one line that says what went wrong, for grouping failures later."""
    lines = [l.strip() for l in failing_lines(out)] or [""]
    return ("%s: %s" % (stage, lines[0]))[:300]


GROW = None  # (model, label) when --grow is on


def one_run(model, t, mode, agents, errors=None):
    """mode: bare, notes, skeleton, library or libfix. Skeleton and libfix run up
    to TRIES with repair; library and libfix also show the closest examples."""
    folder = tempfile.mkdtemp(prefix="kosika-sb-")
    hidden = grader(t)
    task = "Task: add " + t["desc"]
    shown = examples_block(t["desc"], t["name"]) if mode in ("library", "libfix") else ""
    if mode != "bare":
        shown = lessons_block() + shown
    if mode == "bare":
        messages = [{"role": "system", "content": BARE_SYSTEM}, {"role": "user", "content": task + SUFFIX_FREE}]
    elif mode in ("notes", "library"):
        messages = [{"role": "system", "content": agents}, {"role": "user", "content": shown + task + SUFFIX_FREE}]
    elif mode == "libfix":
        messages = [{"role": "system", "content": agents},
                    {"role": "user", "content": shown + "Current main.kos:\n```\n" + skeleton(t) + "```\n" + task + SUFFIX_FILL}]
    else:
        messages = [{"role": "system", "content": agents},
                    {"role": "user", "content": shown + "Current main.kos:\n```\n" + skeleton(t) + "```\n" + task + SUFFIX_FILL}]
    tries = TRIES if mode in ("skeleton", "libfix") else 1
    first = None
    lenient = None
    notes = []
    try:
        for n in range(1, tries + 1):
            reply = ask(model, messages, TEMPS[min(n - 1, len(TEMPS) - 1)])
            ok, stage, out = judge(folder, code_of(reply), hidden)
            if not ok:
                keep_failure(t["name"], mode, n, code_of(reply), stage, out)
                if errors is not None:
                    errors.append(error_line(stage, out))
            if n == 1:
                first = ok
                lenient = True if ok else judge_hidden_only(folder, code_of(reply), hidden)
                if not ok:
                    notes.append("%s: %s | reply began: %s" % (stage, " | ".join(l.strip() for l in failing_lines(out)[:2])[:200], reply.strip()[:120].replace("\n", " ")))
            if ok:
                if GROW is not None:
                    grow(t, mode, GROW[0], GROW[1], code_of(reply))
                return first, True, n, notes, lenient
            messages += [{"role": "assistant", "content": reply},
                         {"role": "user", "content": "kosika said at the %s step:\n%s\nFix the cause. Reply with the whole main.kos again." % (stage, "\n".join(failing_lines(out))[:1200])}]
        return first, False, tries, notes, lenient
    except Exception as err:
        # A runner or Ollama problem is NOT a model failure: report it, do not score it.
        return None, None, 0, ["%s: %s | %s" % (type(err).__name__, str(err)[:300], " / ".join(traceback.format_exc().strip().splitlines()[-4:-1])[:400])], None
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def load():
    rows = []
    if os.path.exists(RESULTS):
        for line in open(RESULTS, encoding="utf-8"):
            if line.strip():
                rows.append(json.loads(line))
    return rows


def table(rows):
    groups = {}
    for r in rows:
        groups.setdefault((r["label"], r["model"]), []).append(r)
    out = []
    for (label, model), rs in sorted(groups.items()):
        out.append("%s  model %s" % (label, model))
        out.append("%-9s %-7s %-7s %-9s %-7s" % ("task", "bare", "+notes", "+skeleton", "+repair"))
        tot = {m: [0, 0] for m in MODES}
        seen = {r["task"] for r in rs}
        for t in [x for x in {y["name"]: y for y in TRAINING + HELDOUT + FRESH}.values() if x["name"] in seen]:
            cells = []
            for m in MODES:
                sel = [r for r in rs if r["task"] == t["name"]]
                if not sel:
                    cells.append("-")
                    continue
                key = {"bare": "bare", "notes": "notes", "skeleton": "skeleton", "repair": "repair"}[m]
                vals = [r[key] for r in sel if key in r]
                if not vals:
                    cells.append("-")
                    continue
                cells.append("%d/%d" % (sum(vals), len(vals)))
                tot[m][0] += sum(vals)
                tot[m][1] += len(vals)
            out.append("%-9s %-7s %-7s %-9s %-7s" % ((t["name"],) + tuple(cells)))
        out.append("%-9s %-7s %-7s %-9s %-7s" % (("TOTAL",) + tuple("%d/%d" % tuple(tot[m]) if tot[m][1] else "-" for m in MODES)))
        lenient = []
        for m in ("bare", "notes", "skeleton"):
            vals = [r[m + "_h"] for r in rs if m + "_h" in r]
            lenient.append("%s %d/%d" % (m, sum(vals), len(vals)) if vals else "%s -" % m)
        if any("library" in r for r in rs):
            lib = []
            for m in LIB_MODES:
                vals = [r[m] for r in rs if m in r]
                lib.append("%s %d/%d" % ("+" + m, sum(vals), len(vals)))
            vals = [r["library_h"] for r in rs if "library_h" in r]
            lib.append("library answer only %d/%d" % (sum(vals), len(vals)))
            out.append("With the example library: " + ", ".join(lib) + "  (compare +library with +notes, +libskel with +skeleton, +libfix with +repair)")
        out.append("First try, answer only (own test ignored): " + ", ".join(lenient))
        out.append("")
    return "\n".join(out)


def selftest():
    """No model. Each reference solution must pass its hidden tests, and each
    skeleton as written (stub fn) must FAIL them, or the task proves nothing."""
    bad = 0
    folder = tempfile.mkdtemp(prefix="kosika-sb-")
    for t in TASKS:
        ok, stage, out = judge(folder, reference(t), grader(t))
        stub_ok, _, _ = judge(folder, skeleton(t), grader(t))
        good = ok and not stub_ok
        bad += not good
        print("%-9s reference %s, stub %s -> %s" % (t["name"], "PASS" if ok else "FAIL at " + stage, "passes (BAD)" if stub_ok else "fails (good)", "ok" if good else "PROBLEM"))
        if not ok:
            print("   ", " | ".join(failing_lines(out)[:2])[:200])
    shutil.rmtree(folder, ignore_errors=True)
    print("SELFTEST: %d of %d tasks ok" % (len(TASKS) - bad, len(TASKS)))
    return bad


def debug():
    """Find out why a run fails: is Ollama up, which models exist, does a tiny call
    work, and does kosika check run, with timings and the real error text."""
    print("python", sys.version.split()[0], "| script folder", ROOT, "| kosika folder", ROOT_KOSIKA)
    print("kosika package found:", os.path.exists(os.path.join(ROOT_KOSIKA, "kosika")), "| trial-agents.md found:", any(os.path.exists(os.path.join(ROOT, n)) for n in ("trial-agents.md", "trial-agents.md.txt")))
    model = sys.argv[2] if len(sys.argv) > 2 else "qwen2.5-coder:3b"
    try:
        names = [m["name"] for m in json.load(urllib.request.urlopen("http://localhost:11434/api/tags", timeout=20))["models"]]
        print("ollama up, models:", ", ".join(names))
    except Exception as err:
        print("OLLAMA NOT REACHABLE:", type(err).__name__, err)
        return
    t0 = time.time()
    try:
        reply = ask(model, [{"role": "user", "content": "Say OK."}], 0.2)
        print("tiny call to %s: %.0fs, reply: %s" % (model, time.time() - t0, reply.strip()[:80]))
    except Exception as err:
        print("TINY CALL FAILED after %.0fs: %s: %s" % (time.time() - t0, type(err).__name__, err))
        return
    folder = tempfile.mkdtemp(prefix="kosika-sb-")
    t0 = time.time()
    try:
        ok, stage, out = judge(folder, reference(TASKS[0]), grader(TASKS[0]))
        print("kosika check+test on the add reference: %.0fs, %s at %s" % (time.time() - t0, "PASS" if ok else "FAIL", stage))
    except Exception as err:
        print("KOSIKA STEP FAILED after %.0fs: %s: %s" % (time.time() - t0, type(err).__name__, err))
    t0 = time.time()
    try:
        agents = read_here("trial-agents.md")
        r = one_run(model, TASKS[0], "skeleton", agents)
        print("one real skeleton run on add: %.0fs, result (first, eventual, tries, notes, hidden-only first): %s" % (time.time() - t0, r))
    except BaseException as err:
        print("REAL RUN FAILED:", type(err).__name__, err)
    shutil.rmtree(folder, ignore_errors=True)


HAS_FIX_TEXT = ("Kosika has no", "A fn must end with", "In a test, run the workflow", "To put a value inside text", "were never asked for", "delete that")


def normalise(message):
    """Make two messages of the same kind look the same: drop paths, quoted names, numbers."""
    import re
    m = re.sub(r"[A-Za-z]:\\[^ ]*main\.kos:?", "", message)
    m = re.sub(r"/[^ ]*main\.kos:?", "", m)  # the same on Linux and macOS
    sym = re.search(r"symbols (\[[^\]]*\])", m)
    m = re.sub(r"'[^']*'", "'_'", m)
    if sym:
        m = re.sub(r"symbols \[[^\]]*\]", "symbols " + sym.group(1), m)
    m = re.sub(r"\bline \d+(, column \d+)?", "line N", m)
    m = re.sub(r"\d+(:\d+)?", "N", m)
    return m.strip()[:140]


def classes(label=None):
    """Group every saved failure into kinds. Shows which kinds have no fix text yet and
    which tasks they hit. A kind is worth a general hint if it hits two or more tasks."""
    kinds = {}
    for r in load():
        if label and r["label"] != label:
            continue
        for mode, msgs in r.get("errors", {}).items():
            for msg in msgs:
                key = normalise(msg)
                k = kinds.setdefault(key, {"n": 0, "tasks": set(), "example": msg, "hint": any(h in msg for h in HAS_FIX_TEXT)})
                k["n"] += 1
                k["tasks"].add(r["task"])
    rows = sorted(kinds.items(), key=lambda kv: -kv[1]["n"])
    print("%-4s %-5s %-9s %s" % ("seen", "tasks", "fix text", "kind (names, numbers and paths blurred)"))
    for key, k in rows[:25]:
        print("%-4d %-5d %-9s %s" % (k["n"], len(k["tasks"]), "yes" if k["hint"] else "NO", key))
    print("\nKinds with NO fix text that hit 2 or more tasks are the ones to write a general hint for.")
    if not rows:
        print("(no saved errors yet: rows from before this version have none)")


LESSONS = os.path.join(ROOT, "scoreboard-library", "lessons.json")
LESSONS_SHOWN = 5   # at most this many warnings go in a prompt
LESSONS_ON = False


def plain(message):
    """The checker's words without the file path, so a warning reads as advice."""
    import re
    m = re.sub(r"[A-Za-z]:\\[^ ]*main\.kos:?", "", message)
    m = re.sub(r"/[^ ]*main\.kos:?", "", m)
    m = re.sub(r"^(\w[\w ]*: )\d+(:\d+)?: ", r"\1", m)  # "check: 4:3: x" -> "check: x"
    return " ".join(m.split())[:220]


def find_lessons(rows):
    """Kinds of failure, from the training tasks only, that have no fix text yet and hit
    two or more different tasks. Held-out and fresh tasks never feed a lesson."""
    training = {t["name"] for t in TRAINING}
    kinds = {}
    for r in rows:
        if r["task"] not in training:
            continue
        for mode, msgs in r.get("errors", {}).items():
            for msg in msgs:
                if any(h in msg for h in HAS_FIX_TEXT):
                    continue
                key = normalise(msg)
                k = kinds.setdefault(key, {"kind": key, "seen": 0, "tasks": set(), "example": msg})
                k["seen"] += 1
                k["tasks"].add(r["task"])
    out = [dict(k, tasks=sorted(k["tasks"])) for k in kinds.values() if len(k["tasks"]) >= 2]
    out.sort(key=lambda k: (-len(k["tasks"]), -k["seen"], k["kind"]))
    for k in out:
        k["warning"] = "Seen in %d tasks: %s" % (len(k["tasks"]), plain(k["example"]))
    return out


def lesson_note(k):
    """One lesson as a BrainNote (std/brain.kos), kept as a fact about Kosika mistakes."""
    return {"kind": "fact", "topic": "kosika mistake: " + k["kind"][:80], "words": "kosika mistake " + k["kind"],
            "text": k["warning"], "source": "scoreboard, training tasks " + ", ".join(k["tasks"]),
            "score": len(k["tasks"]), "times": k["seen"]}


def brain_keep(note, memory):
    """Keep one note in the Brain memory folder, through std/brain.kos brain_keep."""
    folder = tempfile.mkdtemp(prefix="kosika-lesson-")
    try:
        path = os.path.join(folder, "in.json")
        json.dump({"note": note}, open(path, "w", encoding="utf-8"))
        return kosika(folder, "run", os.path.join(ROOT_KOSIKA, "kosika", "std", "brain.kos"), "--workflow", "brain_keep",
                      "--input", path, "--memory", os.path.abspath(memory), "--json")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def lessons_command(label=None, brain=None):
    rows = [r for r in load() if not label or r["label"] == label]
    found = find_lessons(rows)
    os.makedirs(os.path.dirname(LESSONS), exist_ok=True)
    json.dump(found, open(LESSONS, "w", encoding="utf-8"), indent=1)
    if not found:
        print("no lesson: no kind without fix text hit 2 or more of the training tasks 1 to 10%s." % (" in label " + label if label else ""))
        print("(lessons only come from the main set; a --set heldout or fresh label gives none, on purpose)")
        return 0
    memory = brain or os.path.join(ROOT, "scoreboard-library", "brain")
    kept = 0
    for k in found:
        rc, out = brain_keep(lesson_note(k), memory)
        kept += rc == 0
        print("%-3d tasks  %s" % (len(k["tasks"]), k["warning"]))
        if rc != 0:
            print("    NOT kept in the Brain: " + out[-300:])
    print("\n%d lessons in %s; %d kept in the Brain at %s" % (len(found), LESSONS, kept, memory))
    return 0 if kept == len(found) else 1


def lessons_block():
    """The warnings a prompt carries with --lessons."""
    if not LESSONS_ON or not os.path.exists(LESSONS):
        return ""
    found = json.load(open(LESSONS, encoding="utf-8"))[:LESSONS_SHOWN]
    if not found:
        return ""
    return "Mistakes small models often make in Kosika. Do not make them:\n" + "".join("- %s\n" % k["warning"] for k in found) + "\n"


def parse_tasks(spec):
    if not spec:
        return list(range(len(TASKS)))
    a, _, b = spec.partition("-")
    return list(range(int(a) - 1, int(b or a)))


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    global TASKS
    opt = {"runs": 3, "tasks": "", "label": datetime.date.today().isoformat(), "set": "main", "brain": None}
    quick = "--quick" in args
    use_library = "--library" in args
    global GROW, CURRENT_SET, LESSONS_ON
    rest = []
    i = 0
    while i < len(args):
        if args[i] in ("--runs", "--tasks", "--label", "--set", "--brain"):
            opt[args[i][2:]] = args[i + 1]
            i += 2
        elif args[i] in ("--quick", "--library", "--grow", "--lessons"):
            i += 1
        else:
            rest.append(args[i])
            i += 1
    what = rest[0] if rest else ""
    if opt["set"] == "heldout":
        TASKS = HELDOUT
    elif opt["set"] == "fresh":
        TASKS = FRESH
    elif opt["set"] != "main":
        sys.exit("--set is main, heldout or fresh")
    CURRENT_SET = opt["set"]
    if what == "library":
        sys.exit(library_command(rest))
    if what == "table":
        text = table(load())
        open(TABLE, "w", encoding="utf-8").write(text)
        print(text)
        return
    if what == "classes":
        classes(opt["label"] if "--label" in args else None)
        return
    if what == "lessons":
        sys.exit(lessons_command(opt["label"] if "--label" in args else None, opt["brain"]))
    if what == "debug":
        debug()
        return
    if what == "selftest":
        sys.exit(1 if selftest() else 0)
    model = what
    runs = 1 if quick else int(opt["runs"])
    if "--grow" in args:
        GROW = (model, opt["label"])
    picks = parse_tasks("1-5" if quick and not opt["tasks"] else opt["tasks"])
    agents = read_here("trial-agents.md")
    LESSONS_ON = "--lessons" in args
    if LESSONS_ON and not lessons_block():
        sys.exit("no lessons yet: run  py -3.12 scoreboard.py lessons  first")
    if use_library and not library_items():
        sys.exit("the example library is empty: run  py -3.12 scoreboard.py library build  first")
    done = {(r["label"], r["model"], r["task"], r["run"]) for r in load()}
    print("model %s, label %s, %d tasks x %d runs. Slow on a laptop: a 7B can take an hour or more." % (model, opt["label"], len(picks), runs), flush=True)
    errs = 0
    for idx in picks:
        t = TASKS[idx]
        for run in range(1, runs + 1):
            if (opt["label"], model, t["name"], run) in done:
                continue
            errs_all = {"bare": [], "notes": [], "skeleton": []}
            b, _, _, nb, bl = one_run(model, t, "bare", agents, errs_all["bare"])
            nt, _, _, nn, nl = one_run(model, t, "notes", agents, errs_all["notes"])
            sk, rp, used, ns, sl = one_run(model, t, "skeleton", agents, errs_all["skeleton"])
            lib = None
            if use_library:
                errs_all["library"], errs_all["libfix"] = [], []
                lb, _, _, nlb, lbl = one_run(model, t, "library", agents, errs_all["library"])
                ls, lf, lused, nlf, _ = one_run(model, t, "libfix", agents, errs_all["libfix"])
                lib = (lb, lbl, ls, lf, lused)
                nb = nb + nlb + nlf
                if lb is None or ls is None:
                    b = None
            if b is None or nt is None or sk is None:
                errs += 1
                bad = (nb + nn + ns)[:1]
                print("%-9s run %d: RUNNER ERROR, not scored, not saved. %s" % (t["name"], run, bad[0] if bad else ""), flush=True)
                if errs >= 2:
                    sys.exit("Stopping: two runner errors in a row. Run: py -3.12 scoreboard.py debug")
                continue
            errs = 0
            row = {"label": opt["label"], "model": model, "task": t["name"], "run": run, "when": datetime.datetime.now().isoformat(timespec="seconds"),
                   "bare": int(b), "notes": int(nt), "skeleton": int(sk), "repair": int(rp), "tries": used,
                   "errors": errs_all, "bare_h": int(bl), "notes_h": int(nl), "skeleton_h": int(sl), "notes_text": (nb + nn + ns)[:3]}
            if LESSONS_ON:
                row["lessons"] = len(json.load(open(LESSONS, encoding="utf-8"))[:LESSONS_SHOWN])
            extra = ""
            if lib:
                lb, lbl, ls, lf, lused = lib
                row.update({"library": int(lb), "library_h": int(lbl), "libskel": int(ls), "libfix": int(lf), "libfix_tries": lused})
                extra = ", library %s, libskel %s, libfix %s" % tuple("PASS" if v else "fail" for v in (lb, ls, lf))
            open(RESULTS, "a", encoding="utf-8").write(json.dumps(row) + "\n")
            print("%-9s run %d: bare %s, notes %s, skeleton %s, repair %s (tries %d)%s" % (t["name"], run, *("PASS" if v else "fail" for v in (b, nt, sk, rp)), used, extra), flush=True)
    text = table(load())
    open(TABLE, "w", encoding="utf-8").write(text)
    print()
    print(text)


main()
