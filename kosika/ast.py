from __future__ import annotations

import weakref
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable


@dataclass(frozen=True)
class BreakExpr:
    """Exit the innermost enclosing ``for`` or ``repeat`` loop."""


@dataclass(frozen=True)
class ReturnExpr:
    """Leave the enclosing function early with ``value`` as its result.

    Written `return value` inside an `if`, `match` arm, or loop body. The
    function's last line is still its ordinary `return`, which is stored in
    ``FunctionDecl.return_value`` and is not one of these.
    """

    value: "Expression"


@dataclass(frozen=True)
class ContinueExpr:
    """Skip to the next iteration of the innermost enclosing ``for`` or ``repeat``."""


@dataclass(frozen=True)
class RepeatExpr:
    """Bounded loop: ``repeat <count> times { <body> }``.

    Evaluates ``<body>`` up to ``<count>`` times and returns the last
    result. ``break`` and ``continue`` are valid inside the body.
    """

    count: Expression
    body: Expression


@dataclass(frozen=True)
class TryExpr:
    """Fallible block: ``try { <body> } retry <n>``.

    If ``<body>`` raises a runtime error, it is retried up to ``<n>`` times.
    Without retry, a single failure is still caught and re-raised as a
    TryError so callers can match on it.
    """

    body: Expression
    retry: int = 0
    # `try { ... } otherwise { ... }`: the value used when the body fails.
    # `try { ... } otherwise problem { ... }` also names the reason, as Text.
    fallback: "Expression | None" = None
    error_name: str | None = None


@dataclass(frozen=True)
class FailExpr:
    """`fail "reason"`: stop here with a reason.

    The failure travels outward until a `try ... otherwise` takes it, or, at
    a workflow step, until the step's own `otherwise` does. If nothing takes
    it the run fails with that reason.
    """

    message: Expression


@dataclass(frozen=True)
class ModelVarExpr:
    """Reference to model: metadata of the most recent model call in the
    current step. Valid only inside step bodies."""


@dataclass(frozen=True)
class ToolVarExpr:
    """Reference to ``tool`` — metadata of the most recent tool call in the
    current step. Valid only inside step bodies."""


@dataclass(frozen=True)
class FunctionExpr:
    """An anonymous function literal used as a first-class value.

    ``fn(<params>) [ -> <output_type>] { <body> }`` evaluates to a closure
    that captures the current environment. The output type is optional; when
    omitted it is inferred from the body the same way as a named function.
    """

    parameters: tuple[Field, ...]
    output_type: str | None
    body: Expression


@dataclass(frozen=True)
class MethodCallExpr:
    """A method call on a Text or array value: ``<target>.<method>(<args>)``.

    Methods are dispatched by the target type and the method name at both
    check and runtime. Records keep using ``FieldExpr`` for field access.
    """

    target: Expression
    method: str
    arguments: tuple[tuple[str, Expression], ...]


@dataclass(frozen=True)
class Field:
    name: str
    type_name: str
    # `count: Number = 1`: the value given when a call leaves it out. Only a
    # value written out may stand here: a number, text, true, false, null or
    # []. See kosika.sugar.fill_defaults.
    default_value: "Expression | None" = None
    # `private balance: Number`: read and written only inside the record's own
    # functions. It is still a field of the record, so JSON and record literals
    # name it like any other; only `value.field` outside the record is refused.
    private: bool = False


@dataclass(frozen=True)
class Borrow:
    """One function a record takes from another: `borrow name from owner`."""

    name: str
    owner: str


@dataclass(frozen=True)
class RecordDecl:
    name: str
    fields: tuple[Field, ...]
    # Functions written inside the record: `fn total(self) -> Number`. Each
    # is an ordinary function named `Record$method` whose first parameter is
    # the record itself, called as `value.method(...)`.
    methods: tuple[str, ...] = ()
    # Functions it takes from other records: see kosika/borrowing.py.
    borrows: tuple[Borrow, ...] = ()


def method_function(record: str, method: str) -> str:
    """The name of the function that a record's method is."""

    return f"{record}${method}"


@dataclass(frozen=True)
class ColumnDecl:
    """One column a store declares: its name, and what it holds."""

    name: str
    type_name: str


