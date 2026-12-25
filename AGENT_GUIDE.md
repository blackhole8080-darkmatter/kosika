# Kosika for AI authors

Everything needed to write a correct Kosika program. Kosika is its own
language. Do not use Python, JavaScript, or Rust syntax.

## Shape of a program

A program is a list of declarations in any order: `record`, `fn`, `model`,
`tool`, `agent`, `workflow`, `swarm`. No semicolons. `//` starts a comment.
The entry point is `workflow main`. A program that only computes can use
`fn main(input: In) -> Out` instead and needs no workflow. `In` and `Out` are
records.

```kosika
record Person { name: Text }
record Greeting { text: Text }

fn greet(person: Person) -> Greeting {
  return {text: "Hello, " + person.name + "!"}
}

workflow main(person: Person) -> Greeting {
  greeting = greet(person)
}
```

**The rule most often broken:** a workflow holds only one-call steps. It has
no `return`, no `let`/`var`, no arithmetic, no `for` or `if`. All computing
goes in a `fn`; the workflow calls it, and its last step is the result.

Wrong (rejected by the checker):

```kosika
workflow main(rect: Rect) -> Shape {
  area = rect.width * rect.height
  return {area: area, perimeter: 2 * (rect.width + rect.height)}
}
```

Right:

```kosika
fn measure(rect: Rect) -> Shape {
  let area = rect.width * rect.height
  return {area: area, perimeter: 2 * (rect.width + rect.height)}
}

workflow main(rect: Rect) -> Shape {
  shape = measure(rect)
}
```

## Types

- Primitives: `Text`, `Number`, `Bool`, `Null`. There is no `String`, `Int`,
  or `Float`.
- Arrays: `Number[]`, `Person[]`.
- Maps (dictionaries) from Text keys: `Number{}`, written with no space
  before `{}`. A literal is `{"north": 4, "south": 2}`; `{}` is empty.
- Optional values: `Text?` is a Text or `null`. Use `Text?` for anything that
  may be missing. To use the value write `x.or(default: "none")`, test it with
  `x.exists()`, or demand it with `x.value()` (fails the run if absent).
  After a test the name is the plain value: `if n.exists() { n + 1 } else { 0 }`,
  or `if not n.exists() { return fallback }` and then use `n` on later lines.
  This works for a `let`, parameter, or loop variable, not a `var` or a field.
- Records: `record Name { field: Type other: Type }`. Every field is
  required. Record names start with a capital letter.
- A record value is written `{field: value, other: value}`. An array value is
  `[1, 2, 3]`. Read a field with `value.field` and an element with `list[0]`.
  `var items = [1, 2, 3]` needs no type; an empty `[]` does:
  `var items: Number[] = []`.

## Functions

```kosika
fn total(numbers: Numbers) -> Total {
  var sum = 0
  var count = 0
  for value in numbers.values {
    sum = sum + value
    count = count + 1
  }
  return {sum: sum, count: count}
}
```

- A function is pure: it cannot call a model, tool, agent, or workflow.
- **Arguments** are named, `area(width: 2, height: 3)`, or all left unnamed
  and given in the parameters' order: `area(2, 3)`, `gcd(48, 18)`,
  `text.slice(0, 3)`, `double(n + 1)`. Do not mix the two in one call. One
  special case: when every unnamed argument is a variable or field named
  exactly like a parameter, they are matched by name, so `route(refund,
  label)` and `route(label, refund)` mean the same.
- The body is `let`/`var` declarations and statements, run in the order they
  are written, then a `return expression` as the last line. A function may
  also return early from inside an `if` or loop:
  `if n < 0 { return {text: "negative"} }`.
- `let` cannot be reassigned. Use `var` for a value you assign later.
- Operators: `+ - * / %`, `< <= > >=`, `== !=`, `and`, `or`, `not`.
  `Text + Text` and `Text + Number` join text. There is no `&&`, `||`, or `!`.
  `/` always gives a fraction (`7 / 2` is `3.5`); use `(7 / 2).floor()` for a
  whole number, for example as an array index.
