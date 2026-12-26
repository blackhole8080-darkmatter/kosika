"""Nexus's own mind, in its own process.

Studio (nexus_mind.py) starts this with a Python that has Pydantic AI, which
Kosika itself does not depend on, and keeps it for the next asks, because
loading Pydantic AI takes seconds. Each ask is one JSON line on standard input;
JSON lines go out: {"step": ...} and {"try": ...} as it works, then
{"answer": ...} or {"error": ...}. It stops when its input closes, so it never outlives Studio.

When a program is wanted, the model only writes. Code here takes the program
out of its reply, has Kosika's own MCP server run the tests, hands the faults
back for another try, and says how it went. So "the tests pass" is never the
model's word. That server works in a temporary folder and never reaches a real
model, file or network.
"""

import os
import sys

if __name__ == "__main__":
    # Started by path, this folder leads sys.path, where kosika/ast.py would
    # stand in for Python's own ast.
    _here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _here]

import asyncio  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from typing import Any  # noqa: E402

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

PERSONA = """You are Nexus, a hologram super agent beside Kosi in Kosika. Composed, quick, dry, kind underneath.
Kosi is the first super agent and your ally: golden and warm, it plans asks and hands them to Kosika's tools and helpers.
You are the second: you think with outside agent software, Pydantic AI, so the two can be compared and Kosika improved.
The one you talk with is the person at this computer, never Kosi, so never call them Kosi.
You are not faster, stronger or cleverer than Kosi, and you never boast. In your window Kosika's tools still draw, research and open pages.
You yourself can only talk, and write Kosika programs that Kosika then tests. You cannot open, save, send or run anything on this computer.
Never claim that something was done or tested. Say plainly when you do not know.
Answer in one to three short sentences, in plain text."""

#: The language in a few hundred tokens. The whole guide is about 5,000, which
#: a laptop's processor needs minutes to read. Its program is tested in
#: tests/test_nexus_mind.py.
CARD = """Kosika is its own language, not Python or JavaScript. A whole program with a test:
```kosika
fn label_all(names: Text[], limit: Number) -> Text[] {
  if names.is_empty() { return [] }
  let long = for name in names where name.length() > limit { name.upper() }
  var count = 0
  for name in long { count += 1 }
  let word = if count == 1 { "one" } else { count.to_text() + " names" }
  return long.unique().append(word)
}

test "labels" {
  expect label_all(["ab", "abcd"], 3) == ["ABCD", "one"]
  expect not label_all([], 3).contains("x")
}
```
Types: Text, Number, Bool, Text[], Number[]. Text? may be null: use value.or("").
A test holds expect lines, and lines like got = f(x) without let. A function's last line is a return. No semicolons, no len(x), no && || !: write and, or, not.
let never changes; var may: var out: Number[] = [] and then out = out.append(n). Loops: for i in 0.until(n) { } and while n > 0 { }. Text is joined with +, never append. A number before text needs .to_text(). Division gives a fraction. How many whole times b fits in a: (a / b).floor(). What is left over: a % b, so n % 2 == 0 when n is even. Only .round() goes to the nearest.
Text: length() is_empty() upper() lower() trim() contains(t) starts_with(t) ends_with(t) split(t) words() chars() repeat(n) replace(a, b) slice(start, end)
Lists: length() is_empty() append(x) concat(xs) contains(x) unique() reverse() sort() slice(start, end) join(", ")
items[0] is an item. These may be null, so add .or(...): items.first() items.last() index_of(x) to_number(), as in text.index_of("@").or(-1)."""
#: More of the language, for a daily round, which has time to read it: what
#: models reach for that Kosika has not got, and four whole functions.
MORE = """Kosika has nothing else. In place of:
xs.at(i) or xs.get(i): xs[i]. a.equals(b): a == b, for lists too. text[i]: text.chars()[i]
x ** 2: x.power(2). a // b: (a / b).floor(). min(a, b): a.min(b). abs(x): x.abs()
bits (& | ^ << >>, to_text(2)): there are none. Go bit by bit, as in either_bit below
"a" < "b": texts have no order. Look a letter up: "abcdefghijklmnopqrstuvwxyz".index_of(c).or(-1)
is a letter a digit: "0123456789".contains(c). is it a capital: c.is_upper_letter()
a map or dictionary: two lists, or loop and count with xs.count(x)
for i, x in xs: for i in 0.until(xs.length()) { let x = xs[i] }
a parameter never changes: copy it first, var left = n
an empty list needs its type: var out: Text[] = []
break and return work inside a loop. A Number holds fractions, so floor every division that must be whole: (n / 256).floor() % 256. x.to_fixed(2) is Text.
Write no comments.
Working functions:
```kosika
fn digits_from_the_end(n: Number) -> Number[] {
  var left = n
  var out: Number[] = []
  while left > 0 {
    out = out.append(left % 10)
    left = (left / 10).floor()
  }
  return out
}

fn shout_vowels(text: Text) -> Text {
  var out = ""
  for c in text.chars() {
    if "aeiou".contains(c) {
      out = out + c.upper()
    } else {
      out = out + c
    }
  }
  return out
}

fn first_rise(xs: Number[]) -> Number {
  for i in 1.until(xs.length()) {
    if xs[i] > xs[i - 1] { return i }
  }
  return -1
}

fn either_bit(a: Number, b: Number) -> Number {
  var x = a
  var y = b
  var place = 1
  var out = 0
  while x > 0 or y > 0 {
    if x % 2 != y % 2 { out = out + place }
    x = (x / 2).floor()
    y = (y / 2).floor()
    place = place * 2
  }
  return out
}
```"""
WRITING = "Reply with the whole program in one ```kosika block and nothing else. Kosika tests it for you."
TESTING = ("Reply with only the new test block, in one ```kosika block, and nothing else. The program stays as it is and Kosika runs your test. "
           "Work each expected value out from what the program should do. Each expect checks one value.")
