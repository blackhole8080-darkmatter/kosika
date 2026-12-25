# Kosika supported language contract

| Field | Value |
| --- | --- |
| Contract identifier | `kosika-language/1.0.0` |
| Package version | `1.0.0` |
| Source suffix | `.kos` |
| Emitted trace version | `5` |
| Stability | Prototype; incompatible changes are allowed before `1.0` |

This document is the normative contract for the Kosika surface that is
supported end to end by the parser, checker, runtime, and offline replay
validator. `MUST`, `MUST NOT`, `SHOULD`, and `MAY` are normative.

The implementation remains the executable authority. A disagreement between
this document and `kosika/parser.py`, `kosika/checker.py`,
`kosika/runtime.py`, or `kosika/trace_replay.py` is a contract bug. A language
change is incomplete until this identifier, this document, and
`tests/test_language_contract.py` have been reviewed together.

## Support labels

- **Supported:** parses, checks, executes through `kosika.runtime.run`, and
  produces a trace accepted by `kosika.runtime.replay`.
- **Host API:** implemented behavior available to an embedding host, but not
  syntax or semantics of the `.kos` language.
- **Tooling-only experimental:** parsed and possibly checked or rendered, but
  not an executable language feature. It carries no compatibility promise.
- **Planned:** design intent only. It MUST NOT be presented as implemented.

Only behavior labeled **Supported** below belongs to
`kosika-language/1.0.0`.

## Lexical grammar

- A source file is UTF-8 text.
- Identifiers match `[A-Za-z_][A-Za-z0-9_]*` and are case-sensitive.
- Whitespace separates tokens but is otherwise insignificant.
- `//` starts a line comment.
- String literals use double quotes and JSON-compatible escapes. String values
  may contain Unicode even though identifiers are ASCII.
- Number literals are decimal integers or decimals matching
  `[0-9]+(\.[0-9]+)?`. Negative values use unary `-`; exponent notation is not
  supported.
- The scalar literals are `true`, `false`, and `null`.
- Declarations, fields, and statements have no semicolon terminator. Commas
  separate call arguments and literal elements; record declaration fields may
  optionally use commas.

## Program and module grammar

A checked entry point is loaded with `load_program(path)`, not by parsing the
entry file in isolation when imports are present.

```ebnf
program     = { import | export | record | choice | function | model | tool |
                agent | workflow } ;
import      = "import" string ;
export      = "export" "[" [ identifier { [","] identifier } ] "]" ;
```

Imports have these semantics:

- Paths MUST be relative, name `.kos` files, resolve inside the granted module
  root, and MUST NOT name a symlink file.
- A module sees its own declarations and declarations explicitly exported by
  each direct import. There are no namespaces, aliases, wildcard exports, or
  implicit re-exports.
- Export names MUST be unique local declarations.
- Duplicate names within a declaration category are rejected.
- Functions and workflows belong to the file that declares them (proposal 2,
  `docs/proposals/0002-module-scoped-names.md`). In each file a function or
  workflow name means the file's own declaration, or else the one a direct
  import exports. So two files may each declare a private `clip`, and a file
  may declare its own `solve` though it imports `std/math.kos`, which
  exports one; inside that file `solve` is its own. A file that does not
  declare a name and imports it from two files is refused:
  `Conflicting module declaration 'area' in lib/a and lib/b; main imports it
  from both, so declare its own or import only one`.
- When one function or workflow name is declared in several files, the
  program's own file keeps the plain name and every other copy is named
  `MODULE.NAME` once merged, MODULE being the file's path without `.kos`
  (`std/math.solve`, `lib/plan_a.clip`). That is the name traces, errors and
  replays show. A name declared in one file only is never changed, so a
  program with no such clash runs and traces exactly as before.
- Every other declaration (records, choices, enums, shapes, stores, models,
  tools, agents, swarms, memories, boards) is shared by the whole program:
  a run is given values of them, binds them, and reports them by name. Two
  files MUST NOT declare one of these names, private or not:
  `Conflicting module declaration 'Answer' in lib/answer and main; rename one:
  a record name is shared by the whole program, ...`.
- Import cycles are rejected.
- The graph is limited to 64 files, nesting depth 16, and 256 KiB per file.
- Loading declarations never grants model providers, tool executors, MCP
  servers, files, sockets, or any other host authority.
- An import path that begins `std/` names a module of the standard
  library, which every engine carries and which any program may import:
  `import "std/text.kos"`. It is not read from the program's folder. Its
  modules are ordinary Kosika and follow every rule above; a name they
  declare, exported or not, conflicts with the same name in the program,
  so their private names begin `std_` or `Std`.

The standard library:

| Module | Exports |
| --- | --- |
| `std/text.kos` | `words_of(text)`, `chunks(text, size, over)`, `keywords(text, count)`, `likeness(a, b)`, `sentences(text)`, `shorten(text, most)`, `clean_answer(text)` |
| `std/stats.kos` | `median(xs)`, `variance(xs)`, `deviation(xs)`, `percentile(xs, p)`, `normalized(xs)`, `zscores(xs)`, `correlation(xs, ys)` |
| `std/search.kos` | `Hit {index, score, text}`, `rank(question, texts, count)`, `best(question, texts)`: texts ranked by the words they share with a question, rare words counting for more (BM25), with no model |
| `std/live.kos` | `Event {name, text, key, held, x, y, seconds, chance}`, `View`, `Drawn`, `stack(items)`, `row(items)`, `heading(text)`, `words(text)`, `button(text, name)`, `field(label, name, text)`, `tickbox(label, name, ticked)`, `picture(width, height, color, drawn)`, `dressed(view, css)`, `ticking(view, times)`, `box`, `disc`, `stroke`, `letters`, `is_held(event, key)`: live apps and games. A program declares `fn start() -> App`, `fn on(app: App, event: Event) -> App` and `fn look(app: App) -> View`, where `App` is a record of its own, and `kosika play FILE` opens it in a page |
| `std/style.kos` | `Style`, `StylePaint`, `StyleSite`, `StyleSection`, `StylePoster`, `style_named(name)`, `style_names()`, `style_from_palette(palette)`, `style_from_film(look)`, `style_problems(style)`, `style_css(style)`, `style_note(kind, words)`, `style_site(style, site)`, `style_poster(style, poster)`, `style_film(style)` | One look for a website, a live app, a poster and an anime scene: colours by what they are for, letters, shape and paint. `style_problems` measures whether words can be read |
| `std/expert.kos` | `xp_program(job)`: writes a tree of Kosika functions as Python or Go; `xp_lesson(...)` and `xp_body(...)`: what a teacher is asked for one built-in method, and the code in its answer. `kosika translate FILE --to python` or `--to go` makes the tree, runs original and translation on the same inputs, and gives only the functions that answered alike |
| `std/planner.kos` | `PlanSkill {name, needs, gives, cost}`, `plan_find(have, want, skills, avoid)`, `plan_problem(have, want, skills, steps)`, `plan_turn(have, want, skills, moves)`, `plan_judge(skill, before, after)`, `plan_words(moves)`: an agent works out its own plan from what is true and what is wanted, with no model, goes another way when a skill fails, and names what is missing when there is no way |
| `std/taught.kos` | `TaughtSheet {gives, about, needs, examples}`, `TaughtSkill {gives, needs, formula}`, `taught_lesson(sheet, shown)`, `taught_shown(sheet)`, `taught_problem(sheet, skill)`, `taught_value(skill, values)`: a formula a model taught, kept as a skill only when it gets every worked example, half of which the model never saw |
| `std/paths.kos` | `Link {from, to, cost}`, `Route {found, places, cost}`, `shortest(start, goal, links, estimates)`, `hops(start, goal, links)`: the cheapest way through a network of links, by A* search, `hops` counting links instead of distance; `estimates` says what each place still costs to the goal and must never overestimate, and an empty table is Dijkstra's |
| `std/db.kos` | `column(columns, name)`, `cell(row, columns, name)`, `as_number(text)`, `grid_rows(columns, rows)`: reading a database answer's grid of text by column name, since a grid cannot say which cell is a number and which is absent |
| `std/evidence.kos` | `plain_quote(quote)`, `plain_word(word)`, `found_in(lines, quote)`, `hit_source(hit)`, `hit_text(hit)`, `search_words(text, skip_first)`, `says_in(answer, question, line)`: a quote is proved only by a line that holds it, and a question is reduced to the words worth searching for |
| `std/nn.kos` | `Layer {weights, biases}`, `Net {layers}`, `net(sizes, seed)`, `predict(n, x)`, `train(n, xs, ys, rate, rounds)`, `loss(n, xs, ys)`: a small neural network, tanh hidden layers and a sigmoid output, learned by gradient descent on the processor |
| `std/learn.kos` | `Classifier {w1, b1, w2, b2, classes}`, `classifier(inputs, hidden, classes, seed)`, `probabilities(m, x)`, `guess(m, x)`, `step(m, x, classes, rate)`, `train(m, x, classes, rate, rounds)`, `accuracy(m, x, classes)`, `texts_to_rows(texts, vocabulary)`: a classifier learned a whole batch at a time with the built-in batch maths, its backward pass written out in Kosika |
| `std/layers.kos` | `Layer {kind, w, b}`, `Network {layers}`, `dense(inputs, outputs, seed)`, `tanh_layer()`, `relu_layer()`, `sigmoid_layer()`, `network(layers)`, `scores`, `probabilities`, `guess`, `loss`, `learn(n, x, classes, rate)`, `fit(n, x, classes, rate, rounds)`, `accuracy`: a network of any depth said by its layers; each kind of layer carries its own backward rule, so no learning step is written by hand |

Each module's first lines say what each export does.

`parse(source)` is supported for single-file programs without imports.
`load_program(path)` resolves imports, lowers named nested functions, and
checks the merged program.

## Types and values

### Types

The primitive types are:

| Kosika | Runtime JSON value |
| --- | --- |
| `Text` | string |
| `Number` | finite integer or floating-point number, excluding booleans |
| `Bool` | boolean |
| `Null` | null |

Supported composite types:

```ebnf
type          = identifier { "[]" | "{}" | "?" } | function-type ;
function-type = "fn" "(" [ parameter { "," parameter } ] ")" "->" type ;
parameter     = identifier ":" type ;
```

- An identifier type MUST name a primitive or declared record.
- `T[]` is a homogeneous array.
- `T{}` is a map from `Text` keys to `T` values, in insertion order. The `{}`
  MUST touch the type (`Number{}`), which is what tells it from a body brace.
- `T?` is an optional `T`: either a `T` or `null`. A `T` or `null` may be
  stored where `T?` is expected, never the reverse. A type is optional at most
  once, and `Null?` is not a type. In JSON an optional field is still required
  and carries `null` when absent.
- Suffixes combine left to right: `Text[]{}` maps keys to lists of text and
  `Item[]?` is an optional list.
- A choice whose branches are `T` and `null` has type `T?`. `break` and
  `continue` produce no value, so a branch containing one takes the type of
  the other branch.
- Function values are internal values with a checked named parameter list and
  output type. They MUST NOT appear in external record schemas.
- Type nesting is limited to 32.

### Records and schemas

```kosika
record Result {
  text: Text
  scores: Number[]
}
```

Record fields are required, unique, and closed: runtime inputs and external
results MUST contain every declared field and MUST NOT contain undeclared
fields.

A record or choice MAY hold itself, so a value can be a tree: a folder of
folders, a plan of plans, an expression of expressions.

```kosika
record Folder { name: Text files: Text[] folders: Folder[] }
record Task { title: Text then: Task? }
choice Expr { num(value: Number) add(left: Expr, right: Expr) }
```

- The holding MUST be able to stop: behind `?`, `[]` or `{}`, or, in a
  choice, beside an alternative that does not hold itself. A record or
  choice with no finite value (`record Loop { next: Loop }`, or
  `choice Chain { link(next: Chain) }`) is refused by `check`
  (`check/endless-type`), with the fix: `next: Loop?` or `next: Loop[]`,
  or a leaf alternative.
- A function that walks a tree is recursive and needs `recurse N`.
- In a JSON schema (what a model, a tool or a workflow input is held to),
  the type refers back to itself where it recurs: `{"$ref":
  "#/$defs/Folder"}`. The outermost schema of that type carries itself under
  `"$defs": {"Folder": ...}`. A value is checked at every level of the tree,
  and a problem names its place, `$.folders[0].folders[0]: missing required
  property 'files'`. A model's answer that leaves out an optional field at
  any level reads it as null, as at the top.
- Both engines write the same schema into a trace, and replay each other's.

A field written `private` is read and written only inside the record's own
functions, which reach it as `self.balance`; a `value.field` anywhere else is
refused. A private field is still a field of the record: it is named when the
record is made, in a record literal and in the JSON of a workflow's input, so
the record keeps its promises about what it holds. Encapsulation here hides
reading, not shape.