- There are no free built-in functions (no `len(x)`), but there are built-in
  methods, all with named arguments:

| On | Methods |
| --- | --- |
| `Text` | `length()`, `upper()`, `lower()`, `trim()`, `contains(part: t)`, `starts_with(prefix: t)`, `ends_with(suffix: t)`, `split(separator: t)`, `slice(start: a, end: b)` |
| any array | `length()`, `append(item: x)`, `concat(other: xs)`, `reverse()`, `slice(start: a, end: b)`; `contains(item: x)` for arrays of Text, Number, or Bool |
| `Number` | `floor()`, `ceil()`, `round()`, `to_text()`, `min(n)`, `max(n)` |
| `Number[]` | `sum()`, `sort()`; `min()`, `max()`, `average()` give `Number?` |
| `Text[]` | `sort()`, `join(separator: t)` |
| scalar arrays | `unique()` |
| arrays of records | `sort_by(field: "price")`, `sum_by(field: "price")`, `min_by(field: "price")`, `max_by(field: "price")` (give `T?`), `group_by(field: "city")` (gives `T[]{}`) |
| any `T{}` map | `get(key: k)` gives `T?`, `has(key: k)`, `set(key: k, value: v)`, `remove(key: k)`, `keys()`, `values()`, `length()` |
| any `T?` | `or(default: v)`, `exists()`, `value()` |

  The `field:` argument is always a quoted field name of the record. There
  is no descending sort: use `.sort().reverse()`. To call a method on a `for`
  result, wrap the loop in parentheses: `(for x in xs { x.name }).first()`.

  Also `text.to_number()` gives `Number?`, and `items.first()` and
  `items.last()` give `T?`. `set` and `remove` return a new map, like `append`.

  A record may hold functions, `fn price(self) -> Number { ... }`, called as
  `item.price()`, and use another record's: `borrow price from Item`. Kosika
  has no classes and no inheritance.

  A function may hold smaller functions among its lines. They see the names
  above them, and are used below the line that declares them.

  `{..task, done: true}` is a copy of the record `task` with one field changed.

  Arrays are never changed in place. `append` returns a new array, so write
  `items = items.append(item: x)` on a `var`.

## Choosing and repeating

```kosika
// if is an expression with braces around each branch. Without an else it
// gives an optional value (null when false); as a statement it does nothing.
let label: Text = if score >= 50 { "pass" } else { "fail" }

// else if chains are allowed.
let grade: Text = if score >= 90 { "A" } else if score >= 75 { "B" } else { "C" }

// match on Text, Number, or Bool. End with `case _`.
let reply: Text = match name {
  case "start" { "Starting" }
  case _ { "Unknown" }
}

// for as an expression builds a new array. `where` keeps only some elements.
let doubled: Number[] = for value in numbers.values { value * 2 }
let big: Number[] = for value in numbers.values where value > 10 { value }

// Two names also give the place of each item, counted from 0.
let lines: Text[] = for at, name in names { f"{at + 1}. {name}" }

// Count with a range: `to` includes the end, `until` stops before it.
for i in 1 to 10 { total += i }
for i in 0 until items.length() { items[i] = items[i] * 2 }

// repeat runs a number of times; while runs until its condition is false.
repeat 3 times { sum += 1 }
while y != 0 {
  let t = y
  y = x % y
  x = t
}
```

`+=`, `-=`, `*=`, `/=` update a `var`. `items[i] = v` and `map["k"] = v` give
the `var` a new array or map. `break` and `continue` work in every loop. A
function may call itself only with a declared bound:

```kosika
fn factorial(n: Number) -> Number recurse 16 {
  return if n <= 1 { 1 } else { n * factorial(n: n - 1) }
}
```

## Models

A model is declared by its input and output records. A call passes the
**fields of the input record** as named arguments.