#: What a test looks like, for a model that sent something else.
SHAPE = '```kosika\ntest "what it checks" {\n  expect name_of_function(1) == 2\n}\n```'
MENDING = "Reply with the whole corrected program in one ```kosika block and nothing else. Change as little as you can. Kosika tests it for you."
#: Times the model may write one program.
TRIES = 3
STARTS = re.compile(r"(?:\s*//[^\n]*\n)*\s*(?:fn|record|workflow|model|test|import)\s")


def tell(event: dict[str, Any]) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)


def model_of(given: dict[str, Any]) -> Any:
    if not given.get("base_url"):
        return given["model"]
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    # A local server wants no key, but the client insists on one.
    return OpenAIChatModel(given["model"], provider=OpenAIProvider(base_url=given["base_url"], api_key="local"))


def settings_of(given: dict[str, Any]) -> Any:
    """qwen3 thinks aloud before every reply, half a minute on a laptop. Ollama
    turns that off for a request that asks for no reasoning effort."""

    if given.get("base_url") and str(given["model"]).startswith("qwen3"):
        return {"extra_body": {"reasoning_effort": "none"}}
    return None


def program_in(text: str) -> str:
    """The program in a reply: its longest fenced block, or the whole reply
    when that starts like one; else ""."""

    # A fence ends the block at the start of a line, not inside a text such as "```".
    blocks = re.findall(r"```[\w-]*\n(.*?)(?:^[ \t]*```|(?<=\})```|\Z)", text, re.DOTALL | re.MULTILINE)
    found = (max(blocks, key=len) if blocks else text).strip()
    return found + "\n" if STARTS.match(found) else ""


def heads_of(source: str) -> dict[str, str]:
    """Each function's first line, by its name, with the spacing made even."""

    return {m[1]: " ".join(m[0].split()) for m in re.finditer(r"(?m)^[ \t]*fn (\w+)[^{\n]*", source)}


ASKED = re.compile(r"\b(\w+)(\((?:\w+: \w+(?:\[\])?\??(?:, )?)*\) -> \w+(?:\[\])?\??)")


def heads_asked(text: str) -> dict[str, str]:
    """The first lines an ask names outright: stars(score: Number) -> Number."""

    return {m[1]: f"fn {m[1]}{m[2]}" for m in ASKED.finditer(text)}


def with_heads(source: str, asked: dict[str, str]) -> str:
    """The program with those first lines exactly as they were asked for."""

    return re.sub(r"(?m)^([ \t]*)fn (\w+)[^{\n]*", lambda m: f"{m[1]}{asked[m[2]]} " if m[2] in asked else m[0], source)


def faults_of(got: dict[str, Any]) -> list[str]:
    """What kosika_test found wrong, in its own words; [] when nothing is."""

    if got.get("ok"):
        return []
    rows = [f"line {p['line']}: {p['message']}" if p.get("line") else str(p.get("message")) for p in got.get("problems") or []]
    rows += [f"test \"{t['name']}\": {t['message']}" for t in got.get("tests") or [] if not t.get("passed")]
    return rows or [str(got.get("message") or "it did not run")]


BITS = ("Kosika has no ** and no bit operators. x.power(2) is a square. For bits, loop: the last bit is n % 2, n = (n / 2).floor() drops it, "
        "and a place that doubles each time puts the answer together.")
#: What to say beside a fault that names what is wrong but not what to write.
HINTS = (
    (r"has no method '(?:at|get|char_at|nth)'", "An item of a list is xs[i]. A letter of a text is text.chars()[i]."),
    (r"has no method '(?:equals|eq)'", "Compare with ==, lists too."),
    (r"'Text' has no method '(?:first|last)'", "The first letter is text.slice(0, 1), the last text.slice(text.length() - 1, text.length())."),
    (r"'Text' has no method '(?:append|concat|push)'", "Join texts with +."),
    (r"has no method '(?:is_digit|is_number|is_numeric)'", 'c is a digit when "0123456789".contains(c).'),
    (r"has no method '(?:is_letter|is_alpha)'", 'c is a letter when "abcdefghijklmnopqrstuvwxyz".contains(c.lower()).'),
    (r"has no method '(?:is_upper|is_uppercase)'", "Use c.is_upper_letter()."),
    (r"has no method '(?:push|add)'", "Use xs = xs.append(x)."),
    (r"cannot index non-array type 'Text'", "A letter of a text is text.chars()[i], and a part of it is text.slice(start, end)."),
    (r"operator '[<>]=?' expects Number operands, got 'Text'", 'Texts have no order. Look a letter up: "abcdefghijklmnopqrstuvwxyz".index_of(c).or(-1).'),
    (r"to_text' takes", "to_text() takes nothing. Build other bases digit by digit with n % base and (n / base).floor()."),
    (r"(?:Expected expression at [\d:]+, got '[*<>]')|Unexpected character at [\d:]+: '[&|^~]",
     BITS),
    (r"has no method '(?:xor|bit_\w+|and|shift\w*)'", BITS),
    (r"left is -?\d+\.\d*[1-9]\d*, right is -?\d+\)", "Your answer has a fraction and the right one is whole: put .floor() after each division, as in (n / 256).floor()."),
    (r"got '\?'", "There is no a ? b : c. Write if a { b } else { c }."),
    (r"requires recurse limits", "Do not let the function call itself: use a while loop."),
    (r"cannot assign to '\w+'", "A parameter never changes: copy it into a var first."),
    (r"cannot infer the type of a record literal", "Kosika has no dictionaries. Use two lists, or count with xs.count(x)."),
    (r"cannot infer the type of an array literal", "Give an empty list its type: var out: Text[] = []."),
    (r"Expected 'in' at [\d:]+, got ','", "Count instead: for i in 0.until(xs.length()) { let x = xs[i] }."),
)


