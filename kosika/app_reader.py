"""Reads a brief into a plan for an app, with a small free model.

The model is never asked for a program, nor for a whole plan at once. It gets
small questions whose answers can only be ones the app builder knows:

    1. what does the app have to keep, and what is noted about each
    2. for each wish: which kind of part answers it, made of which thing
    3. for that part: its title, its conditions, what it adds up

Every answer is held to a JSON schema made for that question, which lists only
this app's own things and fields, so a part that cannot be built cannot be
answered. Code does the exact work: it cuts the brief into wishes, knows the
words that settle what a wish means (CUES), and takes out whatever the model
filled in that the wish does not say (`settled`). `account` has one row for
every sentence of the brief, so what is not built is said, not hidden.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request
from typing import Any, Callable

KINDS = ("text", "number", "happened", "due", "yesno", "choice", "link")
#: Conditions for each kind of field; the same table as ap_tests_for in
#: app_builder.kos, which checks the plan again (tests hold the two together).
TESTS = {
    "text": ("contains", "is empty", "is not empty"),
    "number": ("is", "is not", "at least", "at most", "more than", "less than"),
    "happened": ("today", "this week", "this month", "this year", "in the last days", "more days ago than"),
    "due": ("today", "overdue", "from today", "in the next days", "this week", "this month", "not set"),
    "yesno": ("yes", "no"),
    "choice": ("is", "is not"),
}
WITH_DAYS = ("in the last days", "more days ago than", "in the next days")
LOOKS = ("shadow", "hologram")
MOST = 16  # parts in one app; the builder takes no more
#: Fields for what the app works out by itself, which a person should not type.
WORKED_OUT = re.compile(r"\b(streaks?|totals?|averages?|summary|progress|skipped|missed|reminders?|history|statistics)\b|\bgoals?\b.*\bper\b")
#: Why something cannot be done, and how that is said to the person.
CANNOT = {
    "needs the internet": "it needs the internet, and the app works without",
    "needs another person or device": "it needs another person or device, and the app is only on yours",
    "needs photos, sound or a map": "the app keeps words, numbers and days, not photos, sound or maps",
    "needs advice or guessing": "the app counts and lists, and does not give advice of its own",
    "is something else": "there is no part for that yet",
}
#: Words that ask to be told while the app is shut, which a page cannot do.
ALERTS = re.compile(r"\b(remind\w*|alerts|alerting|(?<!most )(?<!more )(?<!feel )(?<!feeling )(?<!be )(?<!am )(?<!stay )alert|notif\w*|nudge\w*|warn\w*|ping\w*|let me know|tell me when)\b", re.I)

THINGS = """You plan a small app that one person uses on their own phone or computer. Decide what the app keeps.
A thing is something the person adds again and again, such as a repair, a car or a plant. Most apps need one to three things. Do not make a thing for a report, a chart, a reminder, a goal or a setting.
Each thing has fields: what the person types or picks for each one of them. Kinds of field:
text: words, such as a name or a note
number: an amount, such as minutes, a price or a score from 1 to 10. Say the unit in the name: "minutes", not "duration"
happened: the day it happened, for a log of what was done
due: a day still to come, such as a deadline or a planned day
yesno: something that is ticked, such as done or paid
choice: one of a few fixed words, such as low, medium, high
link: which one of another thing it belongs to
Whatever is done again and again, such as a repair, a walk or a meal, is a thing of its own, with a happened field for its day.
Never make a field for what the app can work out by itself: totals, averages, streaks, goals, plans, progress, summaries, missed days.
The first field is the text that names it, when it has a name. Anything that is logged on a day needs a happened field. Names are one or two plain words.