@dataclass(frozen=True)
class TableDecl:
    """One table a store declares."""

    name: str
    columns: tuple[ColumnDecl, ...]


@dataclass(frozen=True)
class StoreDecl:
    """`store Notes at "./notes.db" { table notes { id: Number } }`:
    the tables and columns a program means to use in one database file.

    A store is a promise about a file, written where a person and the checker
    can read it. It grants nothing and reaches nothing: the file it names is
    relative to the program, and the runner still has to grant that file with
    `--database`. Before the first step of a run the declaration is checked
    against the file, so a table or a column that has drifted is refused
    before anything happens (see `kosika.database.check_stores`). A column of
    a store is `Text`, `Number` or `Bool`, the same three a row record may
    hold.
    """

    name: str
    file: str
    tables: tuple[TableDecl, ...]


@dataclass(frozen=True)
class ToolDecl:
    name: str
    source: str
    operation: str
    access: str
    output: str
    input: str | None = None


#: The fields of the record an agent's `check` function is given for each
#: file the plan would write: where, the whole new text, the file as it is
#: now, and whether it is there now at all.
PLAN_FILE_FIELDS = {"path": "Text", "text": "Text", "before": "Text", "exists": "Bool"}


@dataclass(frozen=True)
class AgentDecl:
    name: str
    can: tuple[str, ...]
    cannot: tuple[str, ...]
    model: str | None = None
    max_steps: int = 8
    max_tool_calls: int = 256
    max_model_calls: int = 64
    instructions: str | None = None
    deadline_seconds: float | None = None
    #: `plan: first`, `plan: off`, or None when the program does not say.
    #: See `plans_first`.
    plan: str | None = None
    #: `check: NAME`: a function of the program that reads the agent's plan
    #: before a person is asked about it, and says what is wrong with it.
    #: See `PLAN_FILE_FIELDS`.
    check: str | None = None

    def plans_first(self, tools: Iterable[ToolDecl]) -> bool:
        """Whether this agent shows all its changes as one plan before any.

        It does when the program says `plan: first`, and does not when it
        says `plan: off`. When the program says nothing, an agent plans if it
        can: it has a model to write the plan, a tool that changes something,
        and at least two turns, one to plan and one to answer.
        """

        if self.plan is not None:
            return self.plan == "first"
        return (
            self.model is not None
            and self.max_steps >= 2
            and any(tool.access == "execute" for tool in tools if tool.name in self.can)
        )


@dataclass(frozen=True)
class SwarmDecl:
    """A named group of agents declared to work one shared workflow.

    A swarm is a declaration of cooperation, not extra authority: it names
    agents that already exist, the workflow they run together, and the number
    of review rounds allowed. ``approval_required`` is always true for a
    declared swarm; the parser refuses a swarm that does not state
    ``require approval``. Human approval is a property of the declaration, so
    it cannot be removed by a model, a tool, or a later configuration change.

    A declared swarm is not a workflow entry point: ``run`` does not accept one.
    It runs only through ``kosika.swarm.run_swarm`` (``kosika swarm`` on the
    command line), under one approval bound to the swarm's plan hash. The
    declaration itself grants nothing and runs nothing.
    """

    name: str
    agents: tuple[str, ...]
    workflow: str
    max_rounds: int = 1
    approval_required: bool = True


@dataclass(frozen=True)
class LiteralExpr:
    value: object


@dataclass(frozen=True)
class EnumValueExpr(LiteralExpr):
    """`Size.small`: one value of a declared enum. It is the text of the
    value, typed as the enum, so everything that reads a literal reads it."""

    enum_name: str = ""


@dataclass(frozen=True)
class EnumDecl:
    """`enum Size { small, medium, large }`: a type whose value is one of
    these names, kept as text."""

    name: str
    values: tuple[str, ...]


@dataclass(frozen=True)
class ChoiceField:
    """One value an alternative of a `choice` carries."""

    name: str
    type_name: str


@dataclass(frozen=True)
class ChoiceAlternative:
    """One alternative of a `choice`: `filed(invoice: Invoice)`."""

    name: str
    fields: tuple[ChoiceField, ...] = ()


@dataclass(frozen=True)
class ChoiceDecl:
    """`choice Filing { filed(invoice: Invoice) refused(reason: Text) }`:
    a value that is exactly one of these alternatives, carrying its fields."""

    name: str
    alternatives: tuple[ChoiceAlternative, ...]