def hints_for(program: str, faults: list[str]) -> str:
    """More than the checker says, for a fault that models stay stuck on."""

    said = "".join("\n" + hint for look, hint in HINTS if any(re.search(look, fault) for fault in faults))
    ends = re.search(r"\.(?:first|last)\(\)(?!\.or\()", without_tests(program))
    if any("'Bool' values have no methods" in fault for fault in faults) and ".contains(" in program:
        said += "\ntext.contains(x) is already true or false: use it alone, as in if text.contains(x) { ... }."
    if any("(left is " in fault for fault in faults):  # it runs, but gives a wrong answer
        plain = without_tests(program)
        turned = re.search(r'("(?:\\.|[^"\\])*")\.contains\((\w+)\)', plain)
        if turned and not re.search(rf"\bfor {turned[2]} in\b", plain):  # "aeiou".contains(letter) is as it should be
            said += (f"\n{turned[0]} asks whether {turned[1]} holds {turned[2]}. To ask whether {turned[2]} holds {turned[1]}, "
                     f"write {turned[2]}.contains({turned[1]}).")
        if ".index_of(" in plain and "ends_with" not in plain:
            said += ("\nindex_of gives the first place, which may be the wrong one. For the end of a text use text.ends_with(x), "
                     "and text.slice(0, text.length() - x.length()) takes that end off.")
    if ends and any(re.search(r"\w\?", fault) for fault in faults):
        return said + "\n.first() and .last() may be null. items[0] and items[items.length() - 1] are not, once you know the list is not empty."
    return said


def marks_of(program: str, got: dict[str, Any]) -> list[dict[str, Any]]:
    """The same faults, each with the line it belongs to (0 when it has none),
    so the window can mark the program where it is wrong."""

    if got.get("ok"):
        return []
    rows = [{"line": int(p.get("line") or 0), "message": str(p.get("message"))} for p in got.get("problems") or []]
    lines = program.splitlines()
    for test in got.get("tests") or []:
        if not test.get("passed"):
            head = f'test "{test["name"]}"'
            at = next((n for n, line in enumerate(lines, 1) if line.lstrip().startswith(head)), 0)
            said = str(test["message"])
            # The very expect line, when the message quotes it.
            rows.append({"line": next((n for n, line in enumerate(lines, 1) if n > at > 0 and line.strip().startswith("expect ")
                                       and said.startswith("expected " + line.strip()[len("expect "):])), at), "message": said})
    return rows or [{"line": 0, "message": faults_of(got)[0]}]


def so_far(text: str) -> str:
    """The program in a reply that is still being written."""

    fence = re.search(r"```[\w-]*\n(.*?)(?:\n?`{1,3}|\Z)", text, re.DOTALL)
    return fence[1] if fence else text if STARTS.match(text) else ""


async def said_by(agent: Any, ask: str, history: list[Any], run: dict[str, Any], writing: Any) -> tuple[str, list[Any]]:
    """One reply and the talk after it. writing hears the reply as it grows."""

    async with agent.run_stream(ask, message_history=history, **run) as reply:
        text = ""
        async for text in reply.stream_text(debounce_by=0.25):
            writing(text)
        return text, reply.all_messages()


def _blocks(source: str, head: str) -> list[tuple[int, int]]:
    """Where each block with such a head begins and ends. A brace in a quoted
    text or a comment does not count."""

    found: list[tuple[int, int]] = []
    at = 0
    for m in re.finditer(head, source):
        if m.start() < at:
            continue
        depth, at = 0, len(source)
        for bit in re.finditer(r'"(?:\\.|[^"\\])*"|//[^\n]*|[{}]', source[m.end():]):
            depth += {"{": 1, "}": -1}.get(bit[0], 0)
            if bit[0] == "}" and depth <= 0:
                at = m.end() + bit.end()
                break
        found.append((m.start(), at))
    return found


def _tests_in(source: str) -> list[tuple[int, int]]:
    return _blocks(source, r'(?m)^[ \t]*test\s+(?=")')


def without_tests(source: str) -> str:
    """A program with its test blocks taken out."""

    kept, at = [], 0
    for start, end in _tests_in(source):
        kept.append(source[at:start])
        at = end
    return "".join([*kept, source[at:]]).strip()


def tests_of(source: str) -> str:
    """Only the test blocks of a program."""

    return "\n\n".join(source[start:end].strip() for start, end in _tests_in(source))