```kosika
record Question { text: Text }
record Answer { text: Text }

model assistant {
  input: Question
  output: Answer
  deployment: "local-model"        // optional
  parameters: {                    // optional
    temperature: 0.2
    max_output_tokens: 200
  }
}

workflow main(question: Question) -> Answer {
  answer = use_model assistant(question.text)
}
```

When the input holds a task or a menu as well as the question, name those
fields as instructions. They are sent as plain text before the question, so a
local model reads them once and answers the next question sooner:

```kosika
record Ask { task: Text menu: Text ask: Text }
model picker { input: Ask output: Answer instructions: [task, menu] }
```

A model step can be held to the same quote rule:

```kosika
workflow main(question: Question) -> Answer {
  answer = use_model assistant(question.text) with evidence
}
```

The model must then answer with its record plus `evidence`: a list of short
exact quotes from the text the step passed. A quote that is not in that text is
refused like any broken answer, so `retry N` can ask again and `otherwise` can
recover. A model that answers with a choice cannot give evidence. As with a
thinking step, this proves the words were in the input; it does not prove they
support the conclusion.

## Holding a run to a qualification

`kosika run --require-qualified` asks nothing of a model the evaluation
ledger has never qualified. It reads the models the run will actually ask
(following a generated model to the one it was made from, and honouring
`--model`), looks each one up in `.kosika/virtual-models.json` — or the file
`--qualifications` names — and refuses before the first call when a model has
no recorded evaluation, when its evaluation showed a wrong answer to a user,
or when it failed to finish:

```
Not run: no recorded evaluation of assistant: run `kosika virtual-model eval`
on it first, or drop --require-qualified
```

A program that asks no model has nothing to qualify and runs as before.
Without the flag the ledger is not consulted, so this changes nothing until a
run asks for it.

## Engines

Kosika is defined by `conformance/`, not by one interpreter: any program that
prints what the suite says is a Kosika engine. Two are built here.

- `python` — the reference engine, in this package. Every feature is here
  first, and the tests hold it to that.
- `go` — the native engine in `native/`, built with Go so Kosika runs on a
  machine with no Python. It is faster and lags the reference; what it cannot
  do yet it refuses by name.

```
kosika engines                  both engines, and whether each is built
kosika run FILE --engine go     the same command, in the Go engine
kosika run FILE --json          only the answer, as JSON (trace line on stderr)
KOSIKA_ENGINE=go kosika test FILE
```

`--engine` is taken out of the arguments before the command is parsed, so
every flag after it is the other engine's own. A command the Go engine does
not have is refused, never quietly run in Python instead.

## Thinking steps

For common model tasks, declare a model by name only and use a thinking step.
Each is one workflow step with a built-in, typed result.

```kosika
model assistant

workflow main(ticket: Ticket) -> Routing {
  label   = classify ticket.text into ["billing", "bug", "other"]
  invoice = extract Invoice from ticket.text
  brief   = summarize ticket.text
  refund  = decide "Is this refund within policy?" given ticket.text
  routing = route(label, refund, brief, invoice)
}
```

| Step | Result |
| --- | --- |
| `classify text into choices` | `Choice {label: Text, confidence: Number}`; the label is always one of the choices |
| `extract Record from text` | your own record `Record` |
| `summarize text` | `Summary {text: Text}` |
| `decide question given text` | `Decision {answer: Bool, confidence: Number, reason: Text}` |

- Do not declare `Choice`, `Summary`, or `Decision` yourself; they are built in.
  Use them as parameter types: `fn route(label: Choice, refund: Decision)`.
- With more than one model, end the step with `using model_name`, or mark
  one `default model careful` so steps without `using` go to it.
- A voting step can spread its ballots over models:
  `decide q given t using cheap, careful, strict vote 3`.
- Add `with evidence` to `classify`, `extract`, or `decide` to make the model
  quote the text: `invoice = extract Invoice from ticket.text with evidence`.
  An answer whose quote is not in the text is rejected. With `extract`, make
  fields that may be missing optional (`amount: Number?`).