```kosika
record Account {
  owner: Text
  private balance: Number
  fn balance_of(self) -> Number { return self.balance }
  fn deposit(self, amount: Number) -> Account {
    return {owner: self.owner, balance: self.balance + amount}
  }
}
```

Array and record literals are typed by their context — a declaration, call
argument, return type or containing field — and, where the context is silent,
by what is written inside them. An array literal takes the type its items
agree on, so `[1, 2, 3]` is `Number[]`; an empty literal, or items of
different types, stay ambiguous and are refused. A record literal takes the
name of the one record whose fields it names exactly; where no record has
those fields, or two records have them, it names nothing, so write the type in
front: `draft: Hand = {cards: ...}`. A literal one name away from a record —
every field but one, and a near misspelling in its place — is told which record
it nearly named and which field to fix, instead of being sent to add an
annotation that would refuse the same name again.

Equality is structural JSON equality. Booleans are distinct from numbers;
integer `1` and floating-point `1.0` are equal.

### Enums

```kosika
enum Size { small, medium, large }

record Cup { size: Size  price: Number }

fn price(size: Size) -> Number {
  return match size {
    case "small" { 2 }
    case "medium" { 3 }
    case "large" { 4 }
  }
}
```

- `enum NAME { value, value, ... }` declares a type whose value is one of the
  names listed, kept as text. It needs at least one value, each once, and a
  name no record or primitive type has.
- `Size.small` is a value of the enum; a name it does not list is refused.
- A value of an enum may be joined to text with `+` and written into
  `f"..."`. It is compared only with values of the same enum.
- A `match` on an enum, expression or workflow step, is matched by the text
  of its values; a pattern that is not a value is refused, and a match that
  names every value needs no `case _`; an optional enum also needs
  `case null`.
- A value coming in from outside (a workflow's input, a tool's or a model's
  answer) must be one of the values: its JSON schema is
  `{"type": "string", "enum": [...]}`, so a model is told the values too.
- Enums may be exported and imported like records.

### Choices

```kosika
choice Filing {
  filed(invoice: Invoice)
  refused(reason: Text)
  pending
}

fn describe(filing: Filing) -> Text {
  return match filing {
    case filed(invoice) { "filed " + invoice.id }
    case refused(reason) { "refused: " + reason }
    case pending { "waiting" }
  }
}
```

- `choice NAME { alternative(field: Type, ...) ... }` declares a type whose
  value is exactly one of its alternatives, carrying that alternative's
  fields. An alternative needs no parentheses when it carries nothing.
- A name listed by a choice is written where a value is expected:
  `filed(invoice)` or `pending`. Alternatives are used unqualified, so their
  names MUST be unique across the program and MUST NOT be the name of a
  record, function, enum, shape or type.
- A `match` on a choice names alternatives, not literals: a case binds the
  alternative's fields in order, `case filed(invoice) { ... }`. Every
  alternative MUST be named; a wildcard cannot stand for the rest. Naming one
  twice is refused. The bound names have the fields' declared types inside
  that arm.
