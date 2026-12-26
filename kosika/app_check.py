"""Does a finished app do what its plan says? Judged from outside.

The builder (app_assets/app_builder.kos) has no part in this. The saved page
is opened in a real browser (page_browser.py) with no internet and used as a
person would use it: every form is filled in, things are changed and taken
away, the page is closed and opened again, and the next day comes. What each
figure, list and chart should say is worked out here a second time, in Python,
from the same things that were typed, and held against what the page shows.

The page's clock is the judge's own: it begins on a Wednesday morning, so a
run says the same whenever it is made, and "tomorrow" is a matter of moving it.

`judge` gives one entry for each check:

    {"id", "for", "what", "passed", "saw"}

`for` is the number of the wish in the brief it answers to, or 0 for what
every app must do.
"""

from __future__ import annotations

import json
import math
import random
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable

from .page_browser import Browser
from .study_check import CONTRAST, READABLE

PHONE = (360, 740)
LAPTOP = (1100, 900)
TODAY = date(2027, 3, 17)  # a Wednesday
WORDS = ("Alder", "Birch", "Cedar", "Dune", "Ember", "Fjord", "Grove", "Heath", "Inlet", "Juniper", "Kelp", "Lagoon")

#: The page's clock, and how a person's hands and eyes reach the page.
HANDS = """(() => {
  const Real = Date;
  window.__now = new Real(%d, %d, %d, 10, 0, 0).getTime();
  window.Date = class extends Real { constructor(...a) { if (a.length) super(...a); else super(window.__now); } static now() { return window.__now; } };
  const settled = async () => { for (let i = 0; i < 3; i++) await queue; if (problem.textContent) throw new Error('the app says ' + problem.textContent); };
  const seen = (e) => e.checkVisibility();
  const panel = (title) => title === '' ? document.getElementById('view') : [...document.querySelectorAll('section.card')].filter(seen).find((e) => e.firstChild.textContent === title);
  const said = (e) => e.querySelector('span').textContent;
  window.hand = {
    settled,
    async press(title, words, nth = 0) {
      const at = panel(title); if (!at) throw new Error('there is no part called ' + title);
      const all = [...at.querySelectorAll('button')].filter((e) => seen(e) && e.textContent === words);
      if (!all[nth]) throw new Error('there is no button ' + words);
      all[nth].click(); await settled();
    },
    async put(title, label, value) {
      const at = panel(title); if (!at) throw new Error('there is no part called ' + title);
      const field = [...at.querySelectorAll('label.field')].find((e) => said(e) === label);
      if (!field) throw new Error('there is no field ' + label);
      const input = field.querySelector('input, select');
      if (input.tagName === 'SELECT' && ![...input.options].some((o) => o.value === value)) throw new Error(label + ' does not offer ' + value);
      input.value = value;
      input.dispatchEvent(new Event(input.type === 'text' ? 'input' : 'change', { bubbles: true })); await settled();
    },
    value(title, label) {
      const field = [...panel(title).querySelectorAll('label.field')].find((e) => said(e) === label);
      return field ? field.querySelector('input, select').value : null;
    },
    lines(title) {  // each thing in a list: the first words of its own box
      const at = panel(title); if (!at) return null;
      return [...at.lastChild.children].filter((e) => e.className === 'stack').map((e) => e.querySelector('p').textContent);
    },
    async tick(title, line, label, on) {
      const box = [...panel(title).lastChild.children].find((e) => e.className === 'stack' && e.querySelector('p').textContent === line);
      if (!box) throw new Error('there is no line ' + line);
      const input = [...box.querySelectorAll('label.tickbox')].find((e) => said(e) === label).querySelector('input');
      if (input.checked !== on) { input.click(); await settled(); }
    },
    async on_line(title, line, words) {
      const box = [...panel(title).lastChild.children].find((e) => e.className === 'stack' && e.querySelector('p').textContent === line);
      if (!box) throw new Error('there is no line ' + line);
      const it = [...box.querySelectorAll('button')].find((e) => e.textContent === words);
      if (!it) throw new Error('there is no button ' + words + ' beside ' + line);
      it.click(); await settled();
    },
    words(title) { const at = panel(title); return at ? [...at.querySelectorAll('p, .bar > span')].filter(seen).map((e) => e.textContent) : null; },
    async later(seconds) { window.__now += seconds * 1000; },
  };
})()"""


def _big(text: str) -> str:
    return text[:1].upper() + text[1:]


def _a(name: str) -> str:
    return ("an " if name[:1] in "aeiou" else "a ") + name