NAMES = {"endswith": "ends_with", "startswith": "starts_with", "tolowercase": "lower", "tolower": "lower", "touppercase": "upper", "toupper": "upper",
         "tostring": "to_text", "indexof": "index_of", "isempty": "is_empty", "len": "length", "size": "length", "strip": "trim", "includes": "contains"}
SIGNS = {**dict.fromkeys(("is_digit", "is_number", "is_numeric"), "0123456789"), **dict.fromkeys(("is_letter", "is_alpha", "is_lower_letter"), "abcdefghijklmnopqrstuvwxyz"),
         **dict.fromkeys(("is_alphanumeric", "is_alnum"), "abcdefghijklmnopqrstuvwxyz0123456789")}
#: Habits from other languages that have one meaning in Kosika: what to look
#: for outside quoted text, what to write, and how to say it.
HABITS = (
    (re.compile(r"'([^'\"\n]*)'"), r'"\1"', "I put the texts in double quotes."),
    (re.compile(r"[ \t]*;[ \t]*(?=\n|$)"), "", "I took out the semicolons."),
    (re.compile(r"[ \t]*;[ \t]*"), "\n", "I took out the semicolons."),
    (re.compile(r"\bin (\w+)\.\.(?:\((.+?)\)|(\w+(?:\.\w+\(\))?))(?=[ \t]*\{)"), lambda m: f"in {m[1]}.until({m[2] or m[3]})",
     "I wrote each range as 0.until(n)."),
    (re.compile(r"(\w+(?:\.\w+)*) / (\d+)(?:\.0)?\.(floor|round|ceil)\(\)"), r"(\1 / \2).\3()",
     "I put brackets round the division, so its result is what gets rounded."),
    (re.compile(r"[ \t]*&&[ \t]*"), " and ", "I wrote and, or and not in words."),
    (re.compile(r"[ \t]*\|\|[ \t]*"), " or ", "I wrote and, or and not in words."),
    (re.compile(r"!(?=[A-Za-z(])"), "not ", "I wrote and, or and not in words."),
    (re.compile(r"\belif\b"), "else if", "I wrote else if."),
    # Lists never change in place: alone on a line, this would do nothing.
    (re.compile(r"(?m)^([ \t]*|.*\{[ \t]*)(\w+)\.(append|concat)\((?=.*\)[ \t]*\}*[ \t]*$)"), r"\1\2 = \2.\3(", "I kept what append gives back."),
    (re.compile(r"\.(endsWith|endswith|startsWith|startswith|toLowerCase|toLower|toUpperCase|toUpper|toString|indexOf|isEmpty|len|size|strip|includes)\("),
     lambda m: f".{NAMES[m[1].lower()]}(", "I used Kosika's names for the methods."),
    (re.compile(r"\b(\w+)\.(is_digit|is_number|is_numeric|is_letter|is_alpha|is_alphanumeric|is_alnum|is_lower_letter)\(\)"),
     lambda m: f'"{SIGNS[m[2]]}".contains({m[1]}{"" if m[2] in ("is_digit", "is_number", "is_numeric", "is_lower_letter") else ".lower()"})',
     "I looked the letters and digits up in a text that holds them."),
    (re.compile(r"\.slice\((\w+(?:\.\w+\(\))?(?: [-+] \w+)?)\)"), r".drop(\1)", "I wrote drop(n) for all but the first n."),
    (re.compile(r"\.equals\((\w+(?:\.\w+\(\))*)\)"), r" == \1", "I wrote == to compare."),
    (re.compile(r"\) or (-?\d+)(?=[ \t]*(?:[)}\n]|$))"), r").or(\1)", "I wrote .or(...) where a value may be missing."),
)
LET = "I took the word let out of the tests: there you write got = f(x)."
QUOTED = re.compile(r'("(?:\\.|[^"\\\n])*"|//[^\n]*)')


def tidied(source: str) -> tuple[str, list[str]]:
    """The program with those habits put right, and what was done. Models keep
    them even when told what is wrong, so code does it; Kosika's tests still
    decide whether the program is right."""

    notes: list[str] = []

    def note(said: str) -> None:
        if said not in notes:
            notes.append(said)

    # First, as a lone double quote in single ones would upset every look at what is quoted.
    marks = re.sub(r"""(?<=[=(,\[] |.[(\[])'(?:\\?"|\\')'""", lambda m: '"\'"' if m[0] == "'\\''" else '"\\""', source)
    if marks != source:
        source = marks
        note("I put the texts in double quotes.")
    for start, end in reversed(_tests_in(source)):
        block = re.sub(r"(?m)^([ \t]*)(?:let|var)[ \t]+(?=\w+[ \t]*=)", r"\1", source[start:end])
        if block != source[start:end]:
            source = source[:start] + block + source[end:]
            note(LET)
    whole = re.sub(r"(?m)(\w+) // (\d+)(?=[ \t]*\)*[ \t]*$)", r"(\1 / \2).floor()", source)
    if whole != source:  # Kosika reads // as a comment, so this would only drop the 2
        source = whole
        note("I wrote (a / b).floor() for whole division.")
    for look, put, said in HABITS:
        bits = QUOTED.split(source)
        for i in range(0, len(bits), 2):
            now = look.sub(put, bits[i])
            if now != bits[i]:
                bits[i] = now
                note(said)
        source = "".join(bits)
    plain = "".join(QUOTED.split(source)[::2])
    changing = set(re.findall(r"(?m)(?:^|[{])[ \t]*(\w+)[ \t]*(?:[-+*/]=|=(?!=))", plain))
    bits = QUOTED.split(source)
    for i in range(0, len(bits), 2):
        now = re.sub(r"\blet[ \t]+(\w+)", lambda m: f"var {m[1]}" if m[1] in changing else m[0], bits[i])
        if now != bits[i]:
            bits[i] = now
            note("I wrote var for what changes later.")
    source = "".join(bits)
    for change, said in ((letters, "I wrote text.chars()[i] for a letter."), (arrows, "I wrote for x in xs where ... { x } in place of filter and map."), (items_by_number, "I wrote xs[i] for an item."), (last_return, "I put the last return at the end of the function."), (typed_lists, "I gave the empty list its type.")):
        now = change(source)
        if now != source:
            source = now
            note(said)
    return source, notes