- The JSON value of a choice is an object whose `$case` names the
  alternative, with the alternative's fields beside it:
  `{"$case": "filed", "invoice": {...}}`. Its schema is `anyOf` one closed
  object per alternative, so an outside value (a workflow input, a tool
  result, or a model's answer) MUST name an alternative the program declares.
  An unknown alternative, a missing field, or an extra field is refused
  before the value reaches the program.
- Choices may be exported and imported like records; exporting a choice also
  makes its alternatives visible to the importing file.
- Both engines parse, check, execute, trace and replay choices. The
  conformance suite's `conformance/cases/unions.kos` holds them to the same
  results, and `conformance/refused/choice_not_exhaustive.kos` to the same
  refusal.

### Shapes

```kosika
shape Priced {
  fn price(self) -> Number
  fn label(self, currency: Text) -> Text
}

fn total(items: Priced[]) -> Number {
  var sum = 0
  for item in items { sum = sum + item.price() }
  return sum
}
```

- `shape NAME { fn name(self, parameters) -> Type ... }` declares a type that
  every record is which has each of those functions (written inside the
  record), taking the same parameters and giving the same type. No record
  says which shapes it is; having the functions is enough.
- A record may stand where its shape is expected: alone, in a list
  (`Book[]` as `Priced[]`) or optional.
- A value of a shape is used only through the shape's functions. Which
  record it is, is told from its fields when the program runs, as for any
  record's function.
- A record literal may stand where a shape is expected, when its fields fit
  exactly one record of that shape: `[{title: "Emma", cost: 9}]` as
  `Priced[]`. Otherwise name the record: `Book(title: "Emma", cost: 9)`.
- A shape's JSON schema is `anyOf` the schemas of the records that are it,
  so a value from outside is one of those records.
- A shape needs at least one function, each once, and a name no record,
  enum or primitive type has.

## Records and pure functions

```ebnf
record   = "record" identifier "{" { [ "private" ] identifier ":" type [ "=" default ] [","] | function | borrow } "}" ;
borrow   = "borrow" identifier { "," identifier } "from" identifier ;
default  = number | "-" number | string | "true" | "false" | "null" | "[" "]" ;
function = "fn" identifier "(" [ parameter { "," parameter } ] ")"
           "->" type [ "recurse" integer ] [ "ensures" expression ]
           "{" { statement | nested-function }
           "return" expression "}" ;
```

Supported functions:

- Are pure language computation: they cannot call models, tools, agents, or
  workflows.
- Use named arguments. Provided argument names and types MUST exactly match the
  declaration, except that a parameter declared with a default may be left
  out: `fn greet(name: Text, loud: Bool = false) -> Text` is called as
  `greet(name: "Ann")`, or, in order, `greet("Ann")`. A default MUST be
  written out (a number, text, `true`, `false`, `null` or `[]`) and be a value
  of the parameter's type; `null` only for an optional type. A record's
  function and a nested function cannot have defaults yet.
- A record may give its fields defaults too, `count: Number = 1`, and is
  made by calling it like a function: `Item(name: "pen")` or `Item("pen")`
  gives an `Item` with every field left out set to its default. A record
  literal `{...}` still names every field: `{text: "Sweep"}` is refused where
  `Job(text: "Sweep")` would fill in the rest, and the error says so.
- Run their body in the order it is written: each `let`, `var`, loop,
  conditional, and assignment executes in turn, and a line may use only names
  declared above it.
- May declare immutable `let` locals and assignable `var` locals. Assignment
  to a `let`, an unknown name, or a value of another type is rejected.
- May declare named nested functions, anywhere among its lines. One is used
  below the line that declares it, also inside loops, blocks and other nested
  functions. It sees the names declared above it, as they are when it is
  called, whatever names its caller has. A captured `let` or `var` needs no
  written type. It cannot assign to a captured `var`, and a captured name
  cannot be given a second meaning around a use of the function
  (`parse/nested-function`). `ref name` creates a typed function value, including its captures,
  and function values may be passed, returned, stored in workflow bindings, and
  called.
- A function written as a value, `fn(x: Number) -> Number { x * 2 }`, sees
  only its own parameters and top-level names; it does not capture locals
  around it. Using one is refused with `check/captured-variable`, which names
  the fix: pass it in as a parameter, or write a named nested function.
- May recurse only when every function participating in the cycle declares
  `recurse N`, where `N` is from 1 through 128. Call depth is bounded at 128
  and static function nesting at 32.
- MUST end in one `return` expression with the declared output type.
- MAY also return early. `return value` written inside an `if`, a `match`
  arm, or a loop body leaves the innermost enclosing function at once with
  that value, which MUST have the function's output type and is validated
  like the final one. An early return produces no value where it stands, so
  the branch holding it takes the type of the other branch.
- MAY promise something about what it gives back, written after the output
  type and before the body: `fn share(part: Number, whole: Number) -> Number
  ensures result <= 1`. The promise may name the parameters, any local, and
  `result`, which is the value that call returned, early or final. It MUST be
  a `Bool`. It is checked on every call, so a promise that does not hold fails
  the run with `ensures failed: <the promise as written>` rather than passing
  a wrong value on. A parameter or local of a function that has one cannot be
  named `result`, because the promise reserves that name.

A list, a call's arguments and a record literal MAY end in a comma:
`[1, 2,]`, `add(1, 2,)`, `{value: 3,}`.

There is no implicit coercion. The one mixed arithmetic form is
`Text + Number`, which formats the number and concatenates it to the text.

## Expressions and control flow

The supported expression surface is:

- Scalar, array, and record literals.
- Variables, record field access (`value.field`), and array indexing
  (`value[index]`). An index MUST evaluate to an integer and be in range.
- Unary `not` on `Bool` and unary `-` on `Number`.
- Number arithmetic `+`, `-`, `*`, `/`, `%`; division or remainder by zero
  fails the run. `/` always produces a fractional Number (`6 / 2` is `3.0`).
  `%` is the floored remainder, so the result has the sign of the divisor
  (`-7 % 3` is `2`).
- Built-in methods, listed under "Built-in methods" below.
- Number comparisons `<`, `<=`, `>`, `>=`.
- Same-type equality `==` and inequality `!=`.
- Short-circuit boolean `and` and `or`.
- `Text + Text` and `Text + Number`.
- Named function calls and `ref` references.
- `else if` chains: `if a { x } else if b { y } else { z }`.
- `if condition { value }` with no `else` evaluates to `null` when the
  condition is false, so as a value it has type `T?`. As a statement it simply
  does nothing otherwise.
- `if condition { value } else { value }`. The condition MUST be `Bool` and
  both branches MUST have the same type.
- `match value { case literal { value } ... case _ { value } }`. The subject
  MUST be scalar, an optional scalar, or a declared choice, patterns MUST
  match its type, and branches MUST return one type. A scalar match needs a
  final wildcard unless all `Bool` values or the single `Null` value are
  covered. A `T?` is matched the same way, with `null` as one of its values:
  `case null` names the absent value, and the rest needs a wildcard unless it
  is a `Bool` or enum whose every value is named. `Bool?` is therefore
  covered by `case null`, `case true`, `case false`, and leaving out
  `case null` is refused by name. A choice is matched by naming every
  alternative, binding its fields in order: `case filed(invoice) { ... }`; a
  choice match cannot use a wildcard, but an optional choice may also write
  `case null`.
- Lexical blocks with local bindings and an optional final value.
- Bounded loops described below.

Binary precedence, from lowest to highest, is `or`, `and`, equality,
comparison, addition/subtraction, multiplication/division/remainder. Unary operators bind
more tightly. Parentheses override precedence.

### Built-in methods

A method call is `value.method(name: argument)`. The set is closed: there are
no user-defined methods and records have none. The checker resolves a call from
the receiver's type, and every method is pure and deterministic.

| Receiver | Method | Result |
| --- | --- | --- |
| `Text` | `length()` | `Number` of characters |
| `Text` | `upper()`, `lower()`, `trim()` | `Text` |
| `Text` | `contains(part: Text)`, `starts_with(prefix: Text)`, `ends_with(suffix: Text)` | `Bool` |
| `Text` | `split(separator: Text)` | `Text[]`; the separator MUST be non-empty and a result over 100,000 parts fails the run |
| `Text[]` | `join(separator: Text)` | `Text` |
| `Text` | `capitalize()`, `title()`, `reverse()` | `Text`: the first letter of the text, or of each word, upper case and the rest lower; the characters backwards |
| `Text` | `count(part: Text)`, `repeat(times: Number)` | `Number` of times a non-empty part appears, not overlapping; `Text` repeated a whole number of times |
| `Text` | `add_days(days: Number)`, `days_until(other: Text)`, `weekday()` | for a date written `YYYY-MM-DD`, as `now` gives one: the date that many whole days later, the whole days to another date, and its weekday's name; any other text fails the run |
| `Number` | `clamp(low: Number, high: Number)` | the number, kept from `low` through `high`; `low` above `high` fails the run |
| `Number` | `log()`, `exp()`, `to_fixed(digits: Number)` | the natural logarithm of a number above zero and `e` to a power, rounded to nine places; `Text` with 0 to 20 digits after the point |
| `T[]` | `count(item: T)` | `Number` of items equal to `item` |
| any array | `length()` | `Number` of elements |
| any array | `set(key: Number, value: T)` | a new array with that position replaced |
| `Number` | `to(end: Number)`, `until(end: Number)` | `Number[]` of whole numbers through, or up to, the end |
| any array | `append(item: T)`, `concat(other: T[])`, `reverse()`, `slice(start: Number, end: Number)` | a new array of the same type; the receiver is never changed. A result over 1,000,000 elements fails the run |
| `Text` | `slice(start: Number, end: Number)` | `Text` from position `start` up to, not including, `end` |
| `Number` | `to_text()` | `Text`, formatted as in `Text + Number` |
| `Number` | `min(other: Number)`, `max(other: Number)` | the smaller or larger of the two |
| `Text` | `to_number()` | `Number?`: the decimal number the trimmed text spells, else `null` |
| `Text` | `is_hex_colour()` | `Bool`, true when the text is a colour written as `#` and then exactly 3 or 6 of the digits 0 to 9 and letters a to f, either case, with nothing before or after |
| any array | `first()`, `last()` | `T?`, `null` for an empty array |
| `Number[]`, `Text[]` | `sort()` | a new array in ascending order; Text sorts by character code |
| array of `Text`, `Number`, or `Bool` | `unique()` | a new array keeping the first of each equal value |
| `Number[]` | `sum()` | `Number`, `0` for an empty array |
| `Number[]` | `min()`, `max()`, `average()` | `Number?`, `null` for an empty array |
| array of records | `sort_by(field: "name")` | a new array ordered by a `Number` or `Text` field; equal elements keep their order |
| array of records | `sum_by(field: "name")` | `Number`, the total of a `Number` field |
| array of records | `min_by(field: "name")`, `max_by(field: "name")` | `T?`, the first element with the smallest or largest field |
| array of records | `group_by(field: "name")` | `T[]{}`, elements grouped under each value of a `Text` field |
| `Number` | `sin()`, `cos()` | `Number`: the sine or cosine of an angle given in degrees, rounded to nine places so every computer gives the same result |
| `Number` | `sqrt()` | `Number`, rounded to nine places; a negative number fails the run |
| `Number` | `abs()` | `Number` without its sign |
| `Number` | `power(exponent: Number)` | `Number`. A whole power of a whole number is exact; any other is rounded to nine places. The run fails for a whole exponent beyond 1000 either way, `0` to a negative power, a negative number to a power that is not whole, or a result too large to hold |
| `Number` | `is_whole()` | `Bool`, true when there is nothing after the decimal point |
| `Number` | `sign()` | `Number`: `-1` for a negative number, `0` for zero, and `1` for a positive one |
| any array | `index_of(item: T)` | `Number?`: the position of the first element equal to `item`, counted from `0`, else `null` |
| `Text` | `index_of(part: Text)` | `Number?`: where `part` first begins, counted from `0`, else `null`; `part` MUST be non-empty |
| `Text` | `chars()` | `Text[]` of its characters, one each; over 100,000 fails the run |
| `Text` | `lines()` | `Text[]` of its lines, without their line ends, however each ends; an empty text has none. A whole file may be read this way |
| `Text` | `pad_left(width: Number, fill: Text)`, `pad_right(width: Number, fill: Text)` | `Text` made at least `width` long by adding `fill`, which MUST be one character, before or after; a text already that long is unchanged |
| `Text`, any array | `is_empty()` | `Bool`, true when the length is `0` |
| `Text`, any array | `take(count: Number)`, `drop(count: Number)` | the first `count` characters or elements, or all but those. A count beyond the length gives everything, or nothing; a negative or fractional count fails the run |
| `Text` | `words()` | `Text[]`: the parts between runs of spaces, tabs and line ends, with no empty parts; over 100,000 parts fails the run |
| `Text` | `first_word()` | `Text`: the first word of the text, as `words()` finds the words, or `""` when it has none |
| `Text` | `replace(old: Text, new: Text)` | `Text` with every `old` replaced; `old` MUST be non-empty |
| `Text` | `trim_marks(marks: Text)` | `Text` without spaces or any character of `marks` at its two ends; the middle is untouched |
| `Text` | `is_upper_letter()` | `Bool` indicating whether the text is exactly one uppercase letter A‑Z |
| `Text` | `trim_start()`, `trim_end()` | `Text` without white space at its start, or at its end; the other end is untouched |
| `Text` | `truncate(most: Number)` | `Text` unchanged when it has at most `most` characters, else its first `most - 1` characters followed by `…`; `most` MUST be a whole number of at least 1 |
| `Number[]` | `plus(other)`, `minus(other)`, `scaled(by: Number)`, `cross(other)` | `Number[]`; lengths MUST agree, and `cross` needs two vectors of 3 |
| `Number[]` | `dot(other)`, `norm()`, `mean()` | `Number` |
| `Number` | `identity()`, `zeros(columns: Number)` | `Number[][]`: the identity matrix of that size, or a matrix of zeros with that many rows |
| `Number[][]` | `rows()`, `columns()`, `trace()`, `determinant()` | `Number`; `trace` and `determinant` need a square matrix |
| `Number[][]` | `transpose()`, `plus(other)`, `minus(other)`, `scaled(by: Number)`, `times(other)`, `power(exponent: Number)`, `inverse()` | `Number[][]` |
| `Number[][]` | `apply(vector: Number[])`, `solve(right: Number[])` | `Number[]`: the matrix times a column vector, and the `x` with matrix times `x` equal to `right` |
| `Number[][]` of 0s and 1s | `is_reflexive()`, `is_symmetric()`, `is_antisymmetric()`, `is_transitive()` | `Bool` |
| `Number[][]` of 0s and 1s | `bool_times(other)`, `closure()` | `Number[][]`: the Boolean product, and the transitive closure |
| `Number[][]` of pairs | `adjacency(nodes: Number)`, `directed_adjacency(nodes: Number)` | `Number[][]`: the adjacency matrix of the graph with those edges; nodes are numbered from 0 |
| `Number[][]` | `degrees()`, `neighbours(node: Number)`, `shortest_path(start: Number, end: Number)` | `Number[]`; an empty path when there is none |
| `Number[][]` | `components()` | `Number[][]`: the connected parts, each a sorted list of nodes |
| `Number[][]` | `each_times(other)`, `plus_row(row: Number[])` | `Number[][]`: number by number with a matrix of the same shape; the row added to every row |
| `Number[][]` | `tanh()`, `tanh_slope()`, `sigmoid()`, `relu()`, `relu_slope()`, `exp()`, `softmax()` | `Number[][]`: each number changed; `tanh_slope` is `1 - t²` of a tanh result, `relu_slope` 1 where above 0 else 0, `softmax` makes each row probabilities adding to 1; `exp` of a number above 700 fails the run |
| `Number[][]` | `column_sums()`, `row_argmax()` | `Number[]`: each column added up; where each row's largest number is, from 0, the first on a tie |
| `Number[][]` | `cross_entropy(classes: Number[])` | `Number`: the mean of `-log p[class]` over rows of probabilities, a class being a whole number from 0 |
| `Number[]` | `one_hot(classes: Number)` | `Number[][]`: each class as a row of 0s with a 1 at the class |
| `Number` | `noise(columns: Number, seed: Number)` | `Number[][]`: that many rows of numbers between -1 and 1 from the seed alone, the same on every engine |
| `Text[]` | `top_words(count: Number)`, `bag_of_words(vocabulary: Text[])` | `Text[]`: the words found in the most texts, ties in alphabetical order; `Number[][]`: a row per text, 1 where it has the vocabulary's word |

Matrix and vector methods MUST give exact integers when every number given is
an integer and the operation stays within the integers (`inverse`, `solve`,
`norm` and `mean` do not). Every other result MUST be rounded to nine decimal
places. A row of a different length, shapes that do not fit, a matrix with no
inverse, and a node outside the graph MUST fail the run with a message naming
the shapes or the value. An implementation MAY use a numerical library for
this arithmetic, and MUST give the same results without one.

A `field:` argument MUST be a text literal naming a field of the element
record. The checker resolves it, so a misspelled or wrongly typed field is a
check error rather than a run failure. To sort descending, follow `sort()` or
`sort_by(...)` with `reverse()`.
| any `T?` | `or(default: T)` | `T`: the value, or the default when absent |
| any `T?` | `exists()` | `Bool` |
| any `T?` | `value()` | `T`; fails the run when absent |
| any `T{}` | `get(key: Text)` | `T?` |
| any `T{}` | `has(key: Text)` | `Bool` |
| any `T{}` | `set(key: Text, value: T)`, `remove(key: Text)` | a new map; the receiver is never changed. A result over 100,000 entries fails the run |
| any `T{}` | `keys()`, `values()`, `length()` | `Text[]`, `T[]`, `Number` |

An optional value has only `or`, `exists`, and `value`: its own methods and
fields are reached after one of those, or after a test proves it present.

A test of `name.exists()` narrows `name` from `T?` to `T` wherever the test is
known to have passed:

- in the true branch of `if name.exists() { ... }`, and in the `else` branch
  of `if not name.exists()`;
- with `and`, for every name tested: `if a.exists() and b.exists() { a + b }`;
- on the lines after a guard that always leaves when the value is absent:
  `if not name.exists() { return ... }` (or `break`, or `continue`);
- in the body of `for x in xs where x.exists() { ... }`.

- on the right of `and` when the left tests it (`n.exists() and n > 0`),
  and on the right of `or` when the left is `not n.exists()`.

Only a plain name declared with `let`, a parameter, or a loop variable is
narrowed. A `var` is not, because it may be set back to `null`; a field or an
index is not, so bind it to a `let` first. `exists`, `value`, and `or` remain
valid on a narrowed name. Narrowing is a check-time rule only and does not
change what a program computes.

A braced block holds declarations, assignments, and expressions in any order.
An expression followed by another line is a statement whose value is
discarded; the last expression, if any, is the block's value.

A map has no fields. A map literal is
written like a record literal, with quoted or bare keys (`{"north": 4}`), and
needs a map type from its context; `{}` is the empty map.
| array of `Text`, `Number`, or `Bool` | `contains(item: T)` | `Bool`, using `==` |
| `Number` | `floor()`, `ceil()`, `round()` | whole `Number`; `round` rounds halves up |

`slice` positions MUST be whole numbers with `0 <= start <= end <= length`;
anything else fails the run.

An unknown method or wrong argument name is a check error
(`check/unknown-method`, `check/method-arguments`). A parenthesised literal is
needed to call a method on a number literal: `(2.5).round()`.

### Bounded loops

```kosika
for item in values { expression }
for i in 0 until count { expression }
repeat count times { expression }
while condition { statements }
```

- `for item in values where condition { expression }` skips elements whose
  `Bool` condition is false, so one loop both filters and maps. The limit still
  counts every element of the input array.
- When the loop's array type is known from context, the body is typed as its
  element, so it may be a record literal:
  `let rows: Row[] = for w in words { {name: w} }`.
- `for` is a functional map over an array and returns the collected body
  results. A loop MAY be written `for item in values limit N { ... }`, with N
  from 1 through 1,000,000; execution then fails before the first iteration
  if the array is longer than N. A loop without `limit` has no size of its
  own.
- `for at, item in values { ... }` also gives the place of each item, a
  Number counted from 0. With `where`, it is the place in `values`, not
  among the items kept.
- `for i in a to b` counts the whole numbers from `a` through `b`, and
  `for i in a until b` stops before `b`. They are the Number methods
  `a.to(b)` and `a.until(b)`, which give a `Number[]`; an end below the start
  gives an empty array, a bound that is not whole fails the run, and so does a
  range of more than 1,000,000 numbers.
- `repeat` takes a whole-number literal from 1 through 1,000,000 or any
  `Number` expression, and returns the final body result. A count that is
  negative or not whole fails the run.
- `while condition { ... }` runs its body for as long as the `Bool` condition
  holds, testing it before every pass. It is a statement; `break` and
  `continue` work inside it.
- Every pass through a `for`, `repeat`, or `while` body is counted against the
  run's loop budget (`max_loop_iterations`, 1,000,000 unless the host sets
  it). A run that reaches it stops with a `budget` error, so a loop that would
  never end is always stopped.
- `name += value`, `-=`, `*=`, and `/=` are `name = name + value` and so on.
  `items[i] = value` gives the `var` a new array with that position replaced,
  and `entries["key"] = value` a new map with that entry set; they are
  `items = items.set(key: i, value: value)`. Compound forms combine:
  `counts[i] += 1`. The target MUST be a `var`. A position outside the array
  fails the run. No value is ever changed in place: another name holding the
  old array still sees the old array.
- `break` and `continue` are supported only inside these loop bodies. A break
  returns the results collected so far from `for`; `repeat` returns its latest
  completed result or `Null`.
- Each iteration gets a child lexical scope. An outer `var` remains assignable.

## Models

```kosika
model reader {
  input: Question
  output: Answer
  deployment: "local-model"
  parameters: {
    temperature: 0.2
    max_output_tokens: 512
    top_p: 1
    frequency_penalty: 0
    presence_penalty: 0
    stop: ["END"]
  }
}
```

`input` and `output` are required record types. `deployment` and `parameters`
are optional. Supported parameter bounds:

- `temperature`: 0 through 2.
- `max_output_tokens`: 1 through 1,000,000.
- `top_p`: 0 through 1.
- `frequency_penalty` and `presence_penalty`: -2 through 2.
- `stop`: at most four unique non-empty strings, each at most 256 characters.