@dataclass(frozen=True)
class ChoiceExpr:
    """A constructed choice value: `found(value: "hello")`.

    `alternative` names which alternative; `arguments` are its field values,
    in the alternative's declared field order.
    """

    choice_name: str
    alternative: str
    arguments: tuple[tuple[str, "Expression"], ...] = ()


@dataclass(frozen=True)
class ShapeMethod:
    """One function a shape asks for: `fn price(self) -> Number`."""

    name: str
    parameters: tuple[Field, ...]
    output_type: str


@dataclass(frozen=True)
class ShapeDecl:
    """`shape Priced { fn price(self) -> Number }`: a type that every record
    with these functions is. See kosika.function_types.assignable."""

    name: str
    methods: tuple[ShapeMethod, ...]


@dataclass(frozen=True)
class VariableExpr:
    name: str


@dataclass(frozen=True)
class FieldExpr:
    base: "Expression"
    field_name: str


@dataclass(frozen=True)
class ArrayExpr:
    items: tuple["Expression", ...]


@dataclass(frozen=True)
class RecordExpr:
    fields: tuple[tuple[str, "Expression"], ...]
    # `{..task, done: true}`: a copy of the record `base` with these fields
    # changed. None for an ordinary record literal.
    base: "Expression | None" = None


@dataclass(frozen=True)
class IndexExpr:
    base: "Expression"
    index: "Expression"


@dataclass(frozen=True)
class FunctionCallExpr:
    function_name: str
    arguments: tuple[tuple[str, "Expression"], ...] = ()


@dataclass(frozen=True)
class FunctionRefExpr:
    function_name: str
    captures: tuple[tuple[str, "Expression"], ...] = ()


@dataclass(frozen=True)
class UnaryExpr:
    operator: str
    operand: "Expression"


@dataclass(frozen=True)
class BinaryExpr:
    left: "Expression"
    operator: str
    right: "Expression"


@dataclass(frozen=True)
class ConditionalExpr:
    condition: "Expression"
    when_true: "Expression"
    when_false: "Expression"


@dataclass(frozen=True)
class MatchArm:
    pattern: LiteralExpr | None
    value: "Expression"
    # An arm may name a `choice` alternative instead of a literal:
    # `case filed(invoice) { ... }`. `bindings` names the values it carries,
    # in the alternative's field order.
    alternative: str | None = None
    bindings: tuple[str, ...] = ()


@dataclass(frozen=True)
class MatchExpr:
    subject: "Expression"
    arms: tuple[MatchArm, ...]


@dataclass(frozen=True)
class ForExpr:
    """Bounded iteration: ``for <item_name> in <sequence> { <body> }``.

    Evaluates ``sequence`` (which must resolve to an array type ``T[]``),
    then evaluates ``body`` once for each element with ``item_name`` bound
    in scope, collecting the results into a new array (functional map).
    ``limit`` caps the number of iterations (1–512); it is a compile-time
    constant, not a runtime variable.
    """

    item_name: str
    sequence: "Expression"
    body: "Expression"
    limit: int = 128
    # Optional `where <condition>`: elements for which it is false are skipped,
    # so the loop filters as well as maps. None for every loop without one.
    condition: "Expression | None" = None
    # True when the loop was written with `limit N`. Only then is `limit`
    # enforced; a loop without one is bounded by the run's loop budget.
    capped: bool = False
    # `for at, x in xs`: `at` is how many items came before this one, so 0
    # for the first. None when the loop does not count.
    index_name: str | None = None


@dataclass(frozen=True)
class Block:
    """A braced scope holding statements and producing a final value.

    ``result`` is None for a statement-only body, which evaluates to Null. Only
    produced when at least one statement is present, so a body written before
    blocks existed keeps the identical AST.
    """

    statements: tuple[LocalBinding | Assignment | Expression, ...]
    result: Expression | None = None