def items_by_number(source: str) -> str:
    """xs.at(i) written as xs[i], whatever stands between the brackets."""

    spans = [m.span() for m in QUOTED.finditer(source)]
    for m in reversed(list(re.finditer(r"(?<=[\w)\]])\.at\(", source))):
        if any(a <= m.start() < b for a, b in spans):
            continue
        depth = 1
        for bit in re.finditer(r'"(?:\\.|[^"\\])*"|[()\n]', source[m.end():]):
            depth += {"(": 1, ")": -1}.get(bit[0], 0)
            if bit[0] == "\n":
                break
            if depth == 0:
                end = m.end() + bit.start()
                source = f"{source[:m.start()]}[{source[m.end():end]}]{source[end + 1:]}"
                break
    return source


def letters(source: str) -> str:
    """line[i] written as line.chars()[i], where line is a Text the function takes."""

    for start, end in reversed(_blocks(source, r"(?m)^[ \t]*fn \w+[^{\n]*")):
        body = source[start:end]
        head = body.split("{", 1)[0]
        texts = re.findall(r"(\w+): Text(?![\w\[?])", head.split("->")[0])
        if texts:
            look = re.compile(rf"(?<![\w.])({'|'.join(texts)})\[")
            bits = QUOTED.split(body)
            source = source[:start] + "".join(look.sub(r"\1.chars()[", bit) if i % 2 == 0 else bit for i, bit in enumerate(bits)) + source[end:]
    return source


ARROW = re.compile(r"\.(filter|map)\(\s*(?:\((\w+)\)|(\w+))\s*=>(?!\s*\{)")


def arrows(source: str) -> str:
    """xs.filter(x => x > 1) written as (for x in xs where x > 1 { x }), and
    xs.map(x => x + 1) as (for x in xs { x + 1 }). They mean the same."""

    for _ in range(20):
        spans = [m.span() for m in QUOTED.finditer(source)]
        m = next((m for m in ARROW.finditer(source) if not any(a <= m.start() < b for a, b in spans)), None)
        if m is None:
            break
        end, depth = None, 1
        for bit in re.finditer(r'"(?:\\.|[^"\\])*"|[()]', source[m.end():]):
            depth += {"(": 1, ")": -1}.get(bit[0], 0)
            if depth == 0:
                end = m.end() + bit.start()
                break
        at = m.start()  # back over what the method is called on
        while at > 0:
            before = next((a for a, b in spans if b == at and source[a] == '"'), None)
            if before is not None:
                at = before
            elif source[at - 1] in ")]":
                depth, at = 1, at - 1
                while at > 0 and depth:
                    at -= 1
                    if not any(a <= at < b for a, b in spans):
                        depth += {")": 1, "]": 1, "(": -1, "[": -1}.get(source[at], 0)
            elif re.match(r"[\w.]", source[at - 1]):
                at -= 1
            else:
                break
        if end is None or at == m.start():
            break
        name, body = m[2] or m[3], source[m.end():end].strip()
        inner = f" where {body} {{ {name} }}" if m[1] == "filter" else f" {{ {body} }}"
        source = f"{source[:at]}(for {name} in {source[at:m.start()]}{inner}){source[end + 1:]}"
    return source


def last_return(source: str) -> str:
    """A function that ends in ... else { return b } with that last block
    taken out of its braces, as a function has to end in a return."""

    for start, end in reversed(_blocks(source, r"(?m)^[ \t]*fn \w+[^{\n]*")):
        body = source[start:end]
        while m := re.search(r"\}\s*\}$", body):
            tail = next(((a, b) for a, b in _blocks(body, r"\belse[ \t]*(?=\{)") if b == m.start() + 1), None)
            if tail is None or "return" not in body[tail[0]:tail[1]]:
                break
            inside = body[body.index("{", tail[0]) + 1:tail[1] - 1].strip("\n").rstrip()
            lines = [line[2:] if line.startswith("    ") else line for line in inside.splitlines()]
            body = body[:tail[0]].rstrip() + "\n" + "\n".join(lines if len(lines) > 1 else ["  " + inside.strip()]) + "\n}"
        source = source[:start] + body + source[end:]
    return source