A model declaration describes a typed call; it does not create a provider.
The host MUST supply a binding for each model reachable from the selected
workflow before execution. A direct `use_model` call sends the input record to
that provider and accepts only a complete, strict JSON result matching the
declared output. The output MAY be a record or a declared `choice`; a choice
answer MUST name exactly one alternative and carry exactly that alternative's
fields, and the step's type is the choice. A model that answers with a choice
cannot be asked `with evidence`, because the evidence field would sit beside
an alternative rather than in a record.

`output: NAME as text` declares a model that answers in plain text. NAME
MUST be a record with exactly one field, of type Text, so a choice cannot be
asked for as plain text. The model is asked
for the text alone, not JSON; when the answer holds one fenced code block,
the lines inside it are the text, and otherwise the whole answer, trimmed.
That text is the field's value. A small model writes a whole file far
better as itself than escaped inside a JSON string. The trace keeps the
answer as the model gave it, marked `plain`, and replay reads it the same
way. A test scripts such a model with its record, `answers writer:
[{text: "..."}]`, and the model is taken to have said that field's text.

`instructions: [task, menu]` names Text fields of the input that are the
model's instructions rather than its question:

```kosika
record Ask { task: Text menu: Text ask: Text }

model picker {
  input: Ask
  output: Pick
  instructions: [task, menu]
}
```

They are sent at the start of the system message, in the order named, each as
plain text with a blank line after it. The user message is what is left: one Text
field as it is, anything else as a JSON object. Without `instructions` the
whole input is one JSON object in the user message. Each name MUST be a
different Text field of the input, and at least one field MUST be left. The
answer is checked in the same way, and the trace keeps the whole input. The
fields named are trusted as instructions, so text from a stranger, such as a
web page, belongs in the question. A thinking step that uses the model has an
input of its own and ignores `instructions`.

### General models and thinking steps

`model name`, with no body or with only `deployment` and `parameters`, declares
a general model. Its input is the built-in record `Prompt {text: Text}` and its
output `Reply {text: Text}`, so `use_model name(text: "...")` asks it directly.

A thinking step is a workflow step that asks a model and binds a typed answer:

```ebnf
think = "classify"  expression "into" expression [ "using" identifier ]
      | "extract"   identifier "from" expression [ "using" identifier ]
      | "summarize" expression                   [ "using" identifier ]
      | "decide"    expression "given" expression [ "using" identifier ] ;
```

| Step | Operands | Result record |
| --- | --- | --- |
| `classify text into choices` | `Text`, `Text[]` | `Choice {label: Text, confidence: Number}` |
| `extract Record from text` | a declared record, `Text` | that record |
| `summarize text` | `Text` | `Summary {text: Text}` |
| `decide question given text` | `Text`, `Text` | `Decision {answer: Bool, confidence: Number, reason: Text}` |

- `using name` selects a declared model. It MAY be omitted when the program
  declares exactly one model, or marks exactly one with `default model name`;
  the step then uses that model. Marking more than one model as default is an
  error.
- A step that ends `vote N` MAY list several models, `using a, b, c`. They
  take turns answering: the first ballot asks `a`, the second `b`, and so on,
  starting again from `a` when the list is shorter than N. Agreement is then
  between different models. Listing several models without `vote`, or the
  same model twice, is an error, and so is a fallback that lists several.
- A model name such as `cheap` says nothing about which real model answers.
  Whoever runs the program decides that, one declared model at a time.
- A thinking step is lowered to an ordinary typed model call before checking,
  against a generated model named `<model>/<verb>` (or
  `<model>/extract/<Record>`). The generated model uses the host binding,
  deployment, and parameters of the declared model; it has no binding of its
  own, so a thinking step grants nothing a `use_model` call would not.
- Beyond its record shape, a `classify` answer MUST carry a label that is one
  of the given choices, and `classify` and `decide` answers MUST carry a
  confidence from 0 through 1. Any other answer fails the run. A confidence is
  the model's own estimate, not a measured probability.
- The result records, `Prompt`, and `Reply` are built in and added only to
  programs that use them. A program MAY declare a record with one of those
  names only with identical fields.
- A model answer that leaves out a field is read as if the field were `null`
  when the field's type allows it (`T?`), including inside an optional nested
  record and in the evidence of an `extract`. A field that must hold a value
  is never filled in; leaving it out is an invalid answer. This applies to
  `use_model` and to every thinking step.
- A thinking step is a step, not an expression: it cannot appear inside a `fn`.
- Budgets, traces, and replay treat a thinking step as one model call.
- `classify`, `extract`, and `decide` MAY end `with evidence`, written before
  any `using`: `extract Invoice from ticket.text with evidence`. The model is
  then asked for quotes as well as its answer, and every quote MUST appear in
  the text the step was given. Matching ignores letter case, runs of
  whitespace, and straight versus curly quotation marks; a paraphrase is not
  a quote. What must be quoted:
  - `extract`: one quote for each field the model fills. A field left `null`
    or empty needs none, so fields that may be missing SHOULD be optional.
  - `classify`: at least one quote.
  - `decide`: at least one quote for a `true` answer; a `false` answer may
    have none.
  An answer whose evidence is missing or not found fails the step like any
  other broken answer, so an `otherwise` fallback runs. The step's value is
  the plain record; the quotes are kept in the trace, and replay checks them
  again against the recorded input. `summarize` cannot give evidence, and
  neither can `extract` into a record with its own field named `evidence`.
- Evidence proves the quoted words were in the input. It does not prove that
  they support the answer.
- A model step (`use_model` or a thinking step) MAY be followed by `retry N`,
  with N from 1 to 5, written after the call and before any `otherwise`:
  `label = classify t.text into ["a", "b"] with evidence retry 2 otherwise f(t)`.
  When the model's answer is rejected (it is not valid for the record, breaks
  a thinking-step guarantee, or lacks evidence), the model is asked again and
  shown its rejected answer and the reason, up to N more times. Only a
  rejected answer is retried; a provider failure is not. Every attempt counts
  as a model call for the limits. When the retries are used up, the step
  fails as it would have, so its `otherwise` runs. Rejected answers and their
  reasons are kept in the trace.

- A text literal written `f"..."`, with `f` directly before the opening
  quotation mark, is a template. Each `{expression}` in it is replaced by
  the value of that expression, which MUST be Text or a Number. `{{` and
  `}}` stand for one brace. It means exactly the same as joining the parts
  with `+`, and a program written either way has the same hash. An
  expression in braces MAY hold braces and quoted text of its own, with each
  quotation mark written `\"`: `f"{if n == 1 { \"one\" } else { \"more\" }}"`.

- A workflow step MAY be `NAME = now` or `NAME = random LOW to HIGH`. `now`
  gives the built-in record `Moment {date: Text, time: Text, weekday: Text,
  year, month, day, hour, minute, epoch: Number}` in the host's local time.
  `random` gives `RandomNumber {value: Number}`, a whole number from LOW to
  HIGH inclusive; both MUST be whole numbers with LOW not above HIGH. Each
  is recorded in the trace as a read-only tool call (`clock_now`,
  `random_number`), so replay reads the recorded value. Neither needs a
  host grant. They MUST NOT appear inside a `fn`. A program that uses
  neither is unchanged and keeps its hash.

- `fail TEXT` MAY appear wherever an expression may, where TEXT is a text
  literal or an `f"..."` template. It never yields a value and stops
  evaluation with that reason. `try { BODY } otherwise { OTHER }` yields
  BODY's value, or OTHER's when BODY fails; `otherwise NAME { OTHER }` binds
  the reason as Text. `try { BODY } retry N otherwise { OTHER }` evaluates
  BODY up to N more times first. BODY and OTHER MUST have the same type.
  What BODY recorded before failing is not kept in the trace. A failure of
  the limits (budget, deadline, cancellation) MUST NOT be caught. A failure
  that no `try` takes fails the workflow step, where the step's `otherwise`
  applies as for any failure.

- A step MAY be a plain value, worked out by code: `count = before + 1`,
  `big = if count > 3 { true } else { false }`, `tally = {count: count}`.
  A call followed by more of an expression on its line, as `shout =
  base(m) + 1`, is a value too. Its type is, in this order: the type
  written out, `typed: Tally = {count: n}`; the type of the value itself;
  the parameter (of a function or a workflow) or tool input field it is
  handed to whole by a later step, as `kept = keep(tally)` or `call
  fuller(study, first)`, matched as the checker matches arguments; or, for the last step, the workflow's result
  type. A record value MAY separate its fields with spaces instead of
  commas, as a record's declaration does: `{text: t count: n}`. A value
  whose type none of these tells is a check error (`check/value-step`)
  that says to write the type out. A fault inside the value, as `n + "x"`
  or an unknown name, is reported as that fault.
- A value MAY also be written where a step expects a call, after
  `otherwise` and as a branch of a step's `match`:
  `hits = execute hands.search(q) otherwise {matches: []}` and
  `case _ { {answer: "", quote: ""} }`. The value has the result type of
  the step's call (for a `match`, of its first branch that is a call) and
  is checked against it.
- Every such value MAY use the workflow's parameters and the steps before
  its own; it MUST NOT use its own step or a later one. It stands for a
  call of a generated function named `WORKFLOW$STEP$value`,
  `WORKFLOW$STEP$otherwise` or `WORKFLOW$STEP$caseN`, which takes the
  names the value uses as its parameters and returns the value, so traces
  and replay treat it as any function step. A check error about a value
  beside a call names the step and where the value stands, not the
  generated name.

- A `record` MAY contain functions: `fn NAME(self, parameters) -> Type`. The
  first parameter MUST be written `self` and has the record's type. The
  function is called as `VALUE.NAME(arguments)` on a value of that record
  and is otherwise an ordinary function, named `Record$NAME`. NAME MUST NOT
  equal a field of the record, MUST NOT be `get`, `has`, `set`, `remove`,
  `keys`, `values` or `length`, and two records with exactly the same field
  names MUST NOT both declare the same NAME. There is no inheritance: a
  record uses another's functions only by borrowing them by name, below. A
  record with no functions is unchanged and keeps its hash.

- A `record` MAY contain `borrow NAME, ... from OTHER`. Each NAME MUST be a
  function of the record OTHER, written there or itself borrowed. The record
  then has that function as if its body were written in the record: `self` is
  the record, a result of type OTHER (or `OTHER?`, `OTHER[]`, `OTHER{}`) is
  the record instead, and every other type stays as written. The body MUST
  check there, so the record needs the fields and functions it uses. Fields
  are never borrowed. A record MUST NOT borrow a NAME it declares or already
  borrows, and a function with functions inside it cannot be borrowed yet.
  Two records with the same field names MAY borrow one function that a
  single record wrote. The two records are not otherwise related; to take
  either, use a shape.

- A record literal MAY begin with `..BASE`, as in `{..task, done: true}`.
  BASE MUST be a record. The value is a copy of BASE with the named
  fields replaced; BASE is unchanged. Each named field MUST be a field of
  BASE's record with a value of its type, and MUST be named once. The
  type of the whole is BASE's record, so no annotation is needed.

- A workflow step MAY be `read file PATH`, `list files PATH`,
  `write file PATH with TEXT`, or `fetch URL`. Each stands for a call to a
  built-in `system "files"` or `system "web"` tool (`file_read`, `file_list`,
  `file_write`, `web_fetch`) with built-in records `FileContent {text}`,
  `FileNames {names}`, `FileSaved {bytes}` and `WebPage {url, title, text}`.
  All the rules of those tools apply: the host MUST grant the folder or
  site, and `write file` is an `execute` tool, so its workflow MUST say
  `require approval`. They MUST NOT appear inside a `fn`.

- A workflow MAY contain `parallel { STEPS }`, where each of STEPS is a
  step written `NAME = CALL`. A step in the block MUST NOT use the name of
  another step in the same block, and MUST NOT be a `match` step, a
  workflow call, an `ask`, a memory or board step, or a tool whose access
  is `execute`. An implementation MAY begin the model calls and read-only
  tool calls of the block at the same time, and both engines begin the
  model calls (proposal 3, `docs/proposals/0003-parallel-for-real.md`); the
  reference also begins read-only tool calls. A call is begun early only
  when its model is not one that answers in order, as a test's scripted
  answers do, and its step does not learn or vote; the others ask when
  their turn comes. Everything else about each
  step (its events, the step budget, the session, `otherwise`) happens in
  written order, and the trace MUST be the one that running the steps in
  written order produces. A workflow with no `parallel` block is unchanged
  and keeps its hash.