def _shown(value: float) -> str:
    """A number as a person writes it: at most two decimals, halves up."""

    value = math.floor(value * 100 + 0.5) / 100
    return str(int(value)) if value == int(value) else f"{value:.2f}".rstrip("0")


def _day_words(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def fits(row: dict[str, Any], tests: list[dict[str, str]], thing: dict[str, Any], today: date) -> bool:
    """Whether a thing that was typed meets every condition of a part."""

    kinds = {f["name"]: f["kind"] for f in thing["fields"]}
    for test in tests:
        have, how, want = row[test["field"]], test["is"], test["value"]
        kind = kinds[test["field"]]
        if kind == "number":
            try:
                than = float(want)
            except ValueError:
                than = float(row[want.lower()])
            good = {"is": have == than, "is not": have != than, "at least": have >= than, "at most": have <= than, "more than": have > than, "less than": have < than}[how]
        elif kind == "yesno":
            good = have is (how == "yes")
        elif kind in ("happened", "due"):
            if how == "not set":
                good = have is None
            elif have is None:
                good = False
            else:
                away = (have - today).days
                count = int(float(want)) if want else 0
                good = {"today": away == 0, "overdue": away < 0, "from today": away >= 0, "in the next days": 0 <= away <= count,
                        "in the last days": -count < away <= 0, "more days ago than": -away > count, "this week": _monday(have) == _monday(today),
                        "this month": (have.year, have.month) == (today.year, today.month), "this year": have.year == today.year}[how]
        else:
            text = str(have)
            good = {"is": text == want, "is not": text != want, "contains": want.lower() in text.lower(), "is empty": not text.strip(), "is not empty": bool(text.strip())}[how]
        if not good:
            return False
    return True


def _counted(values: list[float], how: str) -> float:
    if how == "count":
        return len(values)
    if not values:
        return 0
    return {"total": sum(values), "average": sum(values) / len(values), "highest": max(values), "lowest": min(values)}[how]


#: Words for a remark, which a person may leave empty.
REMARK = re.compile(r"\b(?:notes?|thoughts?|comments?|remarks?|reflections?|description|details|quotes?|reason|observations?)\b")


def must_have(thing: dict[str, Any]) -> dict[str, Any] | None:
    """A field that no one can leave empty: the name of the thing, or else a
    number, since an amount that is not a number means nothing."""

    named = [f for f in thing["fields"] if f["kind"] == "text" and not REMARK.search(f["name"])]
    first = next((f for f in thing["fields"] if f["kind"] != "yesno"), None)
    if not named and first is not None and first["kind"] == "text":
        named = [first]
    return next(iter(named), None) or next((f for f in thing["fields"] if f["kind"] == "number"), None)


class Things:
    """What the judge types into the app: for every condition of the plan, some
    things that meet it, some that do not, and some just at its edge."""

    def __init__(self, plan: dict[str, Any]) -> None:
        self.plan = plan
        self.order = self._ordered()
        best: tuple[int, dict[str, list[dict[str, Any]]]] = (-1, {})
        self.told_apart: list[bool] = []
        for seed in range(150):
            rows = self._made(random.Random(seed))
            apart = [self._apart(rows, part) for part in plan["parts"]]
            if sum(apart) > best[0]:
                best, self.told_apart = (sum(apart), rows), apart
            if all(apart):
                break
        self.rows = best[1]

    def thing(self, name: str) -> dict[str, Any]:
        return next(t for t in self.plan["things"] if t["name"] == name)

    def _ordered(self) -> list[dict[str, Any]]:
        """Every thing after the ones it links to."""

        left, out = list(self.plan["things"]), []
        while left:
            free = [t for t in left if all(f["kind"] != "link" or f["link"] in [o["name"] for o in out] for f in t["fields"])]
            if not free:
                raise ValueError("the things link to each other in a ring")
            out += free
            left = [t for t in left if t not in free]
        return out

    def _apart(self, rows: dict[str, list[dict[str, Any]]], part: dict[str, Any]) -> bool:
        """Whether some of the things meet the part's conditions and some do not."""

        if not part["tests"]:
            return True
        thing = self.thing(part["thing"])
        return len({fits(row, part["tests"], thing, TODAY) for row in rows[part["thing"]]}) == 2

    def _made(self, dice: random.Random) -> dict[str, list[dict[str, Any]]]:
        rows: dict[str, list[dict[str, Any]]] = {}
        for thing in self.order:
            lists = [self._values(thing, field, rows, dice) for field in thing["fields"]]
            many = min(9, max(6, *(len(v) for v in lists)))
            rows[thing["name"]] = [{f["name"]: v[i % len(v)] for f, v in zip(thing["fields"], lists)} for i in range(many)]
        return rows

    def _values(self, thing: dict[str, Any], field: dict[str, Any], rows: dict[str, list[dict[str, Any]]], dice: random.Random) -> list[Any]:
        tests = [t for p in self.plan["parts"] if p["thing"] == thing["name"] for t in p["tests"] if t["field"] == field["name"]]
        at = thing["fields"].index(field)
        kind = field["kind"]
        out: list[Any] = []
        if kind == "text":
            texts = [f"{w} {field['name']}" for w in WORDS[at % 4:at % 4 + 9]]
            for test in tests:
                if test["is"] in ("contains", "is", "is not"):
                    texts = [t if i % 2 else f"{t} {test['value']}" for i, t in enumerate(texts)]
            named = next((f for f in thing["fields"] if f["kind"] == "text"), None) is field
            return texts if named else dice.sample(texts, len(texts)) + ([""] if tests else [])
        if kind == "number":
            out = [30, 45, 12.5, 60, 90, 20, 75]
            for test in tests:
                try:
                    edge = float(test["value"])
                except ValueError:
                    continue
                out = [edge, edge + 1, max(0, edge - 1), *out[:4]]
        elif kind in ("happened", "due"):
            sign = -1 if kind == "happened" else 1
            away = [0, 1, 2, 4, 9, 40] if kind == "happened" else [3, 0, -1, 1, 10, 6]
            for test in tests:
                if test["value"]:
                    edge = int(float(test["value"]))
                    away = [*{edge, edge + 1, edge - 1}, *away[:4]]
            out = [TODAY + timedelta(days=sign * n) for n in dict.fromkeys(away)]
            if kind == "due":
                out.append(None)
        elif kind == "yesno":
            out = [True, False, False]
        elif kind == "choice":
            out = list(field["options"])
        else:
            other = self.thing(field["link"])
            key = next(f["name"] for f in other["fields"] if f["kind"] == "text")
            out = [row[key] for row in rows[field["link"]]][:4]
            out += [t["value"] for t in tests if t["value"] in [row[key] for row in rows[field["link"]]] and t["value"] not in out]
        return dice.sample(out, len(out))


class _Judge:
    def __init__(self, browser: Browser, page: Path, plan: dict[str, Any]) -> None:
        self.b, self.page, self.plan = browser, page, plan
        self.things = Things(plan)
        self.lines: dict[str, list[str]] = {}
        self.today = TODAY
        self.clock = ""
        self.done: list[dict[str, Any]] = []
        self.home = ""

    # ------------------------------------------------------------- hands

    def do(self, name: str, *values: Any) -> Any:
        return self.b.run(f"hand.{name}({', '.join(json.dumps(v) for v in values)})")

    def set_day(self, day: date) -> None:
        if self.clock:
            self.b.call("Page.removeScriptToEvaluateOnNewDocument", identifier=self.clock)
        self.today = day
        self.clock = self.b.call("Page.addScriptToEvaluateOnNewDocument", source=HANDS % (day.year, day.month - 1, day.day))["identifier"]

    def open(self) -> None:
        self.b.open(self.page)
        self.b.run("new Promise((good, bad) => { const from = performance.now(); const look = () => kept || (document.querySelector('#view h1') && place.firstElementChild) ? hand.settled().then(hand.settled).then(good) : performance.now() - from > 15000 ? bad(new Error('the app did not start: ' + problem.textContent)) : setTimeout(look, 20); look(); })")

    def go(self, tab: str) -> None:
        self.do("press", "", tab)

    def said(self) -> str:
        """What the app answers: the words under the menu."""

        return str(self.b.run("[...document.querySelectorAll('#view > .stack > p')].map((e) => e.textContent).join(' ')"))

    def check(self, cid: str, wish: int, what: str, look: Callable[[], tuple[bool, str]]) -> bool:
        try:
            passed, saw = look()
        except Exception as exc:  # an app that breaks a check has failed it
            passed, saw = False, "it broke: " + (str(exc) or type(exc).__name__).splitlines()[0][:200]
        self.done.append({"id": cid, "for": wish, "what": what, "passed": bool(passed), "saw": saw})
        return bool(passed)

    # ---------------------------------------------------- typing things in

    def typed(self, field: dict[str, Any], value: Any) -> str:
        if value is None:
            return ""
        return value.isoformat() if isinstance(value, date) else _shown(value) if isinstance(value, (int, float)) else str(value)

    def shown(self, field: dict[str, Any], value: Any) -> str:
        return "" if value is None else _day_words(value) if isinstance(value, date) else self.typed(field, value)

    def add(self, thing: dict[str, Any], row: dict[str, Any]) -> str:
        """Fill in the form, add it, and give back its line in the list."""

        form, listed = "Add " + _a(thing["name"]), "Your " + thing["many"]
        before = Counter(self.do("lines", listed))
        for field in thing["fields"]:
            if field["kind"] != "yesno":
                self.do("put", form, _big(field["name"]), self.typed(field, row[field["name"]]))
        self.do("press", form, form)
        new = list((Counter(self.do("lines", listed)) - before).elements())
        if len(new) != 1:
            raise ValueError(f"adding {_a(thing['name'])} gave {len(new)} new lines; the app said: {self.said()}")
        for field in thing["fields"]:
            value = row[field["name"]]
            if field["kind"] == "yesno" and value:
                self.do("tick", listed, new[0], _big(field["name"]), True)
            elif field["kind"] not in ("yesno", "choice") and self.shown(field, value) not in new[0]:
                raise ValueError(f"the line does not say the {field['name']}, {self.shown(field, value)}: {new[0]}")
        return new[0]

    def keeps(self, thing: dict[str, Any]) -> tuple[bool, str]:
        self.go(_big(thing["many"]))
        rows = self.things.rows[thing["name"]]
        self.lines[thing["name"]] = [self.add(thing, row) for row in rows]
        return True, f"{len(rows)} were typed in, and each came up in the list with everything that was said about it"

    def refuses(self, thing: dict[str, Any], field: dict[str, Any]) -> tuple[bool, str]:
        self.go(_big(thing["many"]))
        form, listed = "Add " + _a(thing["name"]), "Your " + thing["many"]
        before = len(self.do("lines", listed))
        row = self.things.rows[thing["name"]][0]
        for one in thing["fields"]:
            if one["kind"] != "yesno":
                self.do("put", form, _big(one["name"]), ("many" if one["kind"] == "number" else " ") if one is field else self.typed(one, row[one["name"]]))
        self.do("press", form, form)
        said = self.said()
        self.go(_big(thing["many"]))
        for one in thing["fields"]:  # leave the form as it was found
            if one["kind"] in ("text", "number"):
                self.do("put", form, _big(one["name"]), "")
        return len(self.do("lines", listed)) == before and field["name"] in said, f"nothing was added, and the app said: {said}"

    def changes(self, thing: dict[str, Any]) -> tuple[bool, str]:
        """One more is added, changed and taken away again."""

        self.go(_big(thing["many"]))
        listed = "Your " + thing["many"]
        row = dict(self.things.rows[thing["name"]][0])
        texts = [f for f in thing["fields"] if f["kind"] == "text"]
        if texts:
            row[texts[0]["name"]] = "Zinnia"
        for field in thing["fields"]:
            if field["kind"] == "yesno":
                row[field["name"]] = False
        before = sorted(self.do("lines", listed))
        line = self.add(thing, row)
        self.do("on_line", listed, line, "Change")
        field = next((f for f in thing["fields"] if f["kind"] in ("text", "number")), None)
        if field:
            self.do("put", "Change this " + thing["name"], _big(field["name"]), "77" if field["kind"] == "number" else "Yarrow")
        self.do("press", "Change this " + thing["name"], "Save the change")
        now = self.do("lines", listed)
        changed = list((Counter(now) - Counter(before)).elements())
        if len(now) != len(before) + 1 or len(changed) != 1 or (field and ("77" if field["kind"] == "number" else "Yarrow") not in changed[0]):
            return False, "the change did not show in the list"
        self.do("on_line", listed, changed[0], "Remove")
        still = len(self.do("words", listed))
        self.do("press", listed, "Yes, remove it")
        gone = sorted(self.do("lines", listed)) == before
        return gone and still > 0, "one was changed, and was gone after a question" if gone else "the one that was removed is still there, or another one went"

    # --------------------------------------------- what each part should say

    def mine(self, part: dict[str, Any]) -> list[int]:
        thing = self.things.thing(part["thing"])
        return [i for i, row in enumerate(self.things.rows[part["thing"]]) if fits(row, part["tests"], thing, self.today)]

    def day_field(self, thing: dict[str, Any], part: dict[str, Any]) -> str:
        return part["on"] or next(f["name"] for kind in ("happened", "due") for f in thing["fields"] if f["kind"] == kind)

    def figure(self, part: dict[str, Any]) -> float:
        rows = self.things.rows[part["thing"]]
        return _counted([rows[i][part["field"]] if part["how"] != "count" else 1 for i in self.mine(part)], part["how"])

    def number(self, part: dict[str, Any]) -> tuple[bool, str]:
        want = self.figure(part)
        if not part["limit"]:
            line = next((w for w in self.do("words", "At a glance") or [] if w.startswith(part["title"] + ": ")), "nothing")
            return line == f"{part['title']}: {_shown(want)}", f"it says “{line}”; it should be {_shown(want)}"
        most = 100.0 if part["limit"] == "ask" else float(part["limit"])
        if part["limit"] == "ask":
            self.do("put", part["title"], "How much you want", "100")
        words = " / ".join(self.do("words", part["title"]))
        rest = f"{_shown(want - most)} over" if want > most else "Exactly there" if want == most else f"{_shown(most - want)} to go"
        return f"{_shown(want)} of {_shown(most)}" in words and rest in words, f"it says “{words}”; it should be {_shown(want)} of {_shown(most)}, {rest}"

    def listed(self, part: dict[str, Any]) -> tuple[bool, str]:
        got = self.do("lines", part["title"])
        want = [self.lines[part["thing"]][i] for i in self.mine(part)]
        good = sorted(got) == sorted(want) if self.today == TODAY else len(got) == len(want)
        wrong = [w.split(" · ")[0] for w in (Counter(got) - Counter(want)).elements()] if self.today == TODAY else []
        gone = [w.split(" · ")[0] for w in (Counter(want) - Counter(got)).elements()] if self.today == TODAY else []
        return good, f"{len(got)} of {len(self.things.rows[part['thing']])} are listed" + ("" if good else f"; it should be {len(want)}. Too many: {wrong}. Missing: {gone}")

    def by(self, part: dict[str, Any], row: dict[str, Any]) -> Any:
        """What a bar stands for: a field, or "topic.exam", through a link."""

        if "." not in part["by"]:
            return row[part["by"]]
        link, there = part["by"].split(".")
        other = self.things.thing(next(f["link"] for f in self.things.thing(part["thing"])["fields"] if f["name"] == link))
        key = next(f["name"] for f in other["fields"] if f["kind"] == "text")
        return next((o[there] for o in self.things.rows[other["name"]] if o[key] == row[link]), "")

    def chart(self, part: dict[str, Any]) -> tuple[bool, str]:
        thing, rows = self.things.thing(part["thing"]), self.things.rows[part["thing"]]
        mine = [rows[i] for i in self.mine(part)]
        value = (lambda r: r[part["field"]]) if part["how"] != "count" else (lambda r: 1)
        want: dict[str, float] = {}
        if part["by"].startswith("each "):
            on = self.day_field(thing, part)
            for back in range(6 if part["by"] != "each day" else 7):
                if part["by"] == "each month":
                    year, month = divmod(self.today.year * 12 + self.today.month - 1 - back, 12)
                    name, inside = f"{date(year, month + 1, 1):%b}", (lambda d, y=year, m=month + 1: (d.year, d.month) == (y, m))
                elif part["by"] == "each week":
                    first = _monday(self.today) - timedelta(days=7 * back)
                    name, inside = "Week of " + _day_words(first), (lambda d, f=first: _monday(d) == f)
                else:
                    day = self.today - timedelta(days=back)
                    name, inside = _day_words(day), (lambda d, w=day: d == w)
                want[name] = _counted([value(r) for r in mine if r[on] is not None and inside(r[on])], part["how"])
        else:
            named = lambda r: self.by(part, r)  # noqa: E731
            for name in dict.fromkeys(named(r) for r in mine):
                said = {True: "yes", False: "no", "": "not said"}.get(name, name)
                want[str(said)] = _counted([value(r) for r in mine if named(r) == name], part["how"])
        got = {}
        for line in self.do("words", part["title"]):
            found = re.match(r"(.*): (-?[\d.]+)( .*)?$", line)
            if found:
                got[found[1]] = found[2]
        return got == {k: _shown(v) for k, v in want.items()}, f"the bars say {got}" + ("" if got == {k: _shown(v) for k, v in want.items()} else f"; they should say { {k: _shown(v) for k, v in want.items()} }")

    def had(self, part: dict[str, Any]) -> set[date]:
        rows, on = self.things.rows[part["thing"]], self.day_field(self.things.thing(part["thing"]), part)
        return {rows[i][on] for i in self.mine(part) if rows[i][on] is not None}

    def missed(self, part: dict[str, Any]) -> tuple[bool, str]:
        had = self.had(part)
        days = [self.today - timedelta(days=n) for n in range(7, 0, -1)]
        want = [_day_words(d) for d in days if d not in had and had and d > min(had)]
        got = [w for w in self.do("words", part["title"]) if re.fullmatch(r"\w{3} \d+ \w{3}", w)]
        return got == want, f"it names {', '.join(got) or 'no day'}" + ("" if got == want else f"; it should name {', '.join(want) or 'none'}")

    def streak(self, part: dict[str, Any]) -> tuple[bool, str]:
        had, at, run = self.had(part), self.today, 0
        if at not in had:
            at -= timedelta(days=1)
        while at in had:
            run, at = run + 1, at - timedelta(days=1)
        line = next((w for w in self.do("words", "At a glance") or [] if w.startswith(part["title"] + ": ")), "nothing")
        return re.fullmatch(re.escape(part["title"]) + rf": {run} days?( in a row)?", line) is not None, f"it says “{line}”; it should be {run}"

    def work(self, part: dict[str, Any]) -> dict[str, tuple[float, date | None]]:
        """What a daily plan has to share out: how much, and until when."""

        thing, out = self.things.thing(part["thing"]), {}
        done = [f["name"] for f in thing["fields"] if f["kind"] == "yesno" and re.search(r"\b(done|finished|completed?|paid|bought|read|watered|returned|submitted|resolved)\b", f["name"])]
        name = next(f["name"] for f in thing["fields"] if f["kind"] == "text")
        own = next((f["name"] for f in thing["fields"] if f["kind"] == "due"), None)
        for i in self.mine(part):
            row = self.things.rows[part["thing"]][i]
            if done and row[done[0]] and not any(t["field"] == done[0] for t in part["tests"]):
                continue
            due = row[own] if own else None
            if not own:
                for link in (f for f in thing["fields"] if f["kind"] == "link"):
                    other = self.things.thing(link["link"])
                    key = next(f["name"] for f in other["fields"] if f["kind"] == "text")
                    there = next((f["name"] for f in other["fields"] if f["kind"] == "due"), None)
                    if there:
                        due = next(r[there] for r in self.things.rows[other["name"]] if r[key] == row[link["name"]])
                        break
            out[row[name]] = (row[part["field"]], due)
        return out

    def spread(self, part: dict[str, Any]) -> tuple[bool, str]:
        work, got, at = self.work(part), {}, None
        for line in self.do("words", part["title"]):
            name, _, rest = line.partition(": ")
            amount = re.match(r"[\d.]+", rest)
            if not amount:
                continue
            named = {"Today": 0, **{_day_words(self.today + timedelta(days=n)): n for n in range(1, 7)}}.get(name)
            if named is not None:
                at, got[named] = named, {"": float(amount[0])}
            elif at is not None:
                got[at][name] = float(amount[0])
        for day, shares in got.items():
            if shares.pop("") != sum(shares.values()):
                return False, "a day's total is not the sum of its parts"
        for name, (left, due) in work.items():
            given = {d: s[name] for d, s in got.items() if name in s}
            if due is None:
                if given:
                    return False, f"{name} has no day it is due, and is planned all the same"
                continue
            days = max(1, (due - self.today).days)
            if any(d >= days for d in given):
                return False, f"{name} is planned for the day it is due or later"
            if days <= 7 and sum(given.values()) != math.ceil(left):
                return False, f"{name} needs {_shown(left)} and {_shown(sum(given.values()))} is planned"
            if any(abs(given.get(d, 0) - left / days) > 1.5 for d in range(min(7, days))):
                return False, f"{name} is not shared evenly over its days"
        extra = {n for s in got.values() for n in s} - set(work)
        if extra:
            return False, f"it plans {', '.join(sorted(extra))}, which is done or not asked for"
        planned = [n for n, (_l, due) in work.items() if due is not None]
        return bool(planned), f"{len(planned)} are shared out evenly, each wholly before its day"

    def did(self, part: dict[str, Any]) -> tuple[bool, str]:
        self.go("Home")
        today = [w for w in self.do("words", part["title"]) if w.startswith("Today: ")]
        if not today:
            return False, "nothing is planned for today, so nothing can be ticked off"
        self.do("press", part["title"], "Did it")
        after = [w for w in self.do("words", part["title"]) if w.startswith("Today: ")]
        first, then = float(re.findall(r"[\d.]+", today[0])[0]), float(re.findall(r"[\d.]+", after[0])[0]) if after else 0.0
        return then < first, f"today's plan went from {_shown(first)} to {_shown(then)} after “Did it”"

    def timer(self, part: dict[str, Any]) -> tuple[bool, str]:
        thing = self.things.thing(part["thing"])
        self.go("Home")
        which = self.b.run(f"(() => {{ const at = [...document.querySelectorAll('section.card')].find((e) => e.firstChild.textContent === {json.dumps(part['title'])}); const list = at.querySelector('select'); return list ? [...list.options].map((o) => o.value).filter(Boolean)[0] || '' : null; }})()")
        if which is not None:
            self.do("put", part["title"], "Which " + thing["name"], which)
        self.do("press", part["title"], "Start")
        self.do("later", 25 * 60)
        self.do("press", part["title"], "Stop")
        if which is None:
            got = self.do("value", "Add " + _a(thing["name"]), _big(part["field"]))
            return got == "25", f"after 25 minutes the form for a new {thing['name']} says {got}"
        said = self.said()
        return "25 minutes added" in said, f"after 25 minutes the app says: {said}"

    def cards(self, part: dict[str, Any]) -> tuple[bool, str]:
        self.go("Home")
        rows = self.things.rows[part["thing"]]
        backs = {row[part["field"]]: row[part["by"]] for row in (rows[i] for i in self.mine(part))}
        seen = []
        for _turn in backs:
            front = self.do("words", part["title"])
            if len(front) != 1 or front[0] not in backs:
                return False, f"a card shows {front}"
            self.do("press", part["title"], "Show the answer")
            turned = self.do("words", part["title"])
            if turned != [front[0], backs[front[0]]]:
                return False, f"“{front[0]}” is answered with “{' / '.join(turned[1:])}”; it should be “{backs[front[0]]}”"
            seen.append(front[0])
            self.do("press", part["title"], "I knew it")
        return len(set(seen)) == len(backs), f"all {len(backs)} cards came once before any came again" if len(set(seen)) == len(backs) else "a card came again before the others had come"

    def pick(self, part: dict[str, Any]) -> tuple[bool, str]:
        self.go("Home")
        want, got = [self.lines[part["thing"]][i] for i in self.mine(part)], set()
        for _turn in range(8):
            self.do("press", part["title"], "Pick one for me")
            got.update(self.do("lines", part["title"]))
        return bool(got) and got <= set(want), "eight times it picked one that fits" if got and got <= set(want) else f"it picked {sorted(got - set(want))[:2] or 'nothing'}"

    def rule(self, part: dict[str, Any]) -> tuple[bool, str]:
        lines = self.lines[part["thing"]]
        named = [line for line in lines if part["title"].lower() + ": " in line]
        return len(named) == len(lines), f"{len(named)} of {len(lines)} lines say their “{part['title'].lower()}”; what it says is Nexus's work, tested apart"

    LOOKS = {"number": number, "list": listed, "chart": chart, "missed": missed, "streak": streak, "spread": spread, "rule": rule}
    USES = {"spread": did, "timer": timer, "cards": cards, "pick": pick}
    SAYS = {"number": "says the right number", "list": "lists the right ones", "chart": "has the right bars", "missed": "names the right days", "streak": "counts the right run of days",
            "spread": "shares the work out rightly", "rule": "is said for every one", "timer": "times the minutes and puts them in", "cards": "asks each card and shows its own answer", "pick": "picks one that fits"}

    # ------------------------------------------------------------- the round

    def whole(self) -> str:
        self.go("Home")
        return "\n".join(self.do("words", ""))

    def everywhere(self) -> list[str]:
        return ["Home", *(_big(t["many"]) for t in self.plan["things"])]

    def fits_phone(self) -> tuple[bool, str]:
        self.b.screen(*PHONE)
        for tab in self.everywhere():
            self.go(tab)
            wide = self.b.run("document.documentElement.scrollWidth")
            small = self.b.run("[...document.querySelectorAll('button, input:not([type=checkbox]), select')].filter((e) => e.checkVisibility() && e.getBoundingClientRect().height < 40).length")
            if wide > PHONE[0] or small:
                return False, f"on {tab}, " + (f"the page is {wide} wide" if wide > PHONE[0] else f"{small} things are too small for a finger")
        return True, f"all {len(self.everywhere())} pages fit {PHONE[0]} across, and everything is large enough for a finger"

    def readable(self) -> tuple[bool, str]:
        low, where = 99.0, ""
        for tab in self.everywhere():
            self.go(tab)
            ratio, words = self.b.run(CONTRAST)
            if ratio < low:
                low, where = ratio, words
        return low >= READABLE, f"the faintest words have a contrast of {low}" + ("" if low >= READABLE else f": {where}")

    def again(self, before: str) -> tuple[bool, str]:
        self.open()
        same = self.whole() == before
        for thing in self.plan["things"]:
            self.go(_big(thing["many"]))
            same = same and sorted(self.do("lines", "Your " + thing["many"])) == sorted(self.lines[thing["name"]])
        return same, "everything was still there after the page was closed and opened" if same else "something was lost or changed"

    def round(self, picture: Path | None) -> None:
        self.b.screen(*LAPTOP)
        self.set_day(TODAY)
        if not self.check("opens", 0, "The app opens", lambda: (self.open(), (self.plan["title"] in self.b.run("document.querySelector('h1').textContent"), "it opens with its name and a way to begin"))[1]):
            return
        kept = True
        for thing in self.things.order:
            wishes = [thing.get("wish", 0)]
            kept = self.check(f"keeps {thing['name']}", wishes[0], f"It keeps {thing['many']}", lambda t=thing: self.keeps(t)) and kept
            if not kept:
                break
            field = must_have(thing)
            if field:
                self.check(f"refuses {thing['name']}", 0, f"{_big(_a(thing['name']))} that is not filled in is refused, in words", lambda t=thing, f=field: self.refuses(t, f))
            self.check(f"changes {thing['name']}", 0, f"{_big(_a(thing['name']))} can be changed, and removed after a question", lambda t=thing: self.changes(t))
        if not kept:  # nothing after this can be judged
            return
        self.go("Home")
        parts = list(enumerate(self.plan["parts"], 1))
        for n, part in parts:
            if part["does"] in self.LOOKS:
                self.check(f"part {n}", part["wish"], f"“{part['title']}” {self.SAYS[part['does']]}", lambda p=part: self.LOOKS[p["does"]](self, p))
        if picture:
            high = int(self.b.run("document.documentElement.scrollHeight"))
            self.b.screen(LAPTOP[0], min(4000, high))
            self.b.picture(picture)
            self.b.screen(*LAPTOP)
        before = self.whole()
        self.check("kept", 0, "What was typed is still there after the page is closed", lambda: self.again(before))
        shelf = self.b.run("Object.entries(localStorage)")
        self.set_day(TODAY + timedelta(days=1))
        if self.check("tomorrow opens", 0, "It opens the next day", lambda: (self.open(), self.go("Home"), (True, "it opens"))[2]):
            for n, part in parts:
                dated = any(f["kind"] in ("happened", "due") and f["name"] == t["field"] for f in self.things.thing(part["thing"])["fields"] for t in part["tests"])
                if part["does"] in self.LOOKS and (dated or part["does"] in ("missed", "streak", "spread") or part["by"].startswith("each ")):
                    self.check(f"part {n} tomorrow", part["wish"], f"“{part['title']}” is right the next day too", lambda p=part: self.LOOKS[p["does"]](self, p))
        self.set_day(TODAY)
        for n, part in parts:
            if part["does"] in self.USES:
                # Each from the same beginning: what one of them does must not
                # change what the next should say.
                self.b.run(f"for (const [name, had] of {json.dumps(shelf)}) localStorage.setItem(name, had);")
                self.open()
                what = "takes off what was done" if part["does"] == "spread" else self.SAYS[part["does"]]
                self.check(f"use {n}", part["wish"], f"“{part['title']}” {what}", lambda p=part: self.USES[p["does"]](self, p))
        self.check("phone", 0, "It fits a phone", self.fits_phone)
        self.check("readable", 0, "Its words are easy to read", self.readable)
        outside = [a for a in self.b.asked if not a.startswith(("file:", "data:", "blob:"))]
        self.check("offline", 0, "It asks nothing of the internet", lambda: (not outside, "nothing was asked for" if not outside else f"it asked for {outside[0]}"))
        self.check("no errors", 0, "Nothing broke while it was used", lambda: (not self.b.problems and not self.b.run("problem.textContent"), "no error came up" if not self.b.problems else self.b.problems[0]))


def judge(page: Path, plan: dict[str, Any], profile: Path, picture: Path | None = None) -> list[dict[str, Any]]:
    """Use the app at `page` as a person would. `plan` is the tidy plan it was
    built from. Raises BrowserError when no browser can be started."""

    with Browser(profile) as browser:
        one = _Judge(browser, page, plan)
        one.round(picture)
        return one.done