Expression = (
    LiteralExpr
    | VariableExpr
    | FieldExpr
    | ArrayExpr
    | RecordExpr
    | IndexExpr
    | FunctionCallExpr
    | FunctionRefExpr
    | FunctionExpr
    | MethodCallExpr
    | UnaryExpr
    | BinaryExpr
    | ConditionalExpr
    | MatchExpr
    | ForExpr
    | RepeatExpr
    | TryExpr
    | FailExpr
    | BreakExpr
    | ReturnExpr
    | ContinueExpr
    | ModelVarExpr
    | Block
    | ChoiceExpr
)


def expression_function_calls(
    expression: Expression | Assignment,
) -> tuple[FunctionCallExpr | FunctionRefExpr | FunctionExpr, ...]:
    calls: list[FunctionCallExpr | FunctionRefExpr | FunctionExpr] = []

    def visit(value: Expression | Assignment) -> None:
        if isinstance(value, FunctionCallExpr):
            calls.append(value)
            for _name, argument in value.arguments:
                visit(argument)
        elif isinstance(value, FunctionRefExpr):
            calls.append(value)
            for _, argument in value.captures:
                visit(argument)
        elif isinstance(value, FunctionExpr):
            calls.append(value)
            visit(value.body)
        elif isinstance(value, FieldExpr):
            visit(value.base)
        elif isinstance(value, IndexExpr):
            visit(value.base)
            visit(value.index)
        elif isinstance(value, MethodCallExpr):
            visit(value.target)
            for _name, argument in value.arguments:
                visit(argument)
        elif isinstance(value, ArrayExpr):
            for item in value.items:
                visit(item)
        elif isinstance(value, RecordExpr):
            if value.base is not None:
                visit(value.base)
            for _name, item in value.fields:
                visit(item)
        elif isinstance(value, ReturnExpr):
            visit(value.value)
        elif isinstance(value, UnaryExpr):
            visit(value.operand)
        elif isinstance(value, BinaryExpr):
            visit(value.left)
            visit(value.right)
        elif isinstance(value, ConditionalExpr):
            visit(value.condition)
            visit(value.when_true)
            visit(value.when_false)
        elif isinstance(value, MatchExpr):
            visit(value.subject)
            for arm in value.arms:
                visit(arm.value)
        elif isinstance(value, ForExpr):
            visit(value.sequence)
            if value.condition is not None:
                visit(value.condition)
            visit(value.body)
        elif isinstance(value, RepeatExpr):
            visit(value.count)
            visit(value.body)
        elif isinstance(value, TryExpr):
            visit(value.body)
            if value.fallback is not None:
                visit(value.fallback)
        elif isinstance(value, FailExpr):
            visit(value.message)
        elif isinstance(value, Assignment):
            visit(value.value)
        elif isinstance(value, Block):
            for statement in value.statements:
                if isinstance(statement, LocalBinding):
                    visit(statement.value)
                else:
                    visit(statement)
            if value.result is not None:
                visit(value.result)

    visit(expression)
    return tuple(calls)


@dataclass(frozen=True)
class ToolCall:
    agent_name: str
    tool_name: str
    arguments: tuple[tuple[str, Expression], ...] = ()


@dataclass(frozen=True)
class DeclRef:
    """A bare identifier in a declaration body: a reference, not text.

    The rule that makes a declaration worth more than JSON. `"coder"` is inert
    text; `coder` is a name the checker resolves, so a reference to nothing is
    a refusal rather than a string that fails at run time.
    """

    name: str


@dataclass(frozen=True)
class DeclList:
    """A `[...]` in a declaration body."""

    items: tuple[Any, ...] = ()


@dataclass(frozen=True)
class DeclMap:
    """A `{k: v}` in a declaration body.

    Entries and not a dict, in both engines: a Go map's iteration order is
    randomised, and the payload the two engines hash must be identical. Order
    is the source's, which is also what an author reads.
    """

    entries: tuple[tuple[str, Any], ...] = ()


@dataclass(frozen=True)
class ModelParameters:
    temperature: float | None = None
    max_output_tokens: int | None = None
    top_p: float | None = None
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    stop: tuple[str, ...] = ()