- A step MAY be made once for each item of a list (proposal 1,
  `docs/proposals/0001-workflow-for.md`):

  ```kosika
  done = for s in plan.steps limit 4 {
    match s.tool {
      case "calc" { call do_calc(work_of(ask, s, done)) }
      case _ { skip(s) }
    }
  }
  ```

  ```ebnf
  step |= identifier [ ":" type ] "=" "for" identifier "in" expression
          "limit" number "{" ( call-with-endings | match-of-calls ) "}" ;
  ```

  The braces hold exactly what may follow `=` in a one-line step: one call
  with its `verify`, `vote`, `retry`, `escalate` and `otherwise`, or a
  `match` of calls. When the braces hold only a value, the line is the
  ordinary `for` expression of a value step. The rules:
  - `limit N`, N from 1 through 1000, MUST be written
    (`Step 'done' needs a bound`). It is the most passes the step may make,
    so every call a run can make is known before it starts. A list longer
    than N fails the run before the first pass, with a message saying to
    raise the limit or pass `.slice(0, N)`.
  - The expression after `in` MUST be a list. The item's name MUST NOT be a
    name already in scope.
  - Inside the braces, the item has its name and the step's own name holds
    the results of the passes made before this one, a `T[]` where `T` is
    the type of the call: the first pass sees `[]`. After the step, its
    name holds every pass's result, in order, and the item is gone.
  - Each pass is an ordinary step named `NAME[i]`, from `NAME[0]`: it has
    its own `step_start`, call and `step_complete` events, counts against
    the step budget, and is resumed and replayed like any step. An
    `otherwise` stands in for the one pass that failed. No pass is made
    for an empty list, and the name then holds `[]`.
  - A `for` step MUST NOT be a workflow's last step, since it gives a list,
    and MUST NOT be written in a `parallel` block, since its passes are made
    in order.

- A model step MAY be followed by `verify CHECK(arguments)`, written after
  the call and before any `vote` or `retry`:
  `found = use_model reader(p.text) verify proven(found, hits) retry 1`.
  CHECK MUST be a function declared in the program that returns Text. Its
  arguments may use the step's own name, which holds the model's answer, and
  the values of earlier steps. It is called on every answer that is
  otherwise acceptable. A result other than `""` rejects the answer with
  that text as the reason, exactly as a malformed answer is rejected, so
  `retry` and `otherwise` apply unchanged. The check of the accepted answer
  is kept in the trace, and replay requires it to be well formed and to
  have returned `""`. A `match` step and a step that is not a model step
  MUST NOT have `verify`.

- A model step MAY be followed by `escalate NAME`, written after any
  `retry` and before any `otherwise`:
  `found = use_model reader(p.text) verify proven(found, hits) escalate strong`.
  NAME MUST be a model declared in the program other than the one the step
  asks. When every answer of the step's own model has been rejected, the
  same question, with the same record, `verify`, and `retry`, is asked of
  the model bound to NAME. Only rejected answers escalate; a provider
  failure does not. If that model's answers are rejected too, the step
  fails as it would have, so its `otherwise` runs. The trace records that
  the step escalated, to which name, and why. A voting step and a step
  that is not a model step MUST NOT have `escalate`. The model bound to
  NAME must be granted before the run starts.