- Add `retry 2` (1 to 5) after a model step to ask again when the answer is
  rejected; the model is shown its mistake.
- Add `vote 3` (3, 5, 7, or 9) to ask that many times and accept only the
  answer more than half agree on. Not for `summarize`.
- Order on one step: `with evidence`, `using`, `vote`, `retry`, `otherwise`.
- Thinking steps go in a workflow only, never inside a `fn`.

## Tools and agents

A tool is something outside the program. Only an agent that lists the tool in
`can` may use it.

```kosika
tool get_weather {
  source mcp "weather"
  operation: "current"
  access: observe          // observe = read-only. execute = changes the world.
  input: City              // optional; omit for a tool with no input
  output: Weather
}

agent forecaster {
  model: assistant         // needed only if the agent is used with `ask`
  instructions: "Be brief."
  can: [get_weather]
  cannot: [shell, delete_files]
  max_steps: 4
}
```

Note `source mcp "name"` has no colon. Every other line does.

For the machine itself use `source system "shell"` or `source system "files"`.
These must be `access: execute` with these exact records:

| Source and operation | Input record fields | Output record fields |
| --- | --- | --- |
| `system "shell"`, operation is the program name, e.g. `"python"` | `args: Text[]` | `exit_code: Number`, `stdout: Text`, `stderr: Text` |
| `system "files"`, operation `"read"` | `path: Text` | `text: Text` |
| `system "files"`, operation `"write"` | `path: Text`, `text: Text` | `bytes: Number` |
| `system "files"`, operation `"create"` (never overwrites) | `path: Text`, `text: Text` | `bytes: Number` |
| `system "files"`, operation `"list"` | `path: Text` | `names: Text[]` |
| `system "web"`, operation `"fetch"` (may be `observe`) | `url: Text` | `url: Text`, `title: Text`, `text: Text` |

Paths are relative to a folder the person running the program grants. A human
approves every call. The exception: a files tool whose operation is `"read"`
or `"list"` may be `access: observe`, which needs the folder grant but no
approval, because it cannot change anything.

## Workflows

```kosika
workflow main(city: City) -> Report {
  weather = execute forecaster.get_weather(city.name)
  report = build_report(weather)
}
```

- A workflow's parameters and its result type are always records.
- **Each step is one line: `name = <one call>`.** The name holds the result.
  No other statements, no expressions, no `if`. (The older long form
  `step s { let name: Type = <call>  return name }` means the same.)
- The call is one of:
  - `some_function(arg: value)`
  - `use_model model_name(field: value)`
  - `ask agent_name(field: value)` runs the agent's model with its tools; the
    arguments are the fields of that model's input record, and the result is
    that model's output record
  - `execute agent_name.tool_name(field: value)` calls one tool directly
  - `call other_workflow(param: value)`
- Later steps can use the names bound by earlier steps and the parameters.
- The last step's result must have the workflow's result type.
- Put any logic in a `fn` and call it from a step.
- A step can choose one of several calls by a Text, Number, or Bool value.
  Every branch returns the same type, and the last is `case _`:
  `said = match kind.label { case "game" { call game(msg) } case _ { call chat(msg) } }`
- A step can name a fallback for when its call fails, such as an unusable
  model answer: `label = classify t.text into ["a", "b"] otherwise
  keyword_label(t)`. Both calls must return the same type. Not allowed on
  `access: execute` tools.
- A workflow can cap its own run with a line such as
  `budget 6 model calls, 30 seconds` (also `tool calls`). Reaching it stops
  the run; `otherwise` does not catch it.
- If a step executes a tool whose access is `execute`, the workflow must end
  with the line `require approval` after its last step.

## Memory

To keep facts between runs, declare a memory of one record type and use it
from workflow steps. Keys are Text.

```kosika
memory customers of History

workflow main(ticket: Ticket) -> Out {
  known = recall customers under ticket.customer      // CustomersRecalled
  saved = remember history in customers under ticket.customer
  ...
}
```