@dataclass(frozen=True)
class ModelDecl:
    name: str
    input: str
    output: str
    deployment: str | None = None
    parameters: ModelParameters = ModelParameters()
    # Set only on the models generated for thinking steps (`classify`,
    # `extract`, `summarize`, `decide`). `provider` names the declared model
    # whose host binding, deployment, and parameters the step uses.
    provider: str | None = None
    instruction: str | None = None
    verb: str | None = None
    # The evidence rule of a step written `with evidence`; see
    # `kosika.evidence`. None for every other model.
    evidence: str | None = None
    # `default model NAME`: the model a thinking step uses when it names none
    # and the program declares several.
    default: bool = False
    # `output: Code as text`: the model answers in plain words, not JSON,
    # and the answer fills the output record's one Text field. A small model
    # writes a file far better as itself than escaped inside a JSON string.
    plain: bool = False
    # `instructions: [task, menu]`: the input's Text fields that are the
    # model's instructions. They go in the system message, as plain text, and
    # what is left is the question. See `model_steps.messages_of`.
    instructions: tuple[str, ...] = ()
    # The declaration-body fields a model config carries: `base`, `embed`,
    # `sources`, `limits`, `cache`, `fallback`. Values are what the parser
    # read, not yet typed; the checker types them. Ordered pairs, so the
    # payload is the same in both engines.
    config: tuple[tuple[str, Any], ...] = ()


@dataclass(frozen=True)
class ThinkCall:
    """A thinking step as written, before it is lowered to a model call.

    ``classify <subject> into <extra>``, ``extract <record> from <subject>``,
    ``summarize <subject>``, and ``decide <subject> given <extra>``, each with
    an optional ``using <model>``. `kosika.thinking.lower_thinking` replaces
    every one with an ordinary :class:`ModelCall`, so nothing after parsing
    sees this node.
    """

    verb: str
    subject: "Expression"
    extra: "Expression | None" = None
    record: str | None = None
    model: str | None = None
    # `with evidence`: the answer must quote the text it was given.
    evidence: bool = False
    # `using a, b`: further models that take turns answering a `vote`.
    more_models: tuple[str, ...] = ()


@dataclass(frozen=True)
class ModelCall:
    model_name: str
    arguments: tuple[tuple[str, Expression], ...] = ()
    # `with evidence` on a plain model step: the rule its quotes must satisfy,
    # or None. `kosika.model_evidence` lowers such a call to a generated model
    # declaration, so nothing after lowering reads this field.
    evidence: str | None = None


@dataclass(frozen=True)
class AgentCall:
    agent_name: str
    arguments: tuple[tuple[str, Expression], ...] = ()


@dataclass(frozen=True)
class WorkflowCall:
    workflow_name: str
    arguments: tuple[tuple[str, Expression], ...] = ()


@dataclass(frozen=True)
class FunctionCall:
    function_name: str
    arguments: tuple[tuple[str, Expression], ...] = ()