- A model step MAY be followed by `learn`, or `learn by EXPRESSION`, written
  after any `escalate` and before any `otherwise`:
  `reply = use_model voice(p.text) retry 1 learn by msg.text otherwise f(msg)`.
  A step MAY be written `learn near`, or `learn near by EXPRESSION`, to
  answer a question that reads differently from one already answered: the
  same words in another order, nearly the same words, or, when an embedding
  model is granted, other words that mean the same. A near step answers
  only from answers kept for the same inputs, and never a question carrying
  other figures (`+15` for `-15`) or other words in capitals (`US` for
  `us`). Without `near`, only the same question with the same inputs is
  answered from a lesson.
  The step keeps every answer its model gave and the program accepted, with
  the question it answered: the Text of `EXPRESSION` (which MUST be Text),
  or else the text the model was given. Before asking the model, the step
  answers from what it kept when:
  - the same question was asked before, ignoring case and punctuation;
  - nearly all the words of the question are those of one asked before;
  - it is a `classify` or `decide` step with at least six kept answers, and
    the ones whose questions are most like this one agree on one answer.
    That answer's `confidence` is how much they agree.
  Otherwise the model is asked, and its accepted answer is kept. A step that
  learns MAY run with its model not granted: it answers what it has learned,
  and anything else fails as an unreachable model fails, so its `otherwise`
  runs. Lessons are kept only where the host keeps memory (`--memory FOLDER`,
  or the agent's memory folder in Studio), one readable JSON file per step,
  and they start again when the step's model declaration changes. Without a
  memory folder the step is an ordinary model step. An answer given from a
  lesson is recorded in the trace as the model's answer, with `learned`
  saying how it was found, so the run replays the same. A step that is not
  a model step, or whose answers carry `with evidence`, MUST NOT learn.
  `kosika-native` does not run steps that learn yet.

- A program MAY contain `eval "name" { ... }` blocks, written exactly like
  `test` blocks. An eval's models are not scripted: it MUST NOT give
  `answers` for a declared model, and MAY give them for read-only tools.
  `kosika test` does not run evals. `kosika measure FILE --model NAME` runs
  each eval on each named model and reports how many runs passed.
  `--repeat N` runs each eval N times, and `--min-rate 0.8` makes the command
  end with exit code 1 when any model passes a smaller share than that, so a
  pass rate can gate a script. Evals,
  like tests, are not part of the program hash.

- A model step MAY be followed by `vote N`, with N one of 3, 5, 7, or 9,
  written after the call and before any `retry`:
  `label = classify t.text into ["a", "b"] vote 3 retry 1 otherwise f(t)`.
  The model is asked N times, and the step succeeds only when more than half
  of the N answers agree. Two answers agree when they give the same label
  (`classify`), the same answer (`decide`), or the same whole record
  (`extract`, `use_model`). `summarize` cannot vote. The step's value is the
  first answer on the winning side. An answer that is rejected, after its own
  retries, is a vote for nothing. Without a majority the step fails like any
  broken answer, so its `otherwise` runs. Every ask counts as a model call,
  and the tally is kept in the trace.
- Voting only helps when the answers can differ. A model run with no
  randomness gives the same answer every time, and N agreeing copies of one
  answer prove nothing.

### Choosing between calls

A one-line step MAY make one of several calls, chosen by a value:

```kosika
said = match kind.label {
  case "game" { call game(msg) }
  case "note" { call note(msg) }
  case _ { call chat(msg) }
}
```

- The subject MUST be `Text`, `Number`, or `Bool`. Each `case` holds a text,
  number, or `true`/`false` literal and exactly one call of any step kind,
  or a value (see above). The last case MUST be `case _`, and no value may
  appear twice.
- A step `match` whose cases are all values, with no call, is not a choice
  of calls: it is a plain value step, an ordinary `match` expression, as
  `size = match count { case 1 { "tiny" } case _ { "some" } }`.
- Exactly one call is made. Every branch MUST return the same type, which is
  the step's type.
- Every branch is authorized before the run starts, as if each were its own
  step, so a missing model, tool, or memory grant is refused up front
  whichever branch would be taken.
- A branch MUST NOT be a tool whose access is `execute`, and a branch takes
  no `vote`, `retry`, or `otherwise` of its own. Put such a step in a
  workflow and `call` it from the branch.
- A workflow that may reach an `execute` tool, directly or through a `call`,
  MUST state `require approval`. When the tool is reached only through a
  branch, a run with no approval session is allowed to start, because it may
  never take that branch; if it does take it, the call is refused there. A
  tool whose access is `execute` never runs without an approval for that
  exact call, whatever path led to it.

A step MAY also choose its call with `if` (proposal 7,
`docs/proposals/0007-workflow-if.md`):

```kosika
more = if hit.found { finish from_cache(hit) } else { use_model thinker(ask) }
said = if size == 0 { finish {text: "nothing asked"} } else if size < 4 { short(ask) } else { call long(ask) }
```

```ebnf
step   |= identifier "=" "if" expression branch
          { "else" "if" expression branch } "else" branch ;
branch  = "{" [ "finish" ] ( call | expression ) "}" ;
```

- An `if` step is a `match` step on its condition: `case true` and
  `case _`. With `else if` it matches the place of the first condition that
  holds. Everything said above of a `match` step holds for it, and its trace
  is a `match` step's.
- It MUST have an `else` (`parse/if-step-else`), because a step always makes
  one call or gives one value. An `if` whose branches are all values, with
  no `finish`, is the ordinary `if` of a value step.

A branch of an `if` or `match` step MAY begin with `finish`. When that
branch is taken, its call is made as the step's call and its result is what
the workflow returns; the steps after it are not made. `finish(x)`, with a
parenthesis right after it, is still a call of a function named `finish`.

- A finishing branch MUST give the workflow's own type, and the other
  branches give the step's type, as before (`check/finish`).
- At least one branch MUST go on: a step that always finishes is the last
  step written another way.
- `finish` MUST NOT be written in a `for` step; decide in an `if` step
  after it. (A branching step is never in a `parallel` block.)
- The trace of a run that finished early ends with that step's events and
  `run_complete`; it is replayed like any other, on either engine.

### Steps that remember

```kosika
step read_chapter(chapter: Chapter) -> Notes {
  notes = use_model reader(title: chapter.title, body: chapter.body)
}

workflow read_book(book: Book) -> Reading {
  read = for c in book.chapters limit 50 { call read_chapter(c) }
  out  = join(read)
}
```

```ebnf
declaration |= "step" identifier "(" [ parameters ] ")" "->" type workflow_body ;
```

- A `step` is a workflow whose result is remembered. Its body is a
  workflow's, and it is made with `call`, as a workflow is. Writing
  `read_chapter(c)` without `call` is refused, and the message says to add
  it (`check/unknown-function`). A `fn` cannot make one: a `fn` stays pure.
  Steps and workflows share one set of names.
- Within one run, a second `call` of the same step with the same inputs
  makes no calls of its own. It gives the first call's result. This holds
  for every workflow the run reaches. Other inputs make the step again.
- A run given a memory folder (`run --memory FOLDER`) keeps each result in
  `FOLDER/steps`, one JSON file each with the step's name, its inputs, its
  result and the trace of the call that made it. A later run of the same
  program gives that result again without making the step. The file is
  named by the SHA-256 of `{"inputs", "program", "step"}` in sorted,
  compact JSON, `program` being the program's identity. Both engines name
  it alike, so each reads what the other kept.
- A result is kept for the program that made it. A change to any file of
  the program means nothing kept before is used, because a step's result
  depends on everything it reaches, not only its own lines. A kept result
  that no longer fits the step's type is made again.
- A step that is made again only because nothing was kept is not a
  different program: it asks its models and uses its tools as a workflow
  would, under the same budgets and approvals. A reused call takes no
  model or tool call from the budget.
- The trace of a reused call is a workflow call whose `workflow_call` and
  `workflow_return` carry `"reused": true`. The return holds the trace of
  the call that made the result, so the run replays on either engine like
  any other.
- The folder belongs to whoever runs the program, and so does the choice of
  models: a result kept with one model is given again under another. Use a
  folder for each, or clear `FOLDER/steps`, to have the steps made again.

### Budgets

A workflow MAY declare ceilings on its own run:

```kosika
workflow main(ticket: Ticket) -> Routing {
  budget 6 model calls, 30 seconds
  label = classify ticket.text into ["billing", "bug"] retry 2
  ...
}
```

- The kinds are `model calls`, `tool calls` (whole numbers from 1 to
  1,000,000), `tokens` (a whole number from 1 to 100,000,000) and `seconds`
  (above 0, at most 86,400). Each MAY appear once.
- `tokens` counts what the models report using, prompt and answer together,
  over the whole run. The run stops with a `budget` error once the total passes
  the limit, so it can pass it by at most the one answer that crosses it. A
  model that does not report its usage stops the run with a `usage_unknown`
  error, because a limit that cannot be counted is not a limit. Tokens are not
  money: Kosika does not price them. A run with no `tokens` budget never
  needs the usage. The count is kept in memory for the run; a run resumed from
  a journal starts counting again. Both engines read the usage the same way:
  an OpenAI-style `usage` (`total_tokens`, else `prompt_tokens` plus
  `completion_tokens`) or Ollama's `prompt_eval_count` plus `eval_count`.
- The budget of the workflow being run applies to the whole run, including
  every retry and every workflow it reaches through `call`. A called
  workflow's own budget is not applied.
- A budget only tightens. Whoever runs the program keeps every limit they
  set, and the stricter of the two applies.
- A run that reaches its budget stops with a `budget` or `deadline` error.
  This is not a failed step: `otherwise` does not catch it.

### Memory

A program keeps facts between runs in a declared memory.

```kosika
memory customers of History

workflow main(ticket: Ticket) -> Reply {
  known   = recall customers under ticket.customer
  history = updated(known, ticket)
  saved   = remember history in customers under ticket.customer
  ...
}
```

- `memory NAME of Record` declares a memory that holds records of one type,
  each under a `Text` key.
- `recall NAME under key` gives the record `<Name>Recalled {found: Bool,
  value: Record?}`, where `<Name>` is the memory's name with a capital letter
  (`customers` gives `CustomersRecalled`).
- `remember value in NAME under key` stores the record, replacing what was
  under that key, and gives `MemorySaved {key: Text, entries: Number}`. The
  value MUST be the memory's record. A key has 1 to 200 characters and a
  memory holds at most 10,000 entries.
- `recall NAME like text` gives `<Name>Like {matches: <Name>Match[], by:
  Text}`, the entries nearest to the text, nearest first, at most 10, each
  `<Name>Match {key: Text, value: Record, score: Number}`; of two as near,
  the one kept first. An entry is read as its key and the text in its
  record, field by field in name order. With an embedding model granted
  (`--embed-model`), `score` is nearness of meaning, -1 to 1, rounded to
  four places, and `by` is `"meaning"`; at most 400 entries not seen before
  are sent to the model in one recall. Without one, as in a test, `score`
  is the share of their words in common, 0 to 1, entries sharing none are
  left out, and `by` is `"words"`. The two scales differ, so a program
  that keeps a threshold reads `by`.
- All three are workflow steps. A memory MUST be declared in the module
  that uses it.
- A memory is lowered to two read-only tools, `remember_NAME` and
  `recall_NAME`, and a third, `like_NAME`, only in a program that recalls
  by likeness, used through a generated agent named `memory`, so traces,
  replay, limits, and the mind map treat it like any other tool. Replay uses
  what the trace recorded and never the store.
- Declaring a memory grants nothing. Whoever runs the program names the
  folder that holds it, `kosika run --memory FOLDER`, and each memory is one
  JSON file there. Without the grant, a program that uses memory is refused
  before it starts. A memory write needs no approval: it can only change the
  program's own typed records in the folder the runner set aside.
- A test in the language gets empty memories of its own, kept only for that
  test.

### Boards

The agents of one run leave messages for each other on a declared board.

```kosika
board desk of Remark

workflow refine(brief: Brief) -> Outcome {
  before = read desk
  ...
  posted = post said to desk as writer
}
```

- `board NAME of Record` declares a board whose messages are records of one
  type.
- `post value to NAME as AGENT` appends one message and gives
  `BoardPosted {posts: Number}`. `AGENT` MUST be a declared agent, and the
  value MUST be the board's record.
- `read NAME` gives `<Name>Board {posts: <Name>Post[]}`, oldest first, where
  each `<Name>Post` is `{author: Text, body: Record}`.
- A board lives for one run and starts empty. In a swarm run it lives for the
  whole run, so a later round reads what an earlier round posted. It holds at
  most 1,000 posts.
- A board needs no grant: it reaches nothing outside the run. It is lowered
  to two read-only tools, `post_NAME` and `read_NAME`, used through a
  generated agent named `board`, so every post and read is in the trace and
  replays.
- The author of a post is what the step says. It records who the program
  says spoke; it does not prove which model produced the words.

### Tests

A program MAY hold tests beside the code they exercise. `kosika test FILE`
runs them.

```kosika
test "a double charge goes to billing" {
  answers assistant: [{label: "billing", confidence: 0.9}, {text: "Charged twice."}]
  ticket: Ticket = {text: "My card was charged twice."}
  result = main(ticket)
  expect result.queue == "billing"
}
```

- `answers NAME: [record, ...]` gives the answers a declared model, or a
  tool whose access is `observe`, returns in the order it is asked. A test
  never calls a real model or tool. Anything asked with no answer left fails
  the test, and so does an answer that was never asked for. A tool whose
  access is `execute` cannot be scripted.
- `name = expression` binds a value; `name: Type = expression` gives it a
  type, which a record literal needs. The expression MAY call a function, or
  run a workflow by calling it like a function, with the workflow's
  parameters as arguments.
- `expect expression` MUST be a `Bool` and passes when it is `true`. A failed
  comparison reports the value of each side.
- A test stops at its first failure. A run that fails inside a test fails the
  test with the run's own message.
- Tests are not part of the program that runs. They are left out of the
  program hash, so adding or changing a test never changes a trace or an
  approval.
- Tests are checked with the program: a wrong name or type inside a test is
  a check error (`check/test`).
- `kosika test FILE` prints one line per test and exits 0 only if all pass;
  `--only NAME` runs one test and `--json` prints the results as JSON.
- `kosika test FILE` runs the tests written in FILE. Tests in the files it
  imports run only with `--with-imports`; without it, the report ends with
  how many were left out. Both engines do the same, and the conformance
  suite runs with `--with-imports`.

## Tools and capabilities

```kosika
tool inspect_disk {
  source mcp "local_stdio"
  operation: "inspect_disk"
  access: observe
  input: DiskRequest
  output: DiskResult
}

agent reviewer {
  model: reader
  can: [inspect_disk]
  cannot: []
  instructions: "Inspect only the requested disk."
  max_steps: 8
  max_tool_calls: 256
  max_model_calls: 64
  deadline_seconds: 30
}
```

Tools require `source`, `operation`, `access`, and an output record or
declared `choice`. Input is optional and is a record; an omitted input is an
empty closed record. Supported access labels
are `observe`, `analyze`, `prepare`, and `execute`. Only `execute` has special
runtime approval semantics in `0.1.0`; the host remains responsible for making
its bound operation match the declared effect class.

`agent.can` is the enforced tool allow-list. Every listed capability MUST name
a declared tool. `agent.cannot` records explicit denial and MUST NOT overlap
`can`; it does not widen authority. An agent used by `ask` MUST name a declared
model. Its provider sees only tools in `can`.

Agent defaults and bounds:

| Field | Default | Allowed |
| --- | ---: | ---: |
| `max_steps` | 8 | 1–64 |
| `max_tool_calls` | 256 | 1–1,000,000 |
| `max_model_calls` | 64 | 1–1,000,000 |
| `deadline_seconds` | none | greater than 0 and at most 86,400 |
| `plan` | not set | `first` or `off` |
| `check` | not set | the name of a function of the program |

An agent plans first when it says `plan: first`, and does not when it says
`plan: off`. When `plan` is not set, an agent plans first if it names a model,
is granted at least one tool with `access: execute`, and has `max_steps` of at
least 2. An agent that says `plan: first` MUST meet those three conditions.

For an agent that plans first, every `execute` call its model requests in one
reply forms its plan. The host is asked once, with the whole ordered list of
tools and arguments, before any of them runs; the approval is bound to exactly
that list. The calls then run in order and stop at the first failure. An
`execute` call requested in a later reply MUST NOT run; the model is told so
as that call's result. When the step is resumed after approval the model's
earlier replies are replayed from the run's journal, not requested again.

If the output record of an agent's model has a field `did` of type
`Text[]`, the runtime MUST replace its value with the changes that ran in
that step: one entry for each `execute` tool call whose result was not an
error, in order, written as the tool name followed by the call's `path`
argument when it has one. Replay MUST recompute the list from the recorded
transcript and reject a trace whose `did` differs.

A host MAY supply skills to a run. Before an `ask` step the runtime selects
at most three: first the skills whose trigger words occur in the step's text
arguments, then any the agent's model names when shown the list of skills. A
name that is not a supplied skill is ignored. The selection is journaled, so
a resumed step uses the same skills. Selected skills are appended to the agent's system
text and listed in the `agent_call` trace event as `skills`, each with an `id`
and the reason it was selected. Skills MUST NOT change which tools an agent
can reach or what requires approval.

Before a plan is offered for approval the runtime reviews each planned call
that carries a text `path` and a text `text`. A plan with a problem is
returned to the model, as the result of each planned call, and nothing
runs; this happens at most twice. If the plan after that still has a problem, the approval request carries the
problems as `warnings`.

The runtime's own review says that a file would be empty, is written twice,
only repeats the request, or breaks a selected skill's check; and, for a
path ending `.py`, that the text is not valid Python, uses a name it never
defines or imports, or imports from another file of the plan or the folder
a name that file does not define.

An agent MAY add its own review with `check: NAME`. NAME MUST be a function
of the program declared as `fn NAME(request: Text, files: R[]) -> Text[]`,
where R is a record with exactly the fields `{path: Text, text: Text,
before: Text, exists: Bool}` (`check/plan-check`). It is called only for an
agent that plans first.
The function is given the text the agent was asked with and one R for each
planned call that carries a text `path` and a text `text`: `before` is the
file as it is now, read with a `system "files"` tool of operation `read`
that the agent can use and the host has bound, and `exists` is whether it
could be read. Each non-empty text the function returns is a problem, added
to the runtime's own. What was read for `before` is journaled, so a step
resumed after approval gives the function the same files, not the files the
plan has since written.

Declarations are requests for authority, never authority themselves. The host
MUST bind declared providers and tools explicitly. Bindings for undeclared
models or tools are rejected, and reachable capabilities are preflighted
before the first workflow step executes.

### System tools: shell and files

A tool whose source is `system` asks for access to the machine the program
runs on. It adds no new statement: it is a tool, used with `execute`.

```kosika
tool run_tests {
  source system "shell"
  operation: "python"
  access: execute
  input: ShellArguments
  output: ShellResult
}
```

| Source | `operation` | Input record | Output record |
| --- | --- | --- | --- |
| `system "shell"` | the one program to start | `{args: Text[]}` | `{exit_code: Number, stdout: Text, stderr: Text}` |
| `system "files"` | `read` | `{path: Text}` | `{text: Text}` |
| `system "files"` | `write` | `{path: Text, text: Text}` | `{bytes: Number}` |
| `system "files"` | `list` | `{path: Text}` | `{names: Text[]}` |
| `system "files"` | `search` | `{path: Text, query: Text}` | `{matches: Text[]}` |
| `system "files"` | `find` | `{path: Text, query: Text}` | `{matches: Text[]}` |
| `system "meaning"` | `near` | `{a: Text, b: Text}` | `{score: Number}` |
| `system "agents"` | `ask` | `{agent: Text, text: Text}` | `{ok: Bool, agent: Text, text: Text}` |
| `system "files"` | `write_all` | `{files: R[], note: Text}` | `{count: Number}` |
| `system "outside"` | `propose` | `{agent: Text, text: Text}` | `{ok: Bool, agent: Text, said: Text, files: R[]}` |
| `system "outside"` | `answer` | `{agent: Text, text: Text}` | `{ok: Bool, agent: Text, text: Text}` |
| `system "outside"` | `review` | `{agent: Text, text: Text, files: R[]}` | `{ok: Bool, agent: Text, said: Text}` |
| `system "kosika"` | `check_files` | `{text: Text, files: R[]}` | `{problems: Text[]}` |
| `system "services"` | `status` | none | `{services: Text[], paused: Text[], text: Text}` |
| `system "services"` | `pause` | `{name: Text}` | `{name: Text, paused: Bool}` |
| `system "services"` | `resume` | `{name: Text}` | `{name: Text, paused: Bool}` |
| `system "linux"` | `status` | none | `{distro: Text, kernel: Text, uptime: Text, load: Text, memory: Text, disk: Text, upgrades: Text, top: Text[]}` |
| `system "computer"` | `status` | none | `{name: Text, system: Text, cores: Number, memory: Text, disk: Text, uptime: Text}` |
| `system "db"` | `query` | `{sql: Text, values: Text[]}` | `{columns: Text[], rows: Text[][], more: Bool}` |
| `system "db"` | `rows` | `{sql: Text, values: Text[]}` | `{rows: R[], more: Bool}`, where every field of R is `Text`, `Number` or `Bool` |
| `system "db"` | `run` | `{sql: Text, values: Text[]}` | `{changed: Number}` |
| `system "web"` | `fetch` | `{url: Text}` | `{url: Text, title: Text, text: Text}` |
| `system "web"` | `fetch_from` | `{url: Text, start: Number}` | `{url: Text, title: Text, text: Text, next: Number}` |
| `system "log"` | `append` | `{path: Text, by: Text, entry: R}` | `{n: Number, hash: Text}` |
| `system "log"` | `read` | `{path: Text}` | `{rows: R[], ok: Bool, problem: Text}` |

- A system tool MUST declare `access: execute`, and its records MUST have
  exactly the fields above (`check/invalid-system-tool`). A workflow that
  executes one therefore MUST state `require approval`.
- Declaring a system tool grants nothing. The host binds files tools only when
  it grants a folder, shell tools only when it also allows shell, and db tools
  only when it names a database file (`--database FILE`). An
  unbound system tool fails the run before its first step.
- Every call needs its own approval for that exact tool and arguments, through
  the same session and ledger as any other `execute` tool.
- A shell tool starts only the program named in `operation`, with `args`
  passed as a list and never interpreted by a shell, inside the granted
  folder, for at most 180 seconds, with output cut at 64 KiB per stream.
- `search` gives the lines holding the query's words (a word is matched
  where a word begins, and a word of three letters or fewer must be the
  whole word) and `find` the lines
  nearest to it in meaning, each as `path:line: text`, best first. Both
  only read and MAY be declared `access: observe`. `find` gives at most
  12 lines, compares at most 4,000 lines of at least 12 characters, and
  is bound only when the host also grants an embedding model
  (`--embed-model NAME`, asked at `--embed-url`, else `--model-url`, else
  the local Ollama); otherwise it is unreachable like any ungranted
  tool. The host keeps what the embedding model returns for each line
  outside the granted folder, so searching never writes to the folder. At
  most 400 lines not seen before are sent to the embedding model in one
  call; a larger folder is covered over several calls.