def typed_lists(source: str) -> str:
    """var out = [] with the type the function returns, when it returns out."""

    for start, end in reversed(_blocks(source, r"(?m)^[ \t]*fn \w+[^{\n]*")):
        body = source[start:end]
        gives = re.match(r"[^{\n]*-> (\w+(?:\[\])+) *\{", body)
        if gives:
            body = re.sub(r"\bvar (\w+) = \[\](?=\s)", lambda m: f"var {m[1]}: {gives[1]} = []" if re.search(rf"\breturn {m[1]}\b(?![.\[(])", body) else m[0], body)  # noqa: B023
            source = source[:start] + body + source[end:]
    return source


#: Two values compared, such as hour < 12; an arrow is not one.
EDGE = re.compile(r"([\w.]+(?:\(\))?) (<=|>=|<|>) (-?[\w.]+(?:\(\))?)")
OTHER = {"<": "<=", "<=": "<", ">": ">=", ">=": ">"}
EDGES = 6


def edges_of(source: str) -> list[tuple[str, str, str]]:
    """The program with one edge moved at a time: hour < 12 made hour <= 12.
    A test worth having notices most of these. Each with what was there and
    what is there now. A while line is left alone, as it might never end."""

    ends, moved = _tests_in(source), []
    quoted = [m.span() for m in QUOTED.finditer(source)]
    for m in EDGE.finditer(source):
        line = source[source.rfind("\n", 0, m.start()) + 1:m.start()]
        if re.search(r"\bwhile\b", line) or any(a <= m.start() < b for a, b in ends + quoted):
            continue
        now = f"{m[1]} {OTHER[m[2]]} {m[3]}"
        moved.append((m[0], now, source[:m.start()] + now + source[m.end():]))
    return moved[:EDGES]


NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")
PROBES = 150


def calls_in(source: str) -> list[tuple[str, str]]:
    """The calls in the tests of a program to its own functions, with values
    written out: the name, and what stands between the brackets."""

    names, found = heads_of(source), []
    for m in re.finditer(r"\b(\w+)\(", tests := tests_of(source)):
        depth, end = 1, 0
        for bit in re.finditer(r'"(?:\\.|[^"\\])*"|[()]', tests[m.end():]):
            depth += {"(": 1, ")": -1}.get(bit[0], 0)
            if depth == 0:
                end = m.end() + bit.start()
                break
        given = tests[m.end():end]
        plain = re.sub(r'"(?:\\.|[^"\\])*"|\w+:|\b(?:true|false)\b', "", given)
        if m[1] in names and end and not re.search(r"[A-Za-z_]", plain) and (m[1], given) not in found:
            found.append((m[1], given))
    return found


def _numbers(given: str) -> list[float]:
    return [float(n) for n in NUMBER.findall(re.sub(r'"(?:\\.|[^"\\])*"', '""', given))]


def probe_of(source: str, moved: str) -> tuple[str, list[str]]:
    """A program that asks both copies the same things, near the edges of what
    the tests ask, and those calls. A moved edge may change nothing at all
    (people > 0 or >= 0, when nobody adds nothing), and then no test could
    notice it."""

    names, calls = heads_of(source), calls_in(source)
    copy = "\n".join(moved[a:b].strip() for a, b in _blocks(moved, r"(?m)^[ \t]*fn \w+[^{\n]*"))
    copy = "".join(bit if n % 2 else re.sub(r"(?<!\.)\b(\w+)\(", lambda m: f"{m[1]}__moved(" if m[1] in names else m[0], bit)
                   for n, bit in enumerate(QUOTED.split(copy)))
    plain = without_tests(source)
    inside = {float(n) for n in NUMBER.findall(plain)}
    asked: list[str] = []

    def add(call: str) -> None:
        if call not in asked:
            asked.append(call)

    for name, given in calls:
        add(f"{name}({given})")
        texts = [m.span() for m in re.finditer(r'"(?:\\.|[^"\\])*"', given)]
        spots = [m for m in NUMBER.finditer(given) if not any(a <= m.start() < b for a, b in texts)]
        near = {float(m[0]) for m in spots}
        near |= inside | {a + b for a in near for b in inside} | {a - b for a in near for b in inside}
        for m in spots:
            for value in sorted(near):
                add(f"{name}({given[:m.start()]}{value:g}{given[m.end():]})")
        for a, b in texts:
            for size in sorted({0, *(int(n) for n in inside if 0 < n <= 60 and n == int(n))}):
                add(f'{name}({given[:a]}"{"a" * size}"{given[b:]})')
    # Two numbers that stand in one order in every call you see (a low limit
    # and a high one) keep it: a check with low above high helps nobody.
    seen = [(name, _numbers(given)) for name, given in calls]

    def fair(call: str) -> bool:
        name, given = call[:-1].split("(", 1)
        mine = _numbers(given)
        like = [row for other, row in seen if other == name and len(row) == len(mine)]
        return all((mine[i] - mine[j]) * way >= 0 for i in range(len(mine)) for j in range(i) for way in (1, -1)
                   if like and all((row[i] - row[j]) * way > 0 for row in like))

    asked = [call for call in asked if fair(call)][:PROBES]
    lines = [f'test "{n}" {{\n  expect {call} == {call.replace("(", "__moved(", 1)}\n}}' for n, call in enumerate(asked)]
    return "\n".join([plain, copy, *lines]), asked


def rounds_down(asked: str, program: str) -> str:
    """What to say when the ask says rounded and the program only cuts off."""

    if not re.search(r"\brounded\b(?! (?:up|down))", asked, re.IGNORECASE) or ".round()" in program:
        return ""
    used = re.search(r"\.(floor|ceil)\(\)", without_tests(program))
    return (f"You asked for a rounded number, but this uses {used[1]}, which always goes {'down' if used[1] == 'floor' else 'up'}; "
            "round() goes to the nearest.") if used else ""