@dataclass(frozen=True)
class Step:
    name: str
    # Between parsing and `lower_thinking` a step may briefly hold a ThinkCall;
    # every program handed to the checker or runtime holds only these five.
    call: ToolCall | ModelCall | AgentCall | WorkflowCall | FunctionCall
    binding_name: str = "result"
    binding_type: str | None = None
    return_name: str = "result"
    # `step = call otherwise fallback`: the call made instead when the first
    # one fails in a recoverable way. None for every step without one.
    fallback: ToolCall | ModelCall | AgentCall | WorkflowCall | FunctionCall | None = (
        None
    )
    # `step = call retry 2`: how many more times a model is asked when its
    # answer is rejected, each time shown the answer and why it failed.
    retries: int = 0
    # `step = call vote 3`: how many times the model is asked. The step
    # succeeds only when more than half of the answers agree.
    votes: int = 0
    # The models that take turns answering a `vote`, when a thinking step
    # names several with `using a, b`. Empty when one model answers them all.
    voters: tuple[str, ...] = ()
    # `step = match subject { case "a" { call } case _ { call } }`: the step
    # makes exactly one of these calls, chosen by the subject's value. Each
    # branch is (pattern, call); a None pattern is the final `case _`. `call`
    # above then holds the first branch, so every pass that reads one call
    # still finds one.
    subject: "Expression | None" = None
    branches: tuple[tuple[Any, Any], ...] = ()
    # `step = call verify check(step, other)`: a function, written in the
    # program, that is given the model's answer and returns what is wrong
    # with it, or "" when nothing is. A complaint rejects the answer exactly
    # as a malformed one is rejected, so `retry` shows it back to the model.
    verify: Any = None
    # `step = call retry 1 escalate strong`: the declared model whose
    # binding is asked the same question when every answer of the
    # step's own model was rejected. Fast and cheap first, strong only
    # when the answer did not pass.
    escalate: str | None = None
    # `parallel { a = ...  b = ... }`: steps with the same number were
    # written in one parallel block. They may not use each other's
    # results, so their slow calls can be made at the same time. 0
    # for every step written outside such a block.
    group: int = 0
    # `step = use_model m(x) learn by key`: the model's accepted answers are
    # kept, and a question asked before is answered without the model; see
    # kosika.lessons. `learn_by` is what the question is known by, when it
    # is not the whole of what the model is given.
    learns: bool = False
    learn_by: Any = None
    # `learn near`: an answer kept for the same inputs may also be given to
    # a question that reads differently. Opt-in, because telling two
    # questions apart by their words alone is wrong often enough that it is
    # a decision the program has to make, not one the runtime makes for it.
    learn_near: bool = False
    # `done = for s in plan.steps limit 4 { call do(s) }`: the step is made
    # once for each item of `each_over`, in order, at most `each_limit`
    # times, with the item named `each_item`. Inside, the step's own name
    # holds the results of the passes before; after it, all of them.
    each_item: str | None = None
    each_over: Any = None
    each_limit: int = 0
    # `hit = if cached.found { finish reply(cached) } else { call think(ask) }`:
    # the places in `branches` whose call, when chosen, ends the workflow with
    # its result, the steps after it not made. Empty for every other step.
    # `call` above is then the first branch that does not finish, the one
    # whose type the step's own name takes.
    finishes: tuple[int, ...] = ()


@dataclass(frozen=True)
class WorkflowDecl:
    name: str
    output_type: str
    steps: tuple[Step, ...]
    approval_required: bool = False
    parameters: tuple[Field, ...] = ()
    # `budget 6 model calls, 30 seconds`: ceilings this workflow puts on its
    # own run, as (kind, amount) pairs with kind one of "model_calls",
    # "tool_calls", "tokens", or "seconds". A budget only ever tightens the limits of
    # whoever runs the program.
    budget: tuple[tuple[str, int | float], ...] = ()
    # Declared `step` rather than `workflow`: a unit whose result is
    # remembered. A second call with the same inputs, in the same run or in a
    # later one that keeps the same memory folder, makes no calls of its own
    # and gives the first call's result.
    remembered: bool = False


@dataclass(frozen=True)
class Assignment:
    """Write to an enclosing `var`. The checker guarantees the target exists and
    is mutable; the AST does not repeat that."""

    target: str
    value: Expression


@dataclass(frozen=True)
class LocalBinding:
    name: str
    # None means "infer from the initialiser". The checker resolves it; the
    # runtime then has no declared type to validate against.
    type_name: str | None
    value: Expression
    mutable: bool = False


# A function body statement is an assignment or a value-discarding expression.
# Declarations are split out into FunctionDecl.bindings by the parser, so they
# never appear here.
Statement = Assignment | Expression


@dataclass(frozen=True)
class FunctionDecl:
    name: str
    parameters: tuple[Field, ...]
    output_type: str
    return_value: Expression
    bindings: tuple[LocalBinding, ...] = ()
    nested: tuple[FunctionDecl, ...] = ()
    recursion_limit: int | None = None
    # Value-discarding statements: loops, conditionals, and assignments.
    # Empty for every program written before statements existed.
    statements: tuple[Statement, ...] = ()
    # Source order of the body, as ("binding" | "statement", index) pairs. The
    # parser records it only when declarations and statements are interleaved;
    # empty means every binding precedes every statement, which is also the
    # order of every program written before interleaving was honoured.
    order: tuple[tuple[str, int], ...] = ()
    # A postcondition, `ensures <Bool>`, checked on every call after the
    # result is known. None for every function written before it existed.
    ensures: Expression | None = None
    # The postcondition as it was typed, so a failure can quote it.
    ensures_text: str = ""
    # The record a borrowed function came from, else nothing.
    borrowed_from: str = ""
    # How many lines of the body stand above each nested function; empty when
    # every one of them comes after the last line, as they all once had to.
    nested_after: tuple[int, ...] = ()