Example. "I want to keep track of repairs on our two cars, what they cost, and when the next service is due."
{"title":"Car care","look":"shadow","things":[{"name":"car","many":"cars","fields":[{"name":"name","kind":"text"},{"name":"next service","kind":"due"}]},{"name":"repair","many":"repairs","fields":[{"name":"what","kind":"text"},{"name":"car","kind":"link","link":"car"},{"name":"day","kind":"happened"},{"name":"cost","kind":"number"},{"name":"paid","kind":"yesno"}]}]}"""

PARTS = """You plan a small app. It has a page for each thing it keeps, where the person can already add, change, tick, find and remove them. You decide which part of the app answers one wish, and which thing that part is made of. Give one part; give two only when the wish clearly asks for two.
kept: the page of that thing is enough. "write down what I spent", "let me mark them as done"
list: only the ones that meet a condition. "what is due this week", "which ones are not done", "remind me of what is coming"
count: one figure, how many. "how many jobs are open", "a goal of three walks a week"
sum: one figure, a total, average, highest or lowest of an amount. "how much I spent this month", "my average score"
chart of counts: bars of how many, for each choice or each day, week or month. "how many repairs each month"
chart of amounts: bars of a total or average, for each choice or each day, week or month. "cost per car", "how my weight changes over time"
missed: the days with nothing logged. "show days I forgot"
streak: days in a row. "how many days I kept it up"
spread: shares work out over the days until each is due. "what to do each day until the deadline"
timer: a clock that fills in the minutes. "time my practice"
cards: the front of a card, then the back. "test me on my words"
pick: one at random. "choose a game for me"
rule: works out a new fact about each one from its own fields. "turn the score into a grade"
cannot: needs the internet, photos, a map, other people, or advice
no wish: the words ask for nothing, they only tell about the person"""

#: What is asked about a part once it is chosen.
FILL = """Say how. "title" stands above the part: two to five plain words, not a sentence. "tests" are the conditions; leave them empty unless the wish asks for only some. "by" is what the bars compare: "each day", "each week" and "each month" show how it changes over time."""
MORE = {
    "sum": ' "field" is the amount the wish speaks of.',
    "chart of amounts": ' "field" is the amount the wish speaks of. "how" is "total" unless the wish asks for an average.',
    "spread": ' "field" is how much work one of them still needs, never how much was done.',
    "timer": ' "field" is where the minutes go.',
    "rule": ' "fields" are what it is worked out from, and "says" tells a programmer in one sentence how to work it out.',
}

#: Words that settle, by themselves, which parts a wish can mean. The model
#: then only chooses between those. A wish with none of them is all its own.
CUES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (r"\b(photos?|(?<!clear )(?<!big )(?<!whole )(?<!better )(?<!full )(?<!overall )pictures?|camera|voice notes?|record my voice|maps?|gps|scan\w*|barcodes?)\b", ("cannot: needs photos, sound or a map",)),
    (r"\b(share (?:it|them|this)? ?with|invite|sync\w*|send (?:it|them) to|everyone in|other people|team ?mates can|text (?:my|him|her|them))\b", ("cannot: needs another person or device",)),
    (r"\b(weather|look up|online|from the web|website|my bank|live prices?|google|calendar app)\b", ("cannot: needs the internet",)),
    (r"\b(suggest\w*|recommend\w*|advice|advise|tips?)\b", ("cannot: needs advice or guessing",)),
    (r"\b(timer|stopwatch|pomodoro|time (?:myself|my))\b", ("timer",)),
    (r"\b(flash ?cards?|quiz\w*|test (?:me|myself)|ask me)\b", ("cards",)),
    (r"\b(streaks?|in a row|consecutive\w*)\b", ("streak",)),
    (r"\b(skipp\w+|days?\b.{0,30}\b(?:miss\w*|forg\w+|without|nothing)|(?:miss\w*|forg\w+)\b.{0,20}\bdays?|a day is missed)\b", ("missed",)),
    (r"\bremind\w*\b.*\b(?:every day|each day|daily)\b", ("missed", "streak")),
    (r"\b(at random|random\w*|surprise me|(?:pick|choose|draw) (?:one|something|a \w+) for me|can.?t decide)\b", ("pick",)),
    (r"\b(what to \w+ (?:each|every) day|until the \w+|cram\w*|(?:spread|split|divide|share) .{0,30}(?:days?|weeks?|evenly)|a bit (?:each|every) day)\b", ("spread",)),
    (r"\b(goals?|targets?|budget\w*|aim\w*|limits?|no more than|at least \w+ (?:times|minutes|hours|a))\b", ("count", "sum")),
    (r"\b(grade|convert\w*|turn .{1,40} into|work out (?:the|how)|calculate\w*)\b", ("rule", "sum")),
    (r"\b(over time|trends?|patterns?|compare\w*|(?:each|every|per|by|a) (?:day|week|month)|weekly|monthly|chang\w+|grow\w*|goes up|graph|chart)\b", ("chart of counts", "chart of amounts")),
    (r"^(?:\W*and\W+)?list\b|\blist (?:of )?(?:the|all|my|every|only)\b", ("list",)),
    (r"\b(how many|count|number of)\b", ("count", "chart of counts")),
    (r"\b(how much|totals?|averages?|sum|spent|spend|most|least|highest|lowest)\b", ("sum", "chart of amounts")),
    (r"\b(remind\w*|alert\w*|notif\w*|warn\w*|due|overdue|coming up|upcoming|next up|running (?:low|out)|low on|unresolved|unfinished|still open|not (?:yet )?(?:done|finished|paid)|need to|want to \w+ next|highlight|flag\w*)\b", ("list",)),
)
LOGS = re.compile(r"^(?:(?:it|and|also|please|should|could|would|can|i|the app|be able|to|let|me|quickly|easily|simply|want|need|a place|somewhere|help)\W+)*(?:add|write|log|note|mark|tick|check off|record|keep|track|update|jot|save|enter|put|store|change|edit|tag|rate|have)\b", re.I)
#: A few parts are only ever what somebody asked for by name.
RARE = ("timer", "cards", "streak", "pick", "spread", "rule", "missed")
GOAL = re.compile(next(look for look, parts in CUES if parts == ("count", "sum")), re.I)


class ReadError(ValueError):
    """The brief could not be read. The message is safe to show."""


class Asker:
    """One model in Ollama on this computer, asked with a schema."""

    def __init__(self, model: str, address: str = "http://127.0.0.1:11434", timeout: float = 600) -> None:
        self.model, self.address, self.timeout = model, address, timeout
        self.asked: list[dict[str, Any]] = []

    def __call__(self, name: str, system: str, user: str, schema: dict[str, Any], most: int) -> Any:
        said = self.words(name, system, user, most, schema)
        try:
            return json.loads(said)
        except ValueError as exc:
            raise ReadError(f"The model's answer about {name} broke off.") from exc

    def words(self, name: str, system: str, user: str, most: int, schema: dict[str, Any] | None = None) -> str:
        """The model's reply as it is, held to a schema when there is one."""

        body = {"model": self.model, "stream": False, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "options": {"temperature": 0, "num_predict": most, "num_ctx": 8192}}
        if schema is not None:
            body["format"] = schema
        if self.model.startswith("qwen3"):
            body["think"] = False  # other models refuse a word about thinking
        began = time.monotonic()
        request = urllib.request.Request(self.address + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as answer:
                said = str(json.loads(answer.read())["message"]["content"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ReadError(f"The model {self.model} did not answer: {exc}") from exc
        self.asked.append({"question": name, "answer": said, "seconds": round(time.monotonic() - began, 1)})
        return said


# ------------------------------------------------------------ the questions

def _record(**fields: Any) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


#: A length in the schema would make the model's answer many times slower: the
#: grammar it is held to writes out every length. The code cuts instead.
WORDS = {"type": "string"}


def _list(items: dict[str, Any], least: int, most: int) -> dict[str, Any]:
    return {"type": "array", "items": items, "minItems": least, "maxItems": most}


def things_schema() -> dict[str, Any]:
    plain = _record(name=WORDS, kind={"enum": ["text", "number", "happened", "due", "yesno"]})
    choice = _record(name=WORDS, kind={"const": "choice"}, options=_list(WORDS, 2, 8))
    link = _record(name=WORDS, kind={"const": "link"}, link=WORDS)
    thing = _record(name=WORDS, many=WORDS, fields=_list({"anyOf": [plain, choice, link]}, 1, 8))
    return _record(title=WORDS, look={"enum": list(LOOKS)}, things=_list(thing, 1, 5))


def _tests_schema(thing: dict[str, Any]) -> dict[str, Any]:
    ways = []
    for field in thing["fields"]:
        name, kind = {"const": field["name"]}, field["kind"]
        if kind == "link":
            continue
        if kind == "choice":
            ways.append(_record(field=name, **{"is": {"enum": list(TESTS[kind])}}, value={"enum": field["options"]}))
            continue
        bare = [t for t in TESTS[kind] if t not in WITH_DAYS and kind not in ("number",) and t != "contains"]
        if bare:
            ways.append(_record(field=name, **{"is": {"enum": bare}}))
        if kind in ("happened", "due"):
            ways.append(_record(field=name, **{"is": {"enum": [t for t in TESTS[kind] if t in WITH_DAYS]}}, value={"type": "integer", "minimum": 1, "maximum": 366}))
        if kind == "number":
            ways.append(_record(field=name, **{"is": {"enum": list(TESTS[kind])}}, value={"type": "number"}))
        if kind == "text":
            ways.append(_record(field=name, **{"is": {"const": "contains"}}, value=WORDS))
    return _list({"anyOf": ways}, 0, 2) if ways else {"type": "array", "maxItems": 0}


#: Numbers that say which one, not how much: adding them up means nothing.
LABEL = re.compile(r"\b(?:number|no|nr|id|code|year|phone|page|level|position|order)$")
#: "work out the grade", "turn the height into a size": what a rule gives.
WORKS_OUT = re.compile(r"\b(?:(?:work out|calculate|figure out) (?:the |a |an |its |my )?|turn .{1,40} into (?:a |an |the )?)([a-z]+)", re.I)
#: Numbers nobody knows yet when the thing is written down.
LATER = re.compile(r"\b(?:actual\w*|really|spent|logged|so far)\b", re.I)
#: Words for having come to the end of something, and for a day that says when.
FINISHED = re.compile(r"\b(?:finish\w*|complet\w*|done|ended|(?:have|['’]ve|has) read|read in|returned|closed)\b", re.I)
ENDING = re.compile(r"\b(?:end|ended|finish|finished|completed?|completion|returned|closed|done|read)\b")


def choices(things: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    """For each kind of part, the things it can be made from, and what is left
    to say about it. Only parts that can be built are here."""

    out: dict[str, dict[str, dict[str, Any]]] = {}
    for thing in things:
        of = {k: [f["name"] for f in thing["fields"] if f["kind"] == k] for k in KINDS}
        title, tests = WORDS, _tests_schema(thing)
        plain = [n for k in ("number", "text", "choice", "yesno") for n in of[k]]
        of["number"] = [n for n in of["number"] if not LABEL.search(n)]
        amount, how = {"enum": of["number"]}, {"enum": ["total", "average", "highest", "lowest"]}
        days = ["each day", "each week", "each month"] if of["happened"] or of["due"] else []
        by = [*of["choice"], *of["link"], *of["yesno"], *of["text"][:1], *days]
        ways: dict[str, dict[str, Any] | None] = {
            "kept": {},
            "list": _record(title=title, tests=tests), "pick": _record(title=title, tests=tests),
            "count": _record(title=title, tests=tests),
            "sum": _record(how=how, field=amount, title=title, tests=tests) if of["number"] else None,
            "chart of counts": _record(by={"enum": by}, title=title, tests=tests) if by else None,
            "chart of amounts": _record(how=how, field=amount, by={"enum": by}, title=title, tests=tests) if by and of["number"] else None,
            "timer": _record(field=amount, title=title) if of["number"] else None,
            "spread": _record(field=amount, title=title) if of["number"] and _due(things, thing) else None,
            "missed": _record(title=title, tests=tests) if of["happened"] else None,
            "streak": _record(title=title, tests=tests) if of["happened"] else None,
            "cards": _record(front={"enum": of["text"]}, back={"enum": of["text"]}, title=title) if len(of["text"]) > 1 else None,
            "rule": _record(title=title, how={"enum": ["text", "number"]}, fields=_list({"enum": plain}, 1, 3), says=WORDS) if plain else None,
        }
        for does, way in ways.items():
            if way is not None:
                out.setdefault(does, {})[thing["name"]] = way
    return out


def meant(wish: str, ways: dict[str, Any]) -> list[str]:
    """The parts the words of a wish point to; every common one when they
    point to none."""

    found = [part for look, parts in CUES if re.search(look, wish, re.I) for part in parts]
    cannot = [part for part in found if part.startswith("cannot")]
    if cannot:
        return cannot[:1]
    named = [part for part in found if part in RARE and part in ways]
    # "Set a goal per week" is a figure with a limit, not a chart; a timer
    # "to log how long I studied" is a timer.
    likely = named or [part for part in (("count", "sum") if GOAL.search(wish) else found) if part in ways]
    if LOGS.search(wish.strip()) and not named and not GOAL.search(wish):
        # "Log how many pages I read" is a page to fill in, not a figure.
        return ["kept", *(["chart of amounts", "chart of counts"] if re.search(r"\b(?:over time|trends?|patterns?|compare)\b", wish, re.I) else [])]
    return list(dict.fromkeys(likely)) or [part for part in ways if part not in RARE] + ["cannot", "no wish"]


#: Words that ask for something to be pointed out, which a page of all of them does not.
POINTS = re.compile(r"\b(flag\w*|highlight\w*|point out|running (?:low|out)|low on|spot|(?:show|tell|see|know)(?: me)? (?:which|when|what|who))\b", re.I)
SAID_AS = {"streak": "days in a row", "missed": "missed days", "timer": "a timer", "cards": "cards", "spread": "a plan over the days", "pick": "a pick at random"}


def unmet(wish: str, parts: list[dict[str, Any]]) -> list[str]:
    """What the words of a wish plainly name and none of its parts does. A
    wish can ask for two things; half of it is not all of it."""

    does = {p["does"] for p in parts}
    named = [SAID_AS[one[0]] for look, one in CUES if len(one) == 1 and one[0] in SAID_AS and one[0] not in does and re.search(look, wish, re.I)]
    return named + (["a goal or limit"] if GOAL.search(wish) and not any(p["limit"] or p["does"] == "spread" for p in parts) else [])


def which_schema(ways: dict[str, dict[str, dict[str, Any]]], likely: list[str], most: int) -> dict[str, Any]:
    some = [_record(part={"const": does}, of={"enum": list(ways[does])}) for does in likely if does in ways]
    if "cannot" in likely:
        some += [_record(part={"const": "cannot"}, why={"enum": list(CANNOT)}), _record(part={"const": "no wish"})]
    return _record(answer=_list({"anyOf": some}, 1, most))


NUMBERS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


DONE = re.compile(r"\b(?:done|finished|completed?|paid|bought|read|watered|returned|submitted|resolved|closed)\b")


def _numbers(wish: str) -> list[float]:
    """The numbers in a wish, in figures or in words."""

    return [float(w.replace(",", "")) if w[0].isdigit() else float(NUMBERS.index(w)) for w in re.findall(r"\d[\d,]*(?:\.\d+)?|\b(?:" + "|".join(NUMBERS) + r")\b", wish.lower())]


def _said_in(value: Any, wish: str) -> bool:
    return float(value) in _numbers(wish)


def settled(part: dict[str, Any], wish: str, thing: dict[str, Any]) -> dict[str, Any]:
    """A part with nothing in it that the wish does not say. A small model
    fills in every blank it is given."""

    kinds = {f["name"]: f["kind"] for f in thing["fields"]}
    tests = []
    for test in part["tests"]:
        kind = kinds[test["field"]]
        if test["is"] in WITH_DAYS and not _said_in(test["value"], wish):
            test = {**test, "value": "7"}
        if kind == "number" and not _said_in(test["value"], wish) or test["is"] == "contains" and test["value"].lower() not in wish.lower():
            continue
        if kind in ("happened", "due") and part["by"].startswith("each "):
            continue
        tests.append(test)
    if part["does"] in ("missed", "streak"):
        tests = []
    if part["by"].startswith("each "):  # "a weekly summary" is by the week
        said = [each for each, look in (("each day", r"\b(?:days?|daily)\b"), ("each week", r"\bweek(?:s|ly)?\b"), ("each month", r"\bmonth(?:s|ly)?\b")) if re.search(look, wish, re.I)]
        if len(said) == 1:
            part = {**part, "by": said[0]}
    happened = [f["name"] for f in thing["fields"] if f["kind"] == "happened"]
    day = next(iter(happened), "")
    ended = next((n for n in happened if ENDING.search(n)), "") if FINISHED.search(wish) or (GOAL.search(wish) and part["how"] == "count") else ""
    if ended and ended != day and part["does"] in ("number", "chart", "streak", "missed"):
        # "Books I have read this month" goes by the day they were finished.
        day, part = ended, {**part, "on": ended}
        tests = [{**t, "field": day} if t["field"] in happened else t for t in tests]
    span = next((is_ for look, is_ in ((r"\bweek(?:ly|s)?\b", "this week"), (r"\bmonth(?:ly|s)?\b", "this month"), (r"\byear(?:ly|s)?\b", "this year"), (r"\b(?:today|daily|a day|each day|every day|per day)\b", "today")) if re.search(look, wish, re.I)), "")
    if part["does"] == "number":
        if day and span and not any(kinds[t["field"]] == "happened" for t in tests):
            tests.append({"field": day, "is": span, "value": ""})
        if GOAL.search(wish):
            said = _numbers(re.sub(r"\b(?:every|per|in) (?:one )?(?:day|week|month|year)\b", "", wish))
            part = {**part, "limit": f"{said[0]:g}" if said else "ask"}
    if part["does"] == "list" and not tests:
        due = next((f["name"] for f in thing["fields"] if f["kind"] == "due"), "")
        done = next((f["name"] for f in thing["fields"] if f["kind"] == "yesno" and DONE.search(f["name"])), "")
        if done and re.search(r"\b(?:open|not|un\w+|left|remind\w*|to do|need to|still)\b", wish, re.I):
            tests.append({"field": done, "is": "no", "value": ""})
        if due and re.search(r"\b(?:remind\w*|due|coming|upcoming|next|soon|time)\b", wish, re.I):
            tests.append({"field": due, "is": span if span in ("today", "this week", "this month") else "in the next days", "value": "" if span in ("today", "this week", "this month") else "7"})
    return {**part, "tests": tests}


def _due(things: list[dict[str, Any]], thing: dict[str, Any]) -> bool:
    names = [f["link"] for f in thing["fields"] if f["kind"] == "link"]
    return any(f["kind"] == "due" for t in things if t is thing or t["name"] in names for f in t["fields"])


# ------------------------------------------------------- what code settles

def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def sentences(brief: str) -> list[tuple[str, bool]]:
    """Each sentence, with whether it opens a line of a list."""

    out: list[tuple[str, bool]] = []
    for line in brief.splitlines():
        bare = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", line)
        out += [(s.strip(), bare != line and at == 0) for at, s in enumerate(re.split(r"(?<=[.!?])\s+", bare.strip())) if re.search(r"\w", s)]
    return out


#: Verbs that begin a new wish in the middle of a sentence.
VERBS = ("add|alert|allow|ask|calculate|choose|compare|count|draw|find|flag|give|group|have|help|highlight|keep|let|list|log|mark|note|notify|pick|plan|quiz|record|remember|remind|save|"
         "see|send|set|share|show|sort|split|spread|store|suggest|sum|tag|tell|test|tick|time|total|track|update|warn|work out|write")
JOINED = re.compile(rf"\s*(?:[,;]|\s[—–-])\s*(?:(?:and|or|also|then|plus)\s+)*(?=(?:{VERBS})\b)|\s+(?:and|plus)\s+(?:also\s+)?(?=(?:let|show|remind|tell|flag|warn|keep|give|send|help|suggest)\s)", re.I)
#: What the app is for, not one thing it should do.
ABOUT = re.compile(r"^(?:hi|hello|hey|thanks?|please|basically)?\W*(?:i(?:['’]m| am| have| need| want|['’]d like| would like| was| keep| always| often)|we |my |the app is|this is|(?:he|she|they)(?:['’]s|['’]re| is| are| has| have)\b)", re.I)
ASKS = re.compile(rf"\b(?:should|must|could|can it|it needs to|has to|let me|show me|remind me|tell me|(?:i|we) (?:want|need|would like|like) (?:it )?to|i['’]d like (?:it )?to|i can|{VERBS})\b", re.I)


def wishes_of(brief: str) -> list[tuple[str, bool]]:
    """Every wish in the person's own words, with whether it asks for
    something. No sentence is left out, so nothing can go missing unseen."""

    out: list[tuple[str, bool]] = []
    for sentence, listed in sentences(brief):
        if re.fullmatch(r"[^.!?]{0,60}:", sentence) or len(_plain(sentence).split()) < 2:
            continue  # "It should:" above a list
        parts: list[str] = []
        for bit in JOINED.split(sentence):
            if parts and (len(_plain(bit).split()) < 3 or len(_plain(parts[-1]).split()) < 3):
                parts[-1] = sentence[sentence.index(parts[-1]):sentence.index(bit, sentence.index(parts[-1]) + len(parts[-1])) + len(bit)]
            else:
                parts.append(bit)
        for at, bit in enumerate(parts):
            about = bool(ABOUT.search(bit)) and not re.search(r"\b(?:i|we) (?:also )?(?:want|need|would like)(?: it)? to (?!make|build|have an app)|\bto (?:see|know|find)\b", bit, re.I)
            mere = about and (re.search(r"\bapp\b", bit, re.I) or not re.search(r"\bshould|let me|show me|remind me\b", bit, re.I))
            # A line of a list is a wish whatever verb it opens with.
            out.append((bit.strip(" ,;"), not mere and (bool(ASKS.search(bit)) or (listed and at == 0))))
    return out


def _singular(word: str) -> str:
    return re.sub(r"(?<=[^s])s$", "", _plain(word))


def mended(things: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The things with small slips put right: names in plain lower case, links
    that lead somewhere, nothing twice."""

    out: list[dict[str, Any]] = []
    for thing in things:
        name = " ".join(re.sub(r"[^a-z0-9 ]", " ", thing["name"].lower()).split())
        if not name or any(name == t["name"] for t in out):
            continue
        many = " ".join(re.sub(r"[^a-z0-9 ]", " ", thing["many"].lower()).split())
        fields: list[dict[str, Any]] = []
        for field in thing["fields"]:
            called = " ".join(re.sub(r"[^a-z0-9 ]", " ", field["name"].lower().replace("_", " ")).split())
            if not called or WORKED_OUT.search(called) or any(called == f["name"] for f in fields):
                continue
            options = list(dict.fromkeys(o.strip().lower() for o in field.get("options", []) if o.strip()))
            kind = "text" if field["kind"] == "choice" and len(options) < 2 else field["kind"]
            fields.append({"name": called, "kind": kind, "options": options if kind == "choice" else [], "link": field.get("link", "").strip().lower() if kind == "link" else ""})
        if fields:
            out.append({"name": name, "many": many, "fields": fields})
    names = {_singular(t["name"]): t["name"] for t in out} | {_singular(t["many"]): t["name"] for t in out}
    before: list[str] = []
    for thing in out:
        for field in thing["fields"]:
            if field["kind"] == "link":
                to = names.get(_singular(field["link"])) or names.get(_singular(field["name"]), "")
                # A thing may link only to one before it, so no two can wait
                # for each other to be filled in.
                field["link"] = to
                if not to or to == thing["name"] or to not in before and thing["name"] in _links(out, to):
                    field["kind"], field["link"] = "text", ""
        before.append(thing["name"])
    for thing in out:
        # "topics" written beside an exam, when topics are kept by themselves
        # and say which exam they belong to.
        thing["fields"] = [f for f in thing["fields"] if f["kind"] == "link" or names.get(_singular(f["name"]), thing["name"]) == thing["name"]] or thing["fields"]
    linked = {f["link"] for t in out for f in t["fields"] if f["kind"] == "link"}
    for thing in out:
        texts = [f for f in thing["fields"] if f["kind"] == "text"]
        if (thing["name"] in linked and not texts) or all(f["kind"] == "yesno" for f in thing["fields"]):
            thing["fields"].insert(0, {"name": "name", "kind": "text", "options": [], "link": ""})
    return out


def _links(things: list[dict[str, Any]], name: str, seen: tuple[str, ...] = ()) -> set[str]:
    """Every thing that one links to, directly or through another."""

    out: set[str] = set()
    for thing in things:
        if thing["name"] == name:
            for field in thing["fields"]:
                to = field["link"]
                if to and to not in seen:
                    out |= {to} | _links(things, to, (*seen, name))
    return out


def part_of(does: str, thing: str, answer: dict[str, Any], wish: int) -> dict[str, Any]:
    """A part as the builder wants it."""

    def told(value: Any) -> str:
        return f"{value:g}" if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)

    kind = {"count": "number", "sum": "number", "chart of counts": "chart", "chart of amounts": "chart"}.get(does, does)
    tests = [{"field": t["field"], "is": t["is"], "value": told(t.get("value", ""))[:40]} for t in answer.get("tests", [])]
    title = " ".join(re.sub(r"[^\w\s'’,&%-]", " ", answer["title"]).split())[:50].strip() or f"{thing} {kind}"
    return {"does": kind, "title": title[:1].upper() + title[1:], "thing": thing, "how": answer.get("how", "count" if kind in ("number", "chart") else ""),
            "field": answer.get("field", answer.get("front", "")), "by": ", ".join(dict.fromkeys(answer["fields"])) if kind == "rule" else answer.get("by", answer.get("back", "")),
            "on": "", "limit": "", "tests": [t for i, t in enumerate(tests) if t not in tests[:i]], "code": "", "wish": wish, **({"says": answer["says"][:300]} if kind == "rule" else {})}


#: "for which exam", "per bed": what a figure is to be split by.
SPLIT = re.compile(r"\b(?:(?:for|by|from|in|on|to) (?:which|what|each|every)|by|per)\s+(?:of )?(?:my |the )?([a-z]+(?: [a-z]+)?)", re.I)

#: "which topics come up often": how often each topic, so split by topic.
OFTEN = re.compile(r"\b(?:which|what)\s+([a-z]+(?: [a-z]+)?)\b.*\b(?:often|most|least|frequent\w*|common\w*|usually)\b", re.I)
OVER_TIME = re.compile(r"\b(?:over time|trends?|(?:each|every|per|by|a) (?:day|week|month)|daily|weekly|monthly|grow\w*|chang\w+)\b", re.I)


def split_by(wish: str, thing: dict[str, Any], things: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """What the wish wants its figures split by, each with the field that
    does it, or "" where the thing has none, neither itself nor one link on."""

    ways: dict[str, str] = {}
    for field in thing["fields"]:
        if field["kind"] == "link":
            other = next(t for t in things if t["name"] == field["link"])
            for far in other["fields"]:
                if far["kind"] in ("link", "choice"):
                    ways.setdefault(_singular(far["link"] or far["name"]), f"{field['name']}.{far['name']}")
    for field in thing["fields"]:
        if field["kind"] in ("link", "choice"):
            ways |= {_singular(field["name"]): field["name"], _singular(field["link"] or field["name"]): field["name"]}
    if OFTEN.search(wish):  # words can be counted too, when they are what is asked about
        ways = {_singular(f["name"]): f["name"] for f in thing["fields"] if f["kind"] == "text"} | ways
    known = {_singular(n) for t in things for n in (t["name"], t["many"])} | {_singular(f["name"]) for t in things for f in t["fields"] if f["kind"] == "choice"}
    out = []
    for found in [*SPLIT.finditer(wish), *OFTEN.finditer(wish)]:
        words = found[1].lower().split()
        name = next((w for w in (_singular(" ".join(words)), _singular(words[0])) if w in ways or w in known), "")
        if name and name != _singular(thing["name"]) and name not in [n for n, _ in out]:
            out.append((name, ways.get(name, "")))
    return out


def titled(part: dict[str, Any], thing: dict[str, Any]) -> str:
    """What stands above a figure or a chart, said by code: a small model
    writes "minutes" above a count of days."""

    many, spans = thing["many"], {"happened": "", "due": ""}
    kinds = {f["name"]: f["kind"] for f in thing["fields"]}
    said = []
    for test in part["tests"]:
        kind, how, value = kinds[test["field"]], test["is"], test["value"]
        if kind in spans:
            said.append({"in the last days": f"in the last {value} days", "in the next days": f"in the next {value} days", "more days ago than": f"more than {value} days ago", "not set": "without a day"}.get(how, how))
        elif kind == "yesno":
            said.append(test["field"] if how == "yes" else f"not {test['field']}")
        else:
            said.append(f"{test['field']} {how} {value}".strip())
    if part["how"] == "count":
        whole = many
    else:
        whole = {"total": "", "average": "average ", "highest": "highest ", "lowest": "lowest "}[part["how"]] + part["field"]
    if part["by"]:
        whole += " by " + part["by"].removeprefix("each ").split(".")[-1]
    return (whole + (" " + ", ".join(said) if said else ""))[:58]


def _same(one: dict[str, Any], two: dict[str, Any]) -> bool:
    return all(one[k] == two[k] for k in ("does", "thing", "how", "field", "by", "on", "tests")) and one["does"] != "rule"


def told_things(things: list[dict[str, Any]]) -> str:
    """The things in words, for the questions about wishes."""

    def field(f: dict[str, Any]) -> str:
        more = {"choice": "one of " + ", ".join(f["options"]), "link": "which " + f["link"], "happened": "the day it happened", "due": "a day to come", "yesno": "a tick", "number": "a number", "text": "words"}
        return f"{f['name']} ({more[f['kind']]})"

    return "\n".join(f"- {t['name']}: " + ", ".join(field(f) for f in t["fields"]) for t in things)


# ----------------------------------------------------------------- the whole

def read(brief: str, ask: Callable[..., Any], tell: Callable[[str], None] = lambda _t: None) -> dict[str, Any]:
    """The plan and the account. `ask` is an Asker, or a stand-in in tests."""

    wishes = wishes_of(brief)
    tell("Deciding what the app keeps")
    got = ask("the things", THINGS, brief, things_schema(), 900)
    things = mended(got["things"])
    if not things:
        raise ReadError("I could not tell what the app should keep. Say what you would write down in it.")
    for thing in things:
        # What is logged daily, or after each time, needs the day it was.
        named = rf"(?:{re.escape(thing['name'])}|{re.escape(thing['many'])})"
        if not any(f["kind"] in ("happened", "due") or f["name"] == "day" for f in thing["fields"]) and re.search(rf"\b(?:daily|after (?:each|every)|(?:each|every) time|log)\b[^.!?\n]*\b{named}\b", brief, re.I):
            thing["fields"].append({"name": "day", "kind": "happened", "options": [], "link": ""})
    ways, listed = choices(things), told_things(things)
    parts: list[dict[str, Any]] = []
    account: list[dict[str, Any]] = []

    def put(part: dict[str, Any], row: dict[str, Any]) -> None:
        same = next((p for p in parts if _same(p, part)), None)
        if same is None and len(parts) < MOST:
            taken = [p["title"].lower() for p in parts] + ["at a glance", "start here"]
            while part["title"].lower() in taken:
                part["title"] += f" ({part['thing']})" if f"({part['thing']})" not in part["title"] else " again"
            parts.append(part)
            same = part
        if same is None:
            row["why"] = f"one app holds {MOST} parts, and it is full"
        elif parts.index(same) + 1 not in row["parts"]:
            row["parts"].append(parts.index(same) + 1)

    for number, (wish, asks) in enumerate(wishes, 1):
        tell(f"Finding a part for wish {number} of {len(wishes)}: {wish[:80]}")
        about = f"What the app keeps:\n{listed}\n\nThe wish: {wish}"
        row: dict[str, Any] = {"wish": number, "words": wish, "state": "built", "parts": [], "kept": [], "why": ""}
        if not asks:
            account.append({**row, "state": "said"})
            continue
        likely = meant(wish, ways)
        ways_here = ways
        if GOAL.search(wish):
            # Spending is held against a limit; the limits are not added up.
            done = {does: {of: way for of, way in own.items() if not re.search(r"\b(?:goals?|limits?|budgets?|targets?)\b", of)} for does, own in ways.items()}
            ways_here = {does: done[does] or own for does, own in ways.items()}
        if likely[0].startswith("cannot: "):
            chosen = [{"part": "cannot", "why": likely[0].removeprefix("cannot: ")}]
        elif len(likely) == 1 and len(ways_here[likely[0]]) == 1:
            chosen = [{"part": likely[0], "of": next(iter(ways_here[likely[0]]))}]
        else:
            chosen = ask(f"wish {number}", PARTS, about, which_schema(ways_here, likely, 3 if likely[0] == "kept" else 1 if len(likely) == 1 or GOAL.search(wish) else 2), 120)["answer"]
        counted = re.search(r"\b(?:\d+|" + "|".join(NUMBERS[1:]) + r") (?:more )?([a-z]+)", wish, re.I) if GOAL.search(wish) else None
        goal_of = next((t["name"] for t in things if counted and _singular(counted[1]) in (_singular(t["name"]), _singular(t["many"]))), "")
        if goal_of and likely[0] in ("count", "sum"):
            chosen = [{"part": "count", "of": goal_of}]  # "one book a week" counts books
        for one in [c for i, c in enumerate(chosen) if c not in chosen[:i]]:
            does = one["part"]
            if does == "cannot":
                row["why"] = CANNOT[one["why"]]
            if does == "no wish":
                row["why"] = "I was not sure what this asks for"
            if does == "kept":
                row["kept"].append(one["of"])
            if does not in ways or does == "kept":
                continue
            thing = next(t for t in things if t["name"] == one["of"])
            answer = ask(f"wish {number}, {does} of {one['of']}", PARTS, f"{about}\n\nThe part: {does}, of {one['of']}. {FILL}{MORE.get(does, '')}", ways[does][one["of"]], 200)
            part = settled(part_of(does, one["of"], answer, number), wish, thing)
            if part["does"] == "cards" and part["field"] == part["by"]:
                continue
            if part["does"] == "list" and not part["tests"]:
                row["kept"].append(one["of"])  # all of them: that is their own page
                continue
            if part["does"] == "number" and part["how"] == "count" and not part["tests"] and not part["limit"] and (len(chosen) > 1 or not re.search(r"\b(?:how many|count|number)\b", wish, re.I)) and not re.search(rf"\bhow many (?:{re.escape(thing['many'])}|{re.escape(thing['name'])})\b", wish, re.I):
                continue
            if part["does"] in ("number", "chart"):
                part["title"] = titled(part, thing)
            elif part["does"] in ("missed", "streak"):
                part["title"] = "Days in a row" if part["does"] == "streak" else "Days with nothing logged"
            part["title"] = part["title"][:1].upper() + part["title"][1:]
            put(part, row)
        figures = [parts[n - 1] for n in row["parts"] if parts[n - 1]["does"] in ("number", "chart") and not parts[n - 1]["limit"]]
        for name, by in split_by(wish, next(t for t in things if t["name"] == figures[0]["thing"]), things) if figures else []:
            if by and not any(p["by"] == by for p in figures):
                # The figure is there, but not split the way the wish says.
                also = {**figures[0], "does": "chart", "by": by}
                if figures[0]["wish"] == number and figures[0]["by"].startswith("each ") and not OVER_TIME.search(wish):
                    # Nobody asked for time: this is the chart that was meant.
                    at = parts.index(figures[0])
                    parts.pop(at)
                    row["parts"] = [n - (n > at + 1) for n in row["parts"] if n != at + 1]
                put({**also, "title": (t := titled(also, next(t for t in things if t["name"] == also["thing"])))[:1].upper() + t[1:]}, row)
            if not by:
                row["why"] = f"it does not split this by {name}"
        made = bool(row["parts"] or row["kept"])
        short = unmet(wish, [parts[n - 1] for n in row["parts"]])
        if made and short and not row["why"]:
            row["why"] = "it does not have " + " or ".join(short)
        if made and (row["why"] or ALERTS.search(wish) or POINTS.search(wish) and not row["parts"]):
            row["state"] = "part"
            row["why"] = row["why"] or ("it shows this when you open it, and cannot call you while it is closed" if row["parts"] else "you can keep it there, but the app does not point it out to you")
        elif not made:
            row["state"] = "cannot"  # it was asked for, so it is owned up to
            row["why"] = row["why"] or CANNOT["is something else"]
        account.append(row)
    for part in [p for p in parts if p["does"] == "rule"]:
        # What a rule works out is not typed in as well.
        thing = next(t for t in things if t["name"] == part["thing"])
        found = WORKS_OUT.search(next(r["words"] for r in account if r["wish"] == part["wish"]))
        name = found[1].lower() if found else ""
        if name and name not in [p["title"].lower() for p in parts] and name not in part["by"].split(", "):
            part["title"] = name[:1].upper() + name[1:]
            used = {n for p in parts if p["thing"] == part["thing"] for n in (p["field"], p["by"], *p["by"].split(", "), *(t["field"] for t in p["tests"]))}
            if len(thing["fields"]) > 1 and name not in used:
                thing["fields"] = [f for f in thing["fields"] if f["name"] != name]
    for thing in things:
        # What another thing logs for this one is not typed in here as well:
        # the form would ask for it before anybody could know it.
        logged = any(f["link"] == thing["name"] for t in things if any(g["kind"] == "number" for g in t["fields"]) for f in t["fields"])
        used = {n for p in parts if p["thing"] == thing["name"] for n in (p["field"], p["by"], *p["by"].split(", "), *(t["field"] for t in p["tests"]))}
        kept = [f for f in thing["fields"] if not (logged and f["kind"] == "number" and LATER.search(f["name"]) and f["name"] not in used)]
        thing["fields"] = kept or thing["fields"]
    return {"plan": {"title": " ".join(got["title"].split()), "style": got["look"], "things": things, "parts": parts}, "account": account}