- A `system "meaning"` tool with operation `near` gives how near two
  texts are in meaning, from -1 to 1, rounded to four places. It MAY be
  `access: observe`. It needs no folder and is bound only when the host
  grants an embedding model. What score counts as near depends on the
  embedding model, so the program chooses its own threshold.
- A `system "agents"` tool with operation `ask` hands `text` to another
  agent in the same folder and gives back what it said. It MAY be
  `access: observe`, because handing over grants nothing: the other agent
  runs as if the person had opened it, with its own tools, the host's same
  grants, and its own approvals, which the host shows as coming from that
  agent. `agent` names the other agent by its folder; an empty `agent`
  lets the host choose. `ok` is `false`, with the reason in `text`, when
  there is no such agent, the agent named is the one asking, an approval
  was refused, or the other agent did not finish. The other agent is not
  given this tool, so a request is handed on once and no further. It is
  bound only by a host that has a folder of agents (Studio and the Kosi
  pill); elsewhere it is unreachable like any ungranted tool. The time
  the other agent takes counts against the asking run's own deadline.
- In the two rows above that have `R[]`, R is any record of the program
  with exactly the fields `{path: Text, text: Text, before: Text, exists:
  Bool}`: a file by its path, its whole new text, the file as it is now,
  and whether it is there now.
- A `system "files"` tool with operation `write_all` writes every file of
  `files` to its `path` with its `text`, in order, and gives the number
  written. Every path is checked before any file is written, so a list
  with a path that is refused writes nothing. It MUST be `access:
  execute`: one approval covers exactly that list.
- A `system "outside"` tool with operation `propose` asks an outside
  command-line agent installed on the machine to do `text` in a copy of
  the granted folder, and gives back what it said and the files it changed
  or added there. The granted folder is not touched, so the tool MAY be
  `access: observe`; writing the files is a separate step. `agent` names
  the outside agent; an empty `agent` takes the first one allowed and
  installed. `ok` is `false`, with the reason in `said`, when none could
  be asked. A file it deleted, a file that is not text, and a file over
  1 MiB are not offered and are named in `said`. The host binds this tool
  only for the outside agents its owner allowed, and only when the granted
  folder is inside the one root the owner named for them; otherwise it is
  unreachable like any ungranted tool. What an outside agent reads leaves
  the machine. An outside agent that ends with an error gave no answer;
  when no agent was named, the next one allowed is asked. `agent` may be
  `not:NAME`, which means any allowed agent but that one. When the folder
  holds `.kos` files, or `text` speaks of Kosika, the guide to writing
  Kosika that ships with the language is added to what is asked.
- A `system "outside"` tool with operation `answer` puts `text`, a
  question, to an outside agent and gives back what it said as `text`.
  The agent is started in an empty folder and shown no file, so a host
  binds this tool whenever the owner has allowed an outside agent, with
  no folder granted. The words of the question go to the company that
  runs the agent. With `agent` empty, each allowed agent is tried in turn;
  `ok` is false, with the reason in `text`, when none answered.
- A `system "outside"` tool with operation `review` gives `files`, a
  proposed change, to an outside agent to read: in a copy of the granted
  folder each file is as it would be, and a folder `_before` holds each
  changed file as it is now. `said` is what the agent found. Nothing it
  edits is kept. It is bound and limited as `propose` is.
- The `note` of `write_all` is for the person who is asked to approve: the
  host shows it with the list of files. It changes nothing that is written.
- A `system "kosika"` tool with operation `check_files` gives what the
  engine itself finds wrong with files a program means to write, one text
  each: for a path ending `.py`, text that is not valid Python, a name
  used and never defined or imported, an import from another of the files
  of a name it does not define; for a path ending `.kos`, a file that does
  not check, or a test in it that fails. Kosika files are checked together,
  so one may import another; a file that imports one not among `files` is
  not judged. It reaches nothing, needs no grant, and MAY be `access:
  observe`. The same reading is given to an agent's plan before approval.
  `text` is what was asked for. A host that has skills for the program
  selects those whose trigger words occur in `text` and also reports each
  file that breaks one of their checks.
- When a host has skills for a program, the skills whose trigger words
  occur in the `text` of a `propose` call are added, as words, to what the
  outside agent is asked.
- A `system "db"` tool reaches the one database file the host names
  (`--database FILE`, see `kosika/database.py`); without it the tool is not
  bound. Every operation takes `sql`, one statement, and `values`, the values
  bound to its `?` placeholders in order; nothing else is ever part of the
  statement. `query` and `rows` open the file read-only and MAY be `access:
  observe`; neither creates the file, and a statement that would change the
  database is refused. `query` gives rows back as a grid of text (`columns`,
  then `rows`, one text per cell). `rows` gives the same answer as the
  program's own records: each column is mapped by name onto the field of that
  name in the row record the output declares, and a row that does not fit is
  refused, naming the row and the column — a cell the field cannot hold, or an
  absent value, because a field is never absent (say what to put there in the
  statement, with `coalesce`). Only `Text`, `Number` and `Bool` fields can be a
  row, so a grid that reads as text and a record that reads as a number are
  both available and a program states which it means. `run` opens the file
  read-write, creates it when it is not there, commits what it did, and gives
  `changed`, the rows changed (0 when the database does not count them, as for
  a table it created); it MUST be `access: execute`, so every call waits for
  the person's yes. In a grid each cell is text: a number is written as Kosika
  writes numbers, an absent value (`NULL`) is the empty text, and a blob is
  `<N bytes>`. `more` is true when the row limit cut the answer short, in
  either answer. At most 8 KiB of SQL, 100 values, 500 rows, 100 columns and
  4,000 characters per cell are taken, and one statement is stopped after 5
  seconds.  What a call returns is in the trace, so a replay needs no database:
  a run records the tables the granted file had when it began, and a replay
  puts the recorded statement back to SQLite against them with `explain`, which
  reads a statement without running it. A recorded statement that binds other
  values than were sent, or that changes the database under an operation that
  only looks, is refused; so is one that is more than one statement, and one
  SQLite cannot read at all. A statement naming a table or column the run did
  not record is left alone, since a run may have made one. A `run` records the
  approval it was given as well, so a replay can recompute that approval's hash
  and refuse a statement or values that are not the ones the person approved.
  A `store` (below) is what says which tables and columns the program means,
  and it is checked against the file before the first step.
  `kosika-native` does not read a `db` tool yet: it refuses the declaration by
  name rather than checking it. It refuses a `store` the same way.
- A `system "services"` tool reaches the owner's services (see
  `kosika/services.py`), in the one services file the host names
  (`--services FILE`); without it the tool is not bound. `status` takes no
  input and MAY be `access: observe`: `services` are the names of the
  services the file declares, in the order written; `paused` the sorted
  names in the paused list beside it (`FILE.paused.txt`); `text` the status
  the runner last wrote (`FILE.status.txt`), or `""`. `pause` and `resume`
  change only the paused list, which the runner reads before each run, so
  they MUST be `access: execute` and each needs the owner's yes. Naming a
  service the file does not declare fails the step.
- A `system "log"` tool keeps a Kosika log: typed, add-only JSON Lines in
  the granted folder, where R is any record of the program. Line 1 is a
  header, `{"kosika":"log","type":R,"fields":[...],"shape":S}`, S being the
  first 16 hex digits of the SHA-256 of `R{field:Type,...}` as declared.
  Each later line is a list: the entry's number from 1, when it was added
  (UTC, `YYYY-MM-DDTHH:MM:SSZ`), `by`, the SHA-256 of the line before, then
  R's fields in order. Records inside are written with sorted keys, whole
  numbers without a decimal point, text as itself (U+2028 and U+2029
  escaped). `append` checks the entry against R and refuses a log of another
  record or shape, or one whose chain is broken; it only adds, so it MAY be
  `access: observe`. `read` gives the entries checked and in order, and in
  `problem` the first line that was changed, removed or is not an R, with
  only the entries before it. Both engines write the same bytes.
  `python -m kosika.klog show FILE` prints a log as a table, or with
  `--named` as one named record per line.
- A `system "web"` tool reads one page from a site the host allows
  (`--allow-site HOST`) and MAY be `access: observe`. `fetch` gives the
  first 20,000 characters of the page's text. `fetch_from` gives the
  20,000 from character `start`, a whole number from 0, and `next`, where
  the part after it begins, or -1 when this part ends the page, so a
  program reads a long page, such as a paper, part by part. A page sent
  gzip-packed, although nothing asked for that, is unpacked first; the
  2 MiB limit is of the unpacked page.
- A `system "linux"` tool reads how the one Linux distribution the host
  names (`--linux NAME`, under WSL) is doing, and a `system "computer"`
  tool how this computer is doing (`--computer`). Both only look, by
  commands fixed in the host that the program does not choose; both MAY
  be `access: observe`. Without the grant they are not bound.
  `kosika-native` does not reach them yet.
- File paths are relative to the granted folder. A path that is absolute,
  contains `..`, or passes through a symlink is refused. Files are UTF-8 text
  of at most 1 MiB.
- This is not an operating-system sandbox. An approved program runs with the
  authority of the person who approved it.

### Stores: the tables a program means

```ebnf
store       = "store" identifier "at" string "{" { table } "}" ;
table       = "table" identifier "{" [ column { [","] column } ] "}" ;
column      = identifier ":" column-type ;
column-type = "Text" | "Number" | "Bool" ;
```

A store writes down the tables and columns a program means to use in one
database file, where a person and the checker can read them:

```kosika
store Ledger at "./notes.db" {
  table notes {
    id: Number
    title: Text
    done: Bool
  }
}
```

- The file is a quoted path beside the program: it MUST be relative, and two
  stores MUST NOT name the same file. A store grants nothing and reaches
  nothing; it does not create the file, and a program with no store still
  reaches a granted database through its `db` tools.
- A column is `Text`, `Number` or `Bool`, the same three a row record may
  hold. Nothing is declared twice, a table declares at least one column, and a
  column carries no default value: a store says what a column holds, not what
  happens when nothing is given, which belongs where the column is created.
- These words are checked with no file at all, by `kosika check`. Whether the
  file agrees is a preflight, before the first step of a run: the file MUST be
  the one the runner named with `--database`, and every declared table and
  column MUST be there.
  - A missing table or column is refused, naming the file, the table and the
    column, and saying what the file does have.
  - A column whose SQLite affinity is not what the declaration means is
    refused the same way. `Text` is `TEXT`. `Bool` is `INTEGER`, since a
    boolean is 0 or 1. `Number` may be `INTEGER`, `NUMERIC` or `REAL`, since
    all three give back a number.
  - A table or column the file has and the store does not mention is left
    alone: a store says what a program means, not everything a file holds.
- A run that declares a store and names no database is refused, rather than
  run with its promise unchecked. So `kosika check` passes a program whose
  tables are not there yet, and `kosika run` does not.
- `kosika db init FILE --from PROGRAM` writes the tables the program declares,
  printing what it will do first. A table that is not there is created, with
  `Text` columns as `TEXT`, `Number` as `INTEGER` and `Bool` as `INTEGER`. A
  table that is there is only read, so a missing column or one of another
  affinity is a refusal and nothing is written. `kosika db inspect FILE` says
  what is in a file — each table, its row count, each column's declared type
  and affinity — and, given `--from PROGRAM`, whether the store agrees.
- A store says nothing about keys, defaults, constraints or indexes, and
  `kosika db init` writes none of them. A column that needs one is made by
  hand, in a statement whose approval the trace holds. Migrations are not part
  of the language, and nothing here changes a column that holds rows.

### Host component contracts

`kosika.component/v1` is the supported host contract for binding a declared tool
to a local implementation artifact written in any language. It adds no new
Kosika syntax. A bound tool uses source `component:<component-id>`; its name,
operation, access label, generated input schema, and generated output schema MUST
exactly match the contract before execution.

The contract pins:

- semantic component version and tool identity;
- exact input and output JSON schemas;
- required effect and capability names;
- declared error codes and retryability;
- termination mode and deadline; and
- the relative implementation artifact, SHA-256 identity, and
  `json-stdio/v1` protocol.

The host MUST grant every contract effect and capability explicitly. It chooses
the runtime executable separately; the contract cannot grant one. Before each
call, the host verifies that the artifact remains inside the component root and
still matches its digest. Requests and responses are finite JSON objects,
limited to 1 MiB, and validated at both the component and Kosika tool
boundaries. Only declared component error codes are accepted. The v1
cancellation mode is `terminate`: the host kills a process that exceeds its
bounded deadline.