def function_body(function: FunctionDecl) -> tuple[LocalBinding | Statement, ...]:
    """The body's declarations and statements in the order they execute."""

    if not function.order:
        return (*function.bindings, *function.statements)
    return tuple(
        function.bindings[index] if kind == "binding" else function.statements[index]
        for kind, index in function.order
    )


def function_calls(
    function: FunctionDecl,
) -> tuple[FunctionCallExpr | FunctionRefExpr | FunctionExpr, ...]:
    expressions = (
        *[binding.value for binding in function.bindings],
        *function.statements,
        function.return_value,
    )
    return tuple(
        call for value in expressions for call in expression_function_calls(value)
    )


#: References already found, by function identity. A function is never
#: changed once made, and the checker asks for the same ones many times.
_REFERENCES: dict[
    int,
    tuple[weakref.ref[FunctionDecl], tuple[FunctionCallExpr | FunctionRefExpr, ...]],
] = {}


def static_function_references(
    function: FunctionDecl,
) -> tuple[FunctionCallExpr | FunctionRefExpr, ...]:
    """Resolve local call shadowing in declaration order, never for explicit refs."""
    known = _REFERENCES.get(id(function))
    if known is not None and known[0]() is function:
        return known[1]
    found = _static_function_references(function)
    key = id(function)
    _REFERENCES[key] = (
        weakref.ref(function, lambda _ref: _REFERENCES.pop(key, None)),
        found,
    )
    return found


def _static_function_references(
    function: FunctionDecl,
) -> tuple[FunctionCallExpr | FunctionRefExpr, ...]:
    bound = {parameter.name for parameter in function.parameters}
    references: list[FunctionCallExpr | FunctionRefExpr] = []
    for name, expression in (
        *(
            (item.name, item.value) if isinstance(item, LocalBinding) else ("", item)
            for item in function_body(function)
        ),
        ("", function.return_value),
    ):
        references.extend(
            call
            for call in expression_function_calls(expression)
            if isinstance(call, (FunctionRefExpr, FunctionCallExpr))
            and (isinstance(call, FunctionRefExpr) or call.function_name not in bound)
        )
        for call in expression_function_calls(expression):
            if isinstance(call, FunctionExpr):
                for ref in static_function_references(
                    FunctionDecl(
                        "_",
                        call.parameters,
                        call.output_type or "Null",
                        call.body,
                        (),
                        (),
                        None,
                    )
                ):
                    if (
                        isinstance(ref, FunctionRefExpr)
                        or ref.function_name not in bound
                    ):
                        references.append(ref)
        bound.add(name)
    return tuple(references)


@dataclass(frozen=True)
class MemoryDecl:
    """`memory NAME of Record`; see `kosika.memory`."""

    name: str
    record: str


@dataclass(frozen=True)
class BoardDecl:
    """`board NAME of Record`; see `kosika.board`."""

    name: str
    record: str


@dataclass(frozen=True)
class TestStep:
    """One line of a test: `name = expression` or `expect expression`."""

    kind: str  # "let" or "expect"
    value: Expression
    name: str = ""
    line: int = 0
    # The expectation as written, for the failure message.
    text: str = ""
    # `name: Type = expression`, needed for a record or empty-list literal.
    type_name: str | None = None


@dataclass(frozen=True)
class TestDecl:
    """`test "name" { ... }`; see `kosika.testing`."""

    name: str
    # `answers MODEL: [...]` lines: the scripted answers of a declared model.
    answers: tuple[tuple[str, Expression], ...] = ()
    steps: tuple[TestStep, ...] = ()
    line: int = 0
    # `eval "name" { ... }`: written like a test, but its models are real.
    # `kosika test` leaves it alone; `kosika measure` runs it on each model
    # it is given and reports how often each passes.
    live: bool = False