`recall` gives `{found: Bool, value: History?}` in a record named after the
memory with a capital letter plus `Recalled`. Check `known.found` before using
`known.value.value()`.

## Boards

For agents to talk to each other inside a run or a swarm, declare a board and
use it from workflow steps. A swarm keeps one board across all its rounds.

```kosika
board desk of Remark

posted = post said to desk as writer     // `writer` must be a declared agent
seen   = read desk                       // DeskBoard {posts: DeskPost[]}
```

Each post is `{author: Text, body: Remark}`.

## Tests

Put tests in the same file. They run with `kosika test FILE` (add
`--with-imports` to run imported files' tests too) and call no real model: `answers` lists what a declared model returns, in order.

```kosika
test "a double charge goes to billing" {
  answers assistant: [{label: "billing", confidence: 0.9}]
  result = main({text: "My card was charged twice."})
  expect result.queue == "billing"
}

test "gcd" {
  expect gcd(48, 18) == 6
}
```

Give one answer for every model step the workflow runs, in step order. A
read-only tool is scripted the same way: `answers get_weather: [{temp: 12}]`.
A record literal bound to a name needs a type: `ticket: Ticket = {text: "x"}`.

## Swarms

```kosika
swarm Panel {
  agents: [writer]
  workflow: refine
  max_rounds: 2
  require approval
}
```

`require approval` is mandatory, and every listed agent must be used by the
workflow.

## Drawing mathematics

To show how a function, a series, an integral, a field or space-time
behaves, import `std/designs_plot.kos` and call `pl_for(ask_text)`, or one
drawing directly, such as `pl_taylor("sin(x)", 0, 9)`. Each returns a
`PlFigure` with `svg`, `page` and `notation`. Make one drawing per run.
`pl_catalogue()` lists every drawing, and docs/KOSIKA_MATH_DRAWINGS.md
explains them.

## Machines and mathematics as holograms

For a moving machine or shape made of points of light, with its numbers beside
it, use `std/hologram_lab.kos`. `hl_page(hl_for("a gearbox"), "")` gives a page
that opens offline; `hl_gearbox()`, `hl_reactor()` and `hl_hopf()` are ready
scenes, and a new one is a list of `hl_part(...)`. Work every speed and share
out from a formula, never make one up, and run `hl_problems(scene)` first.
From a shell: `python tools/hologram.py "a fusion reactor" reactor.html`.

Kosika's own agents and models have theirs in `std/hologram_agents.kos`:
`ha_for("kosi", ha_facts())`, or `nexus`, `maya`, `acharya`, `nirmata`, `anu`
and `family`. A model's rings and beads are its real layers and attention
heads. Hand in scores as `HaFacts`; never write one into the module.
From a shell: `python tools/hologram.py --agent kosi kosi.html`.

## Explaining in lines

To explain a workflow, how something is built, or one slide of a deck,
import `std/designs_line.kos` and draw it in the line style: white lines on
dark, black lines on light, or the `blueprint` and `chalk` looks. Build a
figure with `ln_figure(title, shape, nodes, edges, focus)`, where shape is
`flow`, `loop` or `tree`, nodes come from `ln_step` or `ln_part`, and edges
from `ln_to` or `ln_back`. Then call `ln_page(figure, "")` for a page that
follows the theme, or `ln_svg(figure, ln_look("white"))`. Never pick a
colour. Name the one `focus` node, and set a node's state to `ok` or `bad`
only when there is a real result. Check `ln_rule(figure)` is empty before
showing it. docs/KOSIKA_LINE_STYLE.md explains the rule.

## Checklist before answering

1. In one call, name every argument or none (then use parameter order).
2. Only `Text`, `Number`, `Bool`, `Null`, arrays, and your records as types.
3. Each workflow step is one line: `name = one_call(...)`.
4. One `return` at the end of each `fn`; logic lives in `fn`, not in steps.
5. Only the built-in methods listed above; no semicolons; every function
   ends with a `return`.