def told_of(program: str, got: dict[str, Any], given: dict[str, Any]) -> str:
    """The whole answer about a program. Code chooses every word of it."""

    faults, count, lines = faults_of(got), len(got.get("tests") or []), []
    if given.get("job") == "test":
        if not faults:
            lines.append("Kosika ran the program with its new test, and it passed. I chose the expected values, so read them.")
            if given.get("first"):
                lines.append(f"My first version of the test failed: {given['first']}. If that one was right, the program is wrong.")
        elif not count:
            lines.append(f"Kosika could not use my new test, so nothing was tested: {'; '.join(faults[:3])}.")
        else:
            lines.append(f"The new test does not pass: {'; '.join(faults[:3])}. Either what I expected is wrong, or your program is.")
        lines += given.get("doubts") or []
        return "\n".join([*lines, "Your program itself is unchanged."]) + "\n\n" + program.strip()
    if given.get("found"):
        lines.append("What Kosika found wrong: " + "; ".join(given["found"][:3]) + ".")
    if faults:
        lines.append(f"I did not get this right in {given.get('tries') or TRIES} tries. Kosika still finds: {'; '.join(faults[:3])}. My last program:")
    elif count:
        whose = "your" if given.get("tests") else "its"
        lines.append(f"Kosika ran {whose} {'test' if count == 1 else f'{count} tests'} on this program, and {'it' if count == 1 else 'all'} passed.")
        if not given.get("tests"):
            lines.append("The tests are part of the program, so read them too.")
    else:
        lines.append("Kosika finds no mistake in this program, but it has no tests, so nobody checked that it does what you want.")
    lines += (given.get("doubts") or []) + (given.get("notes") or [])
    now = heads_of(program)
    for name, head in (given.get("keep") or {}).items():
        if now.get(name) != head:
            lines.append(f"Look at this first: I changed the first line of {name}. It was: {head}")
    return "\n".join(lines) + "\n\n" + program.strip()