This contract verifies declaration alignment, host grants, bytes, protocol,
schemas, errors, and timeout behavior. It does not prove what arbitrary process
code does and is not an OS sandbox. Remote components, in-process native ABIs,
artifact signatures, and package distribution remain unsupported.

## Workflows

```ebnf
workflow = "workflow" identifier
           "(" [ record-parameter { "," record-parameter } ] ")"
           "->" record-type
           "{" { step } [ "require" "approval" ] "}" ;

step = "step" identifier "{"
       ( "let" identifier [ ":" type ] "=" call
         "return" identifier
       | "return" call )
       "}"
     | identifier [ ":" type ] "=" ( call [ "otherwise" call ]
                                   | expression ) ;       (* one-line step *)

call = identifier "(" named-arguments ")"                 (* function *)
     | "call" identifier "(" named-arguments ")"          (* workflow or step *)
     | "use_model" identifier "(" named-arguments ")"     (* model *)
     | "ask" identifier "(" named-arguments ")"           (* agent *)
     | "execute" identifier "." identifier
       "(" named-arguments ")" ;                           (* agent.tool *)
```

- A one-line step `name = call` is exactly
  `step name { let name = call  return name }`: the step and its result share
  the name and the result type is inferred. Both forms parse to the same tree.
- A call names every argument or none. Naming only some is rejected
  (`parse/unnamed-argument`). This applies to every call, including methods.
- Unnamed arguments are matched to the callee's parameters as follows:
  1. A single argument binds to the callee's only parameter, whatever the
     expression: `double(n + 1)`, `use_model assistant("hi")`,
     `words.join("-")`.
  2. If every argument is a bare variable or a field path whose last
     identifier is a parameter name, and together they name every parameter,
     they are matched by name: `route(refund, label)` is
     `route(refund: refund, label: label)` whatever the parameter order.
  3. Otherwise they are matched by position, and their count MUST equal the
     number of parameters: `gcd(48, 18)`, `text.slice(0, 3)`.
  Rule 2 precedes rule 3 so that same-named values written in another order
  are never silently swapped. A positional call and the equivalent named call
  are the same program.
- When the callee is a function value whose parameters are not known where
  the call is written, each unnamed argument takes its name from its own
  variable or field, and any other expression is rejected
  (`check/unnamed-argument`).
- An array literal with at least one item needs no type from its context when
  its items agree: `var items = [1, 2, 3]` is a `Number[]`. An empty literal
  needs one.
- A program with `fn main` and no `workflow main` is given the workflow
  `workflow main(<same parameters>) -> <same result> { result = main(...) }`,
  provided every parameter and the result are records.
- A step MAY name a fallback: `label = first(...) otherwise second(...)`.
  The long form takes `otherwise` after its call too. If the first call fails
  in a recoverable way, the step's partial events are discarded and the second
  call runs in its place; the step's `step_start` event then records
  `recovered_from` with the failure's type and message. Recoverable means a
  failure of the work itself: an unusable model answer, a failed or wrongly
  shaped tool result, or a run-time failure in a function. Budgets, deadlines,
  cancellation, missing approval, and missing host bindings are never
  recovered. Both calls MUST produce the same type, both are checked and
  authorized before the run starts, and neither may be an `access: execute`
  tool, because a failed action may still have happened.
- Workflow parameters and outputs MUST be record types.
- A workflow contains at least one uniquely named step.
- Steps execute sequentially. Each step binds exactly one result and returns
  that same binding; later steps may use earlier bindings.
- The final step result MUST have the workflow output type.
- Workflow calls are acyclic and statically bounded to depth 32.
- Arbitrary branching and loops belong in pure functions. At workflow level
  a step may choose its call with `match` or `if`, may `finish` the workflow
  early from a branch, and may be made once for each item of a list with a
  `for` step; nothing else branches or loops.
- `execute agent.tool(...)` is valid only when the tool appears in the agent's
  `can` list and its input/output types match.
- `ask agent(...)` runs the bounded agent loop against the agent's model and
  declared tools, then validates the final record.

A direct `execute agent.tool(...)` call whose tool has `access: execute`
requires the containing workflow to declare `require approval`. That
declaration is necessary but does not approve anything. At runtime, every
`access: execute` effect, including one selected by an agent during `ask`, also
requires a host-provided `ExecutionSession` backed by a matching verified
approval record. The runtime
claims the exact action and arguments before the effect and journals completion
for safe resume. Approval actor strings are record labels, not authenticated
human identity; authentication is a host responsibility.

## Diagnostics

`kosika check FILE --format json` prints a `kosika.diagnostics/v1` report on
both engines (`python -m kosika.cli` and `kosika-native`): `schema`, `path`,
`ok`, `diagnostics`, `codes`, and `error_count`. Each diagnostic has a stable
`code`, the `message`, a zero-based LSP `range` or `null`, and, for the codes
an AI writer most often meets, a `help` line with the usual fix.

- The code table lives in `kosika/diagnostics.py` (`CODES`, `HELP`, and the
  message rules). `python -m kosika.diagnostics` prints it as
  `kosika.diagnostic-codes/v1`; the Go engine embeds that file
  (`native/diagnostic_codes.json`), so the two engines cannot drift apart.
- For one program both engines report the same codes, messages and `help`.
  A located error (`at LINE:COLUMN`) has the same range on both, as wide as
  the token there. The reference engine also anchors check errors to the
  declaration or step they name; the Go engine reports `range: null` for
  those for now.
- `engine/not-yet` means the program is valid Kosika that this engine cannot
  run yet (for example `swarm` on Go). It is not the program's fault: run
  it on the reference engine.
- Exit status is 0 when the program checks and 2 when it does not.

## Execution semantics

`run(program, workflow, ...)` checks the whole program before execution.

- The supplied input object MUST contain exactly the selected workflow's
  parameters, and every value is validated against its closed record schema.
- Function arguments, model inputs/results, tool inputs/results, agent
  transcripts, nested workflow results, and the final output are schema
  validated at their trust boundaries.
- Pure expressions evaluate deterministically and left to right. `and` and
  `or` short-circuit.
- Workflow steps execute sequentially. A failed operation stops the run; there
  is no language-level implicit retry.
- Values recorded at external boundaries MUST be finite JSON values.
- Whole-run limits are cooperative. The default host limits are 10,000
  function calls, 10,000 workflow steps, 64 model calls, and 256 tool calls,
  with no deadline. Hosts MAY lower or raise each count from 1 through
  1,000,000 and MAY set a positive deadline. Both engines' `run` take the
  same options for this: `--max-model-calls`, `--max-tool-calls`,
  `--max-function-calls` and `--deadline-seconds`. A workflow's `budget`
  and an environment's only ever lower them. On the reference, requests to
  a model provider (retries included, `--max-requests`) follow
  `--max-model-calls` unless given, so raising that one limit is enough.
- A program one engine checks, the other engine checks too, and its tests
  come out the same; where an engine does not read a feature yet, it
  refuses it by name (`kosika-native cannot ... yet`), never with a syntax
  error or a crash. `python -m kosika.conformance agree ENGINE` holds every
  program in the repository to this; the exceptions are listed in
  `conformance/known_gaps.txt`, a list that only shrinks.
- Cancellation, deadline, and budget checks occur between language operations
  and provider/tool calls. They do not preempt an in-flight host effect.

The Python builder `kosika.sdk` is a **Host API**: it renders `.kos` source and
passes it through the same parser and checker, so it adds no syntax or
semantics.

The bounded read-only DAG executor, HTTP/JSON/SQLite adapters, live provider
adapters, and retry helpers are **Host API** features. They do not add syntax
or parallel execution semantics to `.kos`.

## Trace and replay semantics

A successful run may write newline-delimited JSON. New runs emit trace version
`5`; offline replay accepts versions `1` through `5`.

Version 5 records:

- Program hash, selected workflow, exact inputs, and output schema.
- Ordered step start, call, return, and completion events.
- Nested workflow event lists.
- Function call/return events, including function calls evaluated inside
  arguments and function bodies.
- Model, agent, and tool input/output schemas and recorded outcomes.
- The tables of the granted database, for a run that reaches one.
- The approval each call that needed one was made under: who said yes, the
  plan hash it was given for, and the action hash the approval ledger claimed.
- Final result and cooperative execution counters.

`replay(trace)` is **validated outcome replay**:

- It performs no model, tool, MCP, network, or source-code execution.
- It requires one completed run with ordered, matched events.
- It recursively validates nested workflows and function events.
- It validates recorded arguments and results against recorded schemas.
- It validates model content against its recorded JSON result and validates
  agent transcripts.
- It puts a recorded database statement back to SQLite, against the tables the
  run recorded, and refuses a statement the tool could not have sent. That call
  reads a statement, never runs one, and needs no database.
- It recomputes the action hash of every call that records an approval, over
  the step path, the tool and the arguments as recorded, and refuses a call
  whose action hash is over other arguments: the statement and values an
  approval covers cannot be edited after the yes without the replay saying so.
- It returns the final recorded result only after those checks pass.

Replay does not prove that a trace came from trusted source, that the program
hash identifies approved code, or that events were not rewritten consistently.
A trace that records no approval for a call is judged on the call alone, as a
trace made before that record is, and an approval hash recomputed from the same
trace is tamper-evident rather than a signature. Traces are not signed or
cryptographically chained in `0.1.0`. Authenticity and storage integrity are
host responsibilities.

## Executable conformance examples

These examples are part of the supported contract:

| Example | Contract behavior |
| --- | --- |
| `examples/hello_world.kos` | records, pure function, workflow; returns `{"text": "Hello, world!"}` |
| `examples/typed_input_output.kos` | typed input, arithmetic, comparison; returns `{"score": 0.87, "accepted": true}` for `examples/typed_input.json` |
| `examples/closures.kos` | nested closures, `ref`, higher-order calls; returns `{"value": 115}` |
| `examples/recursion_match.kos` | bounded direct/mutual recursion and exhaustive match; returns factorial 120, parity `odd`, classification `zero` |
| `examples/choices.kos` | a `choice` carried through a workflow, matched exhaustively, with its fields bound |
| `examples/composed/main.kos` | explicit local modules plus a fixture-bound model; returns the first `reader` record in `responses.json` |

Run the contract suite:

```text
python -m unittest tests/test_language_contract.py
```

Run representative examples through the public CLI:

```text
python -m kosika.cli check examples/hello_world.kos
python -m kosika.cli run examples/hello_world.kos --trace hello.jsonl
python -m kosika.cli replay hello.jsonl

python -m kosika.cli run examples/typed_input_output.kos \
  --input examples/typed_input.json --trace typed.jsonl

python -m kosika.cli run examples/composed/main.kos \
  --input examples/composed/inputs.json \
  --model-fixture examples/composed/responses.json \
  --trace composed.jsonl
```

## Tooling-only experimental and unsupported surfaces

The parser recognizes some syntax outside the supported runtime contract:

- `swarm` declarations are parsed, checked, and rendered in design views.
  `run` does not accept a swarm. The **Host API** `kosika.swarm.run_swarm`
  (`kosika swarm`) runs a swarm's declared workflow once per round, up to
  `max_rounds` or until two consecutive rounds return the same result, under
  one ledger-claimed approval bound to the swarm's plan hash and one shared
  execution budget. There is no member messaging, scheduling policy, shared
  state between rounds, or consensus. The `swarm` syntax itself remains
  **Tooling-only experimental**.
- Inline anonymous `fn(...) -> T { expression }` values are parsed and may pass
  checking when non-capturing, but the runtime does not execute them.
- `try { ... } retry N` is parsed and type-checked, but the runtime does not
  execute it.
- Method calls outside the built-in set above are rejected by the checker.

None of those forms is supported by `kosika-language/0.1.0`. Supported function
values use named declarations plus `ref`; supported retry behavior must be
implemented by an explicit host policy rather than `.kos` syntax.

Also unsupported:

- Exceptions and `try`/`catch` (a step's `otherwise` is the only recovery
  form), user-defined generics, unions other than a declared `choice` or
  `T?`, and implicit numeric/text coercions other than `Text + Number`.
- Import aliases, package registries, remote imports, and dynamic loading.
- Executable multi-agent consensus. (Parallel workflow steps are supported:
  `parallel { }`, above.)
- A language guarantee that any live model endpoint is available.
- Native in-process component ABIs, remote/cloud execution, artifact signatures,
  signed traces, and authenticated approval identity.

The larger goals in `KOSIKA_VISION.md` are **Planned** unless this document
explicitly promotes them into the supported contract.

## Product naming

- **Kosika Language:** this source and execution contract.
- **Kosika Core:** parser, checker, runtime, and trace validator.
- **Kosika Bridge:** MCP and host capability adapters.
- **Kosika Agent Loop:** bounded provider-neutral model/tool interaction.
- **Kosipack:** planned package manager.

The current implementation is Python-hosted. Cross-language local process
components use the separately versioned `kosika.component/v1` host contract;
the language grammar and runtime remain `kosika-language/0.1.0`.