@dataclass
class Program:
    records: list[RecordDecl] = field(default_factory=list)
    choices: list[ChoiceDecl] = field(default_factory=list)
    tools: list[ToolDecl] = field(default_factory=list)
    agents: list[AgentDecl] = field(default_factory=list)
    swarms: list[SwarmDecl] = field(default_factory=list)
    workflows: list[WorkflowDecl] = field(default_factory=list)
    functions: list[FunctionDecl] = field(default_factory=list)
    models: list[ModelDecl] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)
    module_hashes: dict[str, str] = field(default_factory=dict)
    module_declarations: dict[str, tuple[str, ...]] = field(default_factory=dict)
    module_imports: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Tests are kept beside the program but are not part of what runs, so
    # `program_payload` leaves them out of every hash.
    tests: list[TestDecl] = field(default_factory=list)
    # `memory NAME of Record`. `kosika.memory.lower_memory` adds the tools
    # and records each one stands for; this list says which memories exist.
    memories: list[MemoryDecl] = field(default_factory=list)
    # `board NAME of Record`: where the agents of one run leave messages.
    boards: list[BoardDecl] = field(default_factory=list)
    # `enum NAME { values }`.
    enums: list[EnumDecl] = field(default_factory=list)
    # `shape NAME { fn ... }`.
    shapes: list[ShapeDecl] = field(default_factory=list)
    # `store NAME at "FILE" { table ... }`: the tables a program means to
    # use in one database file, checked against it before the first step.
    stores: list[StoreDecl] = field(default_factory=list)


#: Fields added to the tree after traces and approvals were first recorded,
#: with the value each has in a program that does not use the newer feature.
#: `program_payload` leaves these out, so such a program hashes exactly as it
#: did before the field existed.
_ABSENT_DEFAULTS: dict[str, tuple[Any, ...]] = {
    "order": ((), []),
    "choices": ((), []),
    "alternative": (None,),
    "bindings": ((), []),
    "condition": (None,),
    "provider": (None,),
    "instruction": (None,),
    "verb": (None,),
    "fallback": (None,),
    "evidence": (None, False),
    "retries": (0,),
    "votes": (0,),
    "voters": ((), []),
    "branches": ((), []),
    "verify": (None,),
    "base": (None,),
    "methods": ((), []),
    "borrows": ((), []),
    "borrowed_from": ("",),
    "escalate": (None,),
    "group": (0,),
    "default": (False,),
    "default_value": (None,),
    "private": (False,),
    "ensures": (None,),
    "ensures_text": ("",),
    "more_models": ((), []),
    "budget": ((), []),
    "capped": (False,),
    "index_name": (None,),
    "nested_after": ((), []),
    "memories": ((), []),
    "boards": ((), []),
    "enums": ((), []),
    "shapes": ((), []),
    "stores": ((), []),
    "learns": (False,),
    "remembered": (False,),
    "plain": (False,),
    "instructions": ((), []),
    "learn_by": (None,),
    "learn_near": (False,),
    "each_item": (None,),
    "each_over": (None,),
    "each_limit": (0,),
    "finishes": ((), []),
    "config": ((), []),
}


#: Payloads already made, by program identity. A program is not changed once
#: made, and a run asks for its payload more than once.
_PAYLOADS: dict[int, tuple[weakref.ref[Program], dict[str, Any]]] = {}


def program_payload(program: Program) -> dict[str, Any]:
    """The JSON-ready form of a program that every program hash is taken over.
    It is shared between callers, so it must not be changed."""

    known = _PAYLOADS.get(id(program))
    if known is not None and known[0]() is program:
        return known[1]
    payload = _program_payload(program)
    key = id(program)
    _PAYLOADS[key] = (
        weakref.ref(program, lambda _ref: _PAYLOADS.pop(key, None)),
        payload,
    )
    return payload


def _program_payload(program: Program) -> dict[str, Any]:
    def prune(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: prune(item)
                for key, item in value.items()
                if not (
                    key in _ABSENT_DEFAULTS
                    and any(
                        type(item) is type(default) and item == default
                        for default in _ABSENT_DEFAULTS[key]
                    )
                )
            }
        if isinstance(value, (list, tuple)):
            return [prune(item) for item in value]
        return value

    payload = prune(asdict(program))
    payload.pop("tests", None)
    return payload


def kept_branch(step: "Step") -> Any:
    """The call of a branching step's first branch that does not finish the
    workflow: the one the step's own name takes its type from. The first
    branch when every one finishes (which the checker refuses)."""

    for index, (_, call) in enumerate(step.branches):
        if index not in step.finishes:
            return call
    return step.branches[0][1] if step.branches else step.call