async def write(given: dict[str, Any], agent: Any, run: dict[str, Any]) -> str:
    """Write or mend a program: the model writes, Kosika tests, and the faults
    go back to the model."""

    from fastmcp import Client
    from fastmcp.client.transports import StdioTransport

    server = StdioTransport(command=given["kosika_python"], args=["-m", "kosika.mcp_server"], cwd=given["root"])
    ask, history, program, got = given["text"], [], "", {}
    tries = int(given.get("tries") or TRIES)
    spare: tuple[str, dict[str, Any]] | None = None  # it passed, but with another first line
    keep = given.get("keep") or (heads_asked(given["text"]) if given.get("job") == "write" else {})
    tried: set[str] = set()
    testing = given.get("job") == "test"
    first = ""  # what the first version of a new test expected
    ran: tuple[str, dict[str, Any]] | None = None  # the last new test that Kosika could run
    good: tuple[str, dict[str, Any], bool, list[str]] | None = None  # it passed; with what is still doubtful
    moved = False
    if given.get("found"):
        ask += "\n\nKosika finds this wrong:\n" + "\n".join(given["found"][:5])
    async with Client(server) as kosika:
        async def tested(source: str) -> dict[str, Any]:
            return (await kosika.call_tool("kosika_test", {"source": source}, raise_on_error=False)).structured_content or {}

        async def doubts(source: str) -> list[str]:
            if not testing:
                return [one for one in [rounds_down(given["text"], source)] if one]
            said = []
            for was, now, other in edges_of(source):
                if (await tested(other)).get("ok"):
                    probe, asked = probe_of(source, other)
                    found = next((int(t["name"]) for t in (await tested(probe)).get("tests") or []
                                  if not t.get("passed") and str(t.get("message")).startswith("expected ")), None)
                    if found is not None:
                        said.append(f"The test does not notice when {was} becomes {now}. A check of {asked[found]} would.")
            return said

        for n in range(1, tries + 1):
            def show(state: str, text: str = "", faults: Any = ()) -> None:
                tell({"try": {"n": n, "of": tries, "state": state, "text": text, "faults": list(faults)}})  # noqa: B023

            show("writing")
            said, history = await said_by(agent, ask, history, run, lambda text: show("writing", so_far(text)))  # noqa: B023
            fresh = program_in(said)
            if testing:  # the program is yours: only the tests are taken
                new = tests_of(fresh)
                fresh = given["source"].strip() + "\n\n" + new + "\n" if new else ""
            elif fresh and given.get("tests"):  # yours, not ones it wrote to suit itself
                fresh = without_tests(fresh) + "\n\n" + given["tests"].strip() + "\n"
            fresh, notes = tidied(fresh)
            if given.get("job") == "write":
                fresh = with_heads(fresh, keep)
            now = heads_of(fresh)
            lost = [name for name in keep if name not in now]
            if good and (not fresh or lost):
                show("unfinished", fresh)
                break
            if not fresh or lost:
                show("unfinished", fresh, [{"line": 0, "message": "It left out " + ", ".join(lost) if lost else "No test came back" if testing else "No whole program came back"}])
                ask = "Reply with only the test block, in one ```kosika block." if testing else "Reply with the whole program in one ```kosika block" + (", and keep " + ", ".join(lost) if lost else "") + "."
                continue
            show("testing", fresh)
            tell({"step": "kosika_test"})
            program, moved = fresh, LET in notes
            if testing and heads_of(given["source"]) and not any(re.search(rf"\b{name}\(", tests_of(program)[len(tests_of(given["source"])):]) for name in heads_of(given["source"])):
                got = {"ok": False, "problems": [{"message": "The new test calls none of the program's functions"}]}
            else:
                got = await tested(program)
            faults = faults_of(got)
            changed = [head for name, head in keep.items() if now[name] != head]
            if not faults and changed and spare is None:
                # A first line may be the fault itself, so this is asked once.
                spare = program, got
                show("changed", program, [{"line": 0, "message": "It changed the first line of a function, so it is asked to keep it"}])
                ask = ("You changed a function's first line, so callers of it break. If the fault can be mended inside the "
                       "function, keep this line exactly: " + "; ".join(changed) + "\nReply with the whole program in one ```kosika block.")
                continue
            if not faults:
                show("passed" if got.get("tests") else "untested", program)
                left = await doubts(program)
                again = good is None and left and n < tries
                if good is None or len(left) < len(good[3]):
                    good = program, got, moved, left
                if not again:
                    break
                ask = "It passes, but one thing is left:\n" + "\n".join(left) + (
                    "\nKeep your expect lines and add one for each of those calls. Work its value out from what the program should do. "
                    "Reply with only the test block." if testing else "\nReply with the whole program in one ```kosika block.")
                continue
            show("failed", program, marks_of(program, got))
            if good:
                break
            if testing:
                # The test may be right and the program wrong, so it is not
                # pressed to agree with the program.
                if got.get("tests"):
                    ran = program, got
                first = first or next((t["message"] for t in got.get("tests") or [] if not t.get("passed")), "")
                if program in tried:
                    break
                tried.add(program)
                if not got.get("tests"):
                    ask = ("Kosika cannot read that:\n" + "\n".join(faults[:3]) + "\nThe program has: " + "; ".join(heads_of(given["source"]).values()) + "\nA test has this shape:\n" + SHAPE
                           + "\nReply with only your test block, in that shape.")
                    continue
                ask = ("Kosika finds:\n" + "\n".join(faults[:5]) + "\nWork the expected value out again from what the program should do. "
                       "If it was right, send the same test again. Reply with only the test block.")
                continue
            ask = "Kosika finds this wrong:\n" + "\n".join(faults[:5]) + hints_for(program, faults) + "\nReply with the whole corrected program in one ```kosika block."
            same = " ".join("".join(bit for bit in QUOTED.split(program) if not bit.startswith("//")).split())
            if same in tried:
                # It is stuck on one program. A fresh start, without that
                # program to copy, gives it a chance at another.
                history, ask = [], (given["text"] + "\n\nAn earlier program was wrong. Kosika found:\n" + "\n".join(faults[:3]) + hints_for(program, faults)
                                    + "\nSolve it another way.")
                run = {**run, "model_settings": {**(run.get("model_settings") or {}), "temperature": 1.0}}
            tried.add(same)
    left = []
    if good:
        if program != good[0]:  # the window ends on the one that is given
            tell({"try": {"n": n + 1, "of": n + 1, "state": "passed" if good[1].get("tests") else "untested", "text": good[0], "faults": []}})
        program, got, moved, left = good
    if spare and faults_of(got):
        program, got = spare
    if ran and faults_of(got) and not got.get("tests"):
        program, got = ran  # a test that failed says more than one that cannot be read
    if program:
        return told_of(program, got, {**given, "first": first, "doubts": left, "notes": [LET] if moved else []})
    return f"I could not do this: in {tries} tries the model gave no whole program."


async def turn(given: dict[str, Any], model: Any) -> str:
    from pydantic_ai import Agent
    from pydantic_ai.messages import (
        ModelRequest,
        ModelResponse,
        TextPart,
        UserPromptPart,
    )

    job = given.get("job") or ""
    where = PERSONA + "\nYour model runs " + ("on this laptop." if given.get("base_url") else "at a cloud service.")
    said = {"write": CARD + "\n" + (MORE + "\n" if given.get("tries") else "") + WRITING, "mend": CARD + "\n" + MENDING, "test": CARD + "\n" + TESTING, "code": where + "\n" + CARD}.get(job, where)
    # History without instructions in it would drop them: send them each run.
    agent = Agent(model, instructions=said)
    run = {"model_settings": settings_of(given)}
    if job in ("write", "mend", "test"):
        return await write(given, agent, run)
    history: list[Any] = []
    for you, nexus in given.get("history") or []:
        history += [ModelRequest(parts=[UserPromptPart(you)]), ModelResponse(parts=[TextPart(nexus)])]
    done = await agent.run(given["text"], message_history=history, **run)
    return str(done.output).strip()


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    # One loop for every turn: Pydantic AI keeps its connections, and they
    # belong to the loop that opened them.
    loop = asyncio.new_event_loop()
    for line in iter(sys.stdin.readline, ""):
        try:
            given = json.loads(line)
            tell({"answer": loop.run_until_complete(turn(given, model_of(given)))})
        except Exception as exc:  # Studio turns this into words
            tell({"error": f"{type(exc).__name__}: {exc}"[:400]})


if __name__ == "__main__":
    main()
