"""Does a finished study site do what the brief asked? Judged from outside.

Every check opens the site in a real browser (page_browser.py), at the size
the brief needs and with no internet, and uses it as a person would: turns
the cards, answers the quiz rightly and wrongly, searches, ticks, reloads.
The builder (app_assets/study_site.kos) has no part in it. What the site calls
true is held against the notes themselves.

`judge` gives one entry for each check:

    {"id", "for", "what", "passed", "saw"}

`for` is the wish the check answers to, or "always". `saw` says what was
really seen, in words that are the same every time, so two runs compare.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from .page_browser import Browser

PHONE = (360, 740)
LAPTOP = (1100, 800)
READABLE = 4.5  # contrast of words on their background (WCAG AA)

TEXT = "document.querySelector('main').innerText"

#: Every element that shows words of its own, with its contrast.
CONTRAST = """(() => {
  const parse = c => { const m = c.match(/[\\d.]+/g).map(Number); return m.length < 4 ? [...m, 1] : m; };
  const light = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  let low = 99, where = '';
  for (const e of document.querySelectorAll('body *')) {
    if (!e.checkVisibility() || e.disabled || ![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    let back = e, colour = [0, 0, 0, 0];
    while (back && !(colour = parse(getComputedStyle(back).backgroundColor))[3]) back = back.parentElement;
    if (!back) colour = [255, 255, 255, 1];
    const a = light(parse(getComputedStyle(e).color)), b = light(colour);
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (ratio < low) { low = ratio; where = e.textContent.trim().slice(0, 40); }
  }
  return [Math.round(low * 10) / 10, where];
})()"""


def plain(text: str) -> str:
    """Notes without their marks, for finding a sentence word for word."""

    lines = []
    for line in text.splitlines():
        line = re.sub(r"\*\*|`", "", line)
        lines.append(line.replace("*", "") if line.count("*") == 2 and " * " not in line else line)
    return " ".join(" ".join(lines).split())


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


class _Judge:
    def __init__(self, browser: Browser, site: Path, brief: str, read: dict[str, Any]) -> None:
        self.b, self.site, self.brief, self.read = browser, site, plain(brief), read
        self.whole_brief = brief
        self.pages = sorted(p.name for p in site.glob("*.html"))
        self.just = ""
        self.done: list[dict[str, Any]] = []

    def check(self, cid: str, wish: str, what: str, look: Callable[[], tuple[bool, str]]) -> None:
        if self.just and self.just != cid:
            return
        try:
            passed, saw = look()
        except Exception as exc:  # a page that breaks a check has failed it
            passed, saw = False, "it broke: " + (str(exc) or type(exc).__name__).splitlines()[0][:200]
        self.done.append({"id": cid, "for": wish, "what": what, "passed": bool(passed), "saw": saw})

    def show(self, page: str) -> None:
        self.b.open(self.site / page)

    def has(self, element: str) -> bool:
        return bool(self.b.run(f"!!document.getElementById({json.dumps(element)})"))

    def text(self, element: str) -> str:
        return str(self.b.run(f"document.getElementById({json.dumps(element)}).innerText"))

    def click(self, element: str) -> None:
        self.b.run(f"document.getElementById({json.dumps(element)}).click()")

    # ---------------------------------------------------- true of any site

    def opens(self) -> tuple[bool, str]:
        bad = []
        for page in self.pages:
            self.show(page)
            if self.b.problems:
                bad.append(f"{page}: {self.b.problems[0].splitlines()[0]}")
            elif len(str(self.b.run(TEXT)).strip()) < 5:
                bad.append(f"{page} is empty")
        return not bad, "; ".join(bad) or f"{len(self.pages)} pages open with no error"

    def links(self) -> tuple[bool, str]:
        bad, seen, reached = [], 0, {"index.html"}
        for page in self.pages:
            self.show(page)
            for link in self.b.run("[...document.querySelectorAll('a')].map(a => a.getAttribute('href'))"):
                seen += 1
                name = str(link).split("#")[0]
                reached.add(name)
                if name not in self.pages:
                    bad.append(f"{page} leads to {link}, which is not there")
        lost = [p for p in self.pages if p not in reached]
        bad += [f"nothing leads to {p}" for p in lost]
        return not bad, "; ".join(bad[:4]) or f"all {seen} links lead to a page of the site, and every page can be reached"

    def offline(self) -> tuple[bool, str]:
        self.b.asked.clear()
        for page in self.pages:
            self.show(page)
        away = sorted({a for a in self.b.asked if not a.startswith(("file:", "data:", "about:"))})
        named = sorted({m for p in self.site.iterdir() if p.is_file()
                        for m in re.findall(r"(?:src|href|url|fetch|import)\W{1,3}((?:https?:)?//[^\s\"')]+)", p.read_text(encoding="utf-8"))})
        return not away and not named, ("it asked for " + ", ".join((away + named)[:3])) if away or named else "with the internet cut off, every page opened and nothing outside the folder was asked for"

    def account(self, plan: dict[str, Any]) -> tuple[bool, str]:
        """Held against the brief itself, not against what the reader made of
        it: a word of the ask that is in no line of the account was dropped."""

        joins = {"and", "or", "but", "with", "plus"}
        ask = self.whole_brief.rstrip()
        notes = self.read["notes"].rstrip()
        if notes and ask.endswith(notes):
            ask = ask[: len(ask) - len(notes)]
        have = Counter(w for row in plan["account"] for w in _words(row["words"]))
        gone = [w for w, n in Counter(_words(ask)).items() if w not in joins and n > have[w]]
        unsaid = [row["words"] for row in plan["account"] if not set(_words(row["words"])) <= set(_words(plan["told"]))]
        on = {w["kind"] for w in self.read["wishes"] if w["on"]}
        empty = [row["words"] for row in plan["account"] if row["state"] == "built" and not on & set(row["kinds"])]
        if gone or unsaid or empty:
            return False, "; ".join(f"{what}: {', '.join(found[:5])}" for what, found in (("words of your brief that are nowhere in the plan", gone), ("in the account but not said", unsaid), ("said to be built, but not planned", empty)) if found)
        return True, f"all {len(plan['account'])} parts of your brief are there"

    def from_notes(self) -> tuple[bool, str]:
        # A line that says only "Notes:" is where the notes begin. Reading them
        # from any earlier line would turn wishes into facts.
        marks = [m.end() for m in re.finditer(r"(?im)^\W*(?:my |the |here are my )?notes?\W*$", self.whole_brief)]
        if marks and len(self.read["notes"].split()) > len(self.whole_brief[marks[0]:].split()):
            return False, "the notes were read from before the line that says Notes, so something you asked for was taken for a fact"
        facts = [f["line"] for f in self.read["facts"]]
        made_up = [f for f in facts if plain(f) not in self.brief]
        shown = ""
        for page in [p for p in self.pages if p.startswith("topic-")] or ["index.html"]:
            self.show(page)
            shown += " " + plain(str(self.b.run(TEXT)))
        missing = [f for f in facts if plain(f) not in shown]
        # Words of the notes that reached no page: headings are topics.
        have = set(_words(shown + " " + " ".join(self.read["topics"])))
        lost = sorted({w for w in _words(re.sub(r"(?m)^\s*\d{1,3}[.)]\s", "", self.read["notes"])) if w not in have})
        if made_up or missing:
            return False, f"not in your notes: {made_up[:2]}; not on the site: {missing[:2]}"
        return not lost, ("words of your notes that are nowhere on the site: " + ", ".join(lost[:8])) if lost else f"all {len(facts)} facts are on the site, word for word"

    def readable(self) -> tuple[bool, str]:
        low, where = 99.0, ""
        for dark in ([False, True] if self.dark_here() else [False]):
            for page in self.pages:
                self.show(page)
                self.b.run(f"document.documentElement.classList.toggle('dark', {str(dark).lower()})")
                ratio, words = self.b.run(CONTRAST)
                if ratio < low:
                    low, where = ratio, f"“{words}” on {page}" + (" in dark mode" if dark else "")
        return low >= READABLE, f"the faintest words have contrast {low:g} (needs {READABLE:g}): {where}"

    def fits(self) -> tuple[bool, str]:
        self.b.screen(*PHONE)
        wide = []
        try:
            for page in self.pages:
                self.show(page)
                over = self.b.run(f"document.documentElement.scrollWidth - {PHONE[0]}")
                if over > 0:
                    wide.append(f"{page} is {over} pixels too wide")
        finally:
            self.b.screen(*LAPTOP)
        return not wide, "; ".join(wide[:4]) or f"no page is wider than a {PHONE[0]} pixel screen"

    def dark_here(self) -> bool:
        self.show("index.html")
        return self.has("dark")

    # ------------------------------------------------------ what was asked

    def flashcards(self) -> tuple[bool, str]:
        need = next((w["count"] for w in self.read["wishes"] if w["kind"] == "flashcards"), 0)
        self.show("cards.html")
        total = int(self.text("card-at").split()[-1])
        fronts, bad = set(), []
        for _ in range(total):
            front = self.text("card")
            self.click("card")
            back = self.text("card")
            fronts.add(front)
            if back == front or not any(plain(front).lower() in line.lower() and plain(back) in line for line in self._lines()):
                bad.append(front)
            self.click("next")
        wrapped = self.text("card") in fronts
        good = not bad and wrapped and total >= max(need, 1) and len(fronts) >= max(need, 1)
        return good, f"turned {total} cards" + (f" (the plan says {need})" if need else "") + ("; each back belongs to its front in your notes" if not bad else f"; wrong backs: {bad[:3]}")

    def _lines(self) -> list[str]:
        return [plain(f["line"]) for f in self.read["facts"]]

    def _answer(self, question: str, options: list[str]) -> list[int]:
        """Which options make the question true, found from the notes alone."""

        lines, asked = self._lines(), " ".join(question.split())
        body = asked.split("? ", 1)[1] if asked.startswith(("Which one is this? ", "Which year? ")) else asked.removeprefix("Fill the gap: ")
        right = []
        for i, option in enumerate(map(plain, options)):
            if asked.startswith("What do your notes say about "):
                term = asked.removeprefix("What do your notes say about ").rstrip("?")
                fits = any(option in line and line.replace(option, "", 1).lower().find(term.lower()) >= 0 for line in lines)
            else:
                filled = body.replace("_____", option).lower()
                fits = any(filled in line.lower() for line in lines)
                if asked.startswith("Which one is this? "):  # the line must be about this one
                    start = rf"(the |an? )?{re.escape(option.lower())}((\s+(is|are))?\s*[:=–—→>-]+\s*|\s+(is|are|was|were|means|happens|occurs)\s+)"
                    fits = any((m := re.match(start, line.lower())) is not None and line.lower()[m.end():] == filled for line in lines)
            if fits:
                right.append(i)
        return right

    def quiz(self) -> tuple[bool, str]:
        need = next((w["count"] for w in self.read["wishes"] if w["kind"] == "quiz"), 0)
        self.show("quiz.html")
        total, bad, asked = int(self.text("quiz-at").split("·")[0].split()[-1]), [], []
        for _ in range(total):
            question = self.text("quiz-ask")
            options = self.b.run("[...document.querySelectorAll('#quiz-options button')].map(b => b.textContent)")
            right = self._answer(question, options)
            asked.append(question)
            if len(right) != 1 or len(options) < 2:
                bad.append(f"“{question[:60]}” has {len(right)} right answers in your notes")
                self.b.run("document.querySelectorAll('#quiz-options button')[0].click()")
            else:
                self.b.run(f"document.querySelectorAll('#quiz-options button')[{right[0]}].click()")
                if self.text("quiz-told") != "Right.":
                    bad.append(f"“{question[:60]}” calls the answer in your notes wrong")
            self.click("quiz-next")
        end = self.text("quiz-ask")
        if not bad and end != f"You got {total} of {total} right.":
            bad.append("all answers were right, but it ended with: " + end)
        if len(set(asked)) != len(asked):
            bad.append("it asks the same thing twice")
        if total < need:
            bad.insert(0, f"it asks {total} questions and the plan says {need}")
        return not bad, "; ".join(bad[:3]) or f"answered all {total} questions from your notes; each has exactly one right answer"

    def feedback(self) -> tuple[bool, str]:
        self.show("quiz.html")
        options = self.b.run("[...document.querySelectorAll('#quiz-options button')].map(b => b.textContent)")
        right = self._answer(self.text("quiz-ask"), options)
        wrong = next(i for i in range(len(options)) if i not in right)
        self.b.run(f"document.querySelectorAll('#quiz-options button')[{wrong}].click()")
        told, line, score = self.text("quiz-told"), self.text("quiz-line"), self.text("quiz-at")
        good = options[right[0]] in told and "Right." != told and plain(line.removeprefix("From your notes: ")) in self._lines() and score.endswith("score 0")
        return good, "a wrong answer is called wrong, the right one and its line from your notes are shown, and the score stays" if good else f"after a wrong answer it said: {told} / {line} / {score}"

    def glossary(self) -> tuple[bool, str]:
        self.show("glossary.html")
        rows = self.b.run("[...document.querySelectorAll('.term')].map(t => [t.children[0].innerText, t.children[1].innerText])")
        terms = [r[0].lower() for r in rows]
        bad = [r[0] for r in rows if not any(plain(r[0]).lower() in line.lower() and plain(r[1]) in line for line in self._lines())]
        return bool(rows) and terms == sorted(terms) and not bad, f"{len(rows)} terms" + (" from A to Z" if terms == sorted(terms) else ", not in order") + (f"; wrong: {bad[:3]}" if bad else ", each as your notes put it")

    def search(self) -> tuple[bool, str]:
        self.show(self.pages[-1])
        fact = self.read["facts"][len(self.read["facts"]) // 2]
        word = max(_words(fact["line"]), key=len)
        look = "document.getElementById('find').value = {}; document.getElementById('find').dispatchEvent(new Event('input')); [...document.querySelectorAll('#found a')].map(a => [a.innerText, a.getAttribute('href')])"
        hits = self.b.run(look.format(json.dumps(word)))
        nothing = self.b.run(look.format(json.dumps("zqxv")))
        hit = next((h for h in hits if plain(h[0]) == plain(fact["line"])), None)
        good = False
        if hit:
            page, _, place = hit[1].partition("#")
            self.show(page)
            good = plain(str(self.b.run(f"document.getElementById({json.dumps(place)}).innerText"))) == plain(fact["line"])
        return good and not nothing, f"“{word}” finds its fact and leads to it; a word you never wrote finds nothing" if good and not nothing else f"“{word}” found {len(hits)} facts, and a made-up word {len(nothing)}"

    def progress(self) -> tuple[bool, str]:
        page = next(p for p in self.pages if p.startswith("topic-"))
        self.show("index.html")
        before = self.text("progress")
        self.show(page)
        self.b.run("document.querySelector('[data-tick]').click()")
        self.b.reload()
        still = self.b.run("document.querySelector('[data-tick]').checked")
        self.show("index.html")
        after = self.text("progress")
        self.show(page)
        self.b.run("document.querySelector('[data-tick]').click()")
        total = len(self.read["facts"])
        good = still and before == f"You know 0 of {total} facts." and after == f"You know 1 of {total} facts."
        return good, f"one tick was still there after opening the page again, and the start page went from 0 to 1 of {total}" if good else f"before: {before} after: {after}, tick kept: {still}"

    def dark(self) -> tuple[bool, str]:
        back = "getComputedStyle(document.body).backgroundColor"
        self.show("index.html")
        light = self.b.run(back)
        self.click("dark")
        night = self.b.run(back)
        self.show(self.pages[-1])
        kept = self.b.run(back)
        self.click("dark")
        again = self.b.run(back)
        good = light != night and kept == night and again == light and sum(map(int, re.findall(r"\d+", night)[:3])) < 150
        return good, "the switch darkens the page, the next page stays dark, and it switches back" if good else f"light {light}, dark {night}, next page {kept}, back {again}"

    def print(self) -> tuple[bool, str]:
        self.show(self.pages[-1])
        asked = self.b.run("(() => { let n = 0; window.print = () => n++; document.getElementById('print').click(); return n; })()")
        self.b.paper(True)
        hidden = self.b.run("!(document.querySelector('nav') || document.getElementById('print')).checkVisibility() && document.querySelector('main').checkVisibility()")
        self.b.paper(False)
        return asked == 1 and hidden, "the button opens printing, and the printed page has only the notes" if asked == 1 and hidden else f"print asked {asked} times, menu hidden on paper: {hidden}"

    def timer(self) -> tuple[bool, str]:
        self.show("index.html")
        start = self.text("timer")
        self.click("timer")
        self.b.run("new Promise(done => setTimeout(done, 1400))")
        running = self.text("timer")
        self.show(self.pages[-1])
        next_page = self.text("timer")
        self.click("timer")
        stopped = self.text("timer")
        good = start == stopped == "Timer 25:00" and running.startswith("Timer 24:5") and next_page.startswith("Timer 24:5")
        return good, "it counts down from 25:00, goes on over the next page, and resets" if good else f"{start}, {running}, {next_page}, {stopped}"

    def timeline(self) -> tuple[bool, str]:
        self.show("timeline.html")
        rows = self.b.run("[...document.querySelectorAll('.timeline li')].map(li => [Number(li.dataset.year), li.innerText])")
        years = [r[0] for r in rows]
        bad = [y for y, words in rows if str(abs(y)) not in words.split("\n", 1)[-1].replace(",", "")]
        return bool(rows) and years == sorted(years) and not bad, f"{len(rows)} dates in order" if years == sorted(years) and not bad else f"out of order or wrong: {years}, {bad}"

    def summary(self) -> tuple[bool, str]:
        self.show("summary.html")
        shown = plain(str(self.b.run(TEXT)))
        missing = [line for line in self._lines() if line not in shown]
        return not missing, f"all {len(self._lines())} facts are on one page" if not missing else f"missing: {missing[:2]}"

    def topics(self) -> tuple[bool, str]:
        self.show("index.html")
        menu = [m.strip() for m in self.b.run("[...document.querySelectorAll('nav a')].map(a => a.innerText)")]
        wanted = self.read["topics"] if len(self.read["topics"]) > 1 else ["Notes"]
        missing = [t for t in wanted if t not in menu]
        return not missing, f"the menu has {', '.join(wanted)}" if not missing else f"the menu lacks {missing[:3]}"

    def only(self) -> tuple[bool, str]:
        parts = {"flashcards", "quiz", "glossary", "timeline", "summary", "topics", "progress", "notebox", "review"} & {w["kind"] for w in self.read["wishes"] if w["on"]}
        extra = [p for p in PLACES.values() if p.endswith(".html") and p in self.pages and next(k for k, v in PLACES.items() if v == p) not in parts]
        if parts:
            return not extra, "besides your notes there is only what you named" if not extra else f"you did not ask for {extra}"
        self.show("index.html")
        shown = plain(str(self.b.run(TEXT)))
        for words in [*sorted(self._lines(), key=len, reverse=True), self.read["title"], *self.read["topics"]]:
            shown = shown.replace(words, " ")
        left = " ".join(shown.split())
        return self.pages == ["index.html"] and not left, "one page: your notes under their title, and nothing else" if not left else f"there is more than your notes: {left[:80]}"

    def notebox(self) -> tuple[bool, str]:
        self.show("mine.html")
        self.b.run("(() => { const t = document.getElementById('mine'); t.value = 'my own line'; t.dispatchEvent(new Event('input')); })()")
        self.b.reload()
        kept = self.b.run("document.getElementById('mine').value")
        self.b.run("(() => { const t = document.getElementById('mine'); t.value = ''; t.dispatchEvent(new Event('input')); })()")
        return kept == "my own line", "what you write there is still there after opening the page again" if kept == "my own line" else f"it kept “{kept}”"

    def exact(self) -> tuple[bool, str]:
        return self.from_notes()

    def list(self) -> tuple[bool, str]:
        page = next((p for p in self.pages if p.startswith("topic-")), "index.html")
        self.show(page)
        rows = [plain(r) for r in self.b.run("[...document.querySelectorAll('.facts li')].map(li => li.innerText)")]
        good = bool(rows) and all(r in self._lines() for r in rows)
        return good, f"{len(rows)} facts, one on each line" if good else "some lines hold more or less than one fact"

    def numbered(self) -> tuple[bool, str]:
        page = next((p for p in self.pages if p.startswith("topic-")), "index.html")
        self.show(page)
        there = self.b.run("[...document.querySelectorAll('.facts label')].every(l => getComputedStyle(l, '::before').content.includes('counter'))")
        return there, "every fact has its number" if there else "facts without a number"

    def blackwhite(self) -> tuple[bool, str]:
        self.show("index.html")
        ink, paper = self.b.run("[getComputedStyle(document.body).color, getComputedStyle(document.body).backgroundColor]")
        return (ink, paper) == ("rgb(0, 0, 0)", "rgb(255, 255, 255)"), f"words {ink} on {paper}"

    def title(self) -> tuple[bool, str]:
        self.show("index.html")
        top = self.b.run("document.querySelector('h1').innerText")
        said = [q.strip(".,;:!? ") for q in re.findall(r"[\"“]([^\"”]+)[\"”]", self.brief)]
        return top in said, f"the start page is headed “{top}”"

    def bigtext(self) -> tuple[bool, str]:
        self.show(self.pages[-1])
        size = self.b.run("Math.min(...[...document.querySelectorAll('main p, main li, main dd, main button')].filter(e => e.checkVisibility()).map(e => parseFloat(getComputedStyle(e).fontSize)))")
        return size >= 20, f"the smallest words in the notes are {size:g} pixels (web pages usually use 16)"

    def review(self) -> tuple[bool, str]:
        self.show("review.html")
        total, seen = int(self.text("review-at").split()[-1]), []
        for _ in range(total):
            seen.append(plain(self.text("review")))
            self.click("review-next")
        good = sorted(seen) == sorted(self._lines())
        return good, f"went through all {total} facts, one at a time" if good else f"saw {len(set(seen))} of {len(self._lines())} facts"

    def shuffle(self) -> tuple[bool, str]:
        said, good = [], True
        if "quiz.html" in self.pages:
            orders = []
            for _ in range(4):
                self.show("quiz.html")
                order = []
                for _q in range(int(self.text("quiz-at").split("·")[0].split()[-1])):
                    order.append(self.text("quiz-ask"))
                    self.b.run("document.querySelectorAll('#quiz-options button')[0].click()")
                    self.click("quiz-next")
                orders.append(order)
            new = len({tuple(o) for o in orders}) > 1 or len(orders[0]) < 2
            good = new and all(sorted(o) == sorted(orders[0]) for o in orders)
            said.append("the quiz comes in a new order each time" if good else "the quiz keeps its order")
        for page, words, step, button in (("cards.html", "card", "next", "mix"), ("review.html", "review", "review-next", "review-mix")):
            if page in self.pages:
                fine, saw = self._mixes(page, words, step, button)
                good = good and fine
                said.append(saw)
        return good and bool(said), "; ".join(said) or "there is nothing to shuffle"

    def _mixes(self, page: str, words: str, step: str, button: str) -> tuple[bool, str]:
        self.show(page)
        total = int(self.text(words + "-at").split()[-1])

        def order() -> list[str]:
            got = []
            for _ in range(total):
                got.append(self.text(words))
                self.click(step)
            return got

        first = order()
        self.click(button)
        mixed = order()
        good = sorted(first) == sorted(mixed) and (first != mixed or total < 2)
        return good, f"on {page} all {total} come in another order, none lost" if good else "the order did not change, or cards were lost"

    def colour(self) -> tuple[bool, str]:
        self.show("index.html")
        fill = self.b.run("getComputedStyle(document.documentElement).getPropertyValue('--fill').trim()")
        r, g, b = (int(fill[i:i + 2], 16) for i in (1, 3, 5))
        name = near_colour(r, g, b)
        used = self.b.run("getComputedStyle(document.querySelector('.tile') || document.querySelector('nav a')).color")
        want = self.read["colour"]
        good = name in ALIKE.get(want, (want,))
        return good, f"the site's colour is {fill}, which is {name}" if good else f"you asked for {want}; the site's colour {fill} is {name} ({used})"


#: Names that mean nearly the same colour.
ALIKE = {"navy": ("blue",), "turquoise": ("teal",), "gold": ("yellow", "orange"), "beige": ("orange", "yellow", "brown"), "lavender": ("purple", "blue"),
         "brown": ("orange", "red", "brown"), "gray": ("grey", "blue"), "grey": ("grey", "blue"), "pink": ("pink", "red")}


def near_colour(r: int, g: int, b: int) -> str:
    """The everyday name of a colour, from its hue."""

    import colorsys

    hue, _light, strong = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    if strong < 0.12:
        return "grey"
    for upto, name in ((14, "red"), (40, "orange"), (68, "yellow"), (165, "green"), (195, "teal"), (250, "blue"), (290, "purple"), (345, "pink"), (361, "red")):
        if hue * 360 < upto:
            return name
    return "red"


def judge(site: Path, brief: str, read: dict[str, Any], profile: Path, picture: Path | None = None, only: str = "", plan: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every check for this site, in a browser that keeps its profile in
    `profile` and forgets it afterwards. Raises BrowserError when there is no
    browser to look with: that is "not checked", never "passed". `only` runs one
    check by its id, for this repository's own tests."""

    with Browser(profile) as browser:
        browser.screen(*LAPTOP)
        j = _Judge(browser, site, brief, read)
        j.just = only
        j.check("opens", "always", "Every page opens without an error", j.opens)
        j.check("links", "always", "Every link leads somewhere, and every page can be reached", j.links)
        j.check("notes", "always", "Everything on the site is from your notes, and all of your notes are there", j.from_notes)
        if plan is not None:
            j.check("account", "always", "The plan says what became of every part of your brief", lambda: j.account(plan))
        j.check("readable", "always", "The words stand out from their background", j.readable)
        kinds = [w["kind"] for w in read["wishes"] if w["on"]]
        j.check("offline", "offline", "It works with no internet", j.offline)
        j.check("fits", "phone" if "phone" in kinds else "always", "It fits a phone screen", j.fits)
        if "quiz" in kinds and "feedback" not in kinds:
            kinds.append("feedback")
        for wish in read["wishes"]:
            if not wish["on"]:
                j.check("without-" + wish["kind"], wish["kind"], f"No {wish['kind']}, as you asked", lambda k=wish["kind"]: _absent(j, k))
        names = {"only": "There is only what your notes say", "exact": "Your notes are there word for word", "list": "Each fact is on its own line", "numbered": "The facts are numbered", "blackwhite": "Black words on white", "title": "It has the title you gave", "flashcards": "Flashcards turn over and match your notes", "quiz": "The quiz can be answered from your notes", "feedback": "The quiz says what was wrong and keeps score",
                 "glossary": "The glossary runs from A to Z", "search": "Search finds a fact and leads to it", "progress": "Ticks are remembered", "dark": "Dark mode switches and stays",
                 "print": "It prints cleanly", "timer": "The timer counts down", "timeline": "The timeline is in date order", "summary": "One page has everything", "notebox": "Your own extra notes are kept", "topics": "Each topic has a page in the menu",
                 "bigtext": "The text is large", "review": "Review shows the facts one by one", "shuffle": "Shuffle changes the order", "colour": "It wears the colour you asked for"}
        for kind in kinds:
            if kind in names:
                j.check(kind, kind if kind in [w["kind"] for w in read["wishes"]] else "quiz", names[kind], getattr(j, kind))
        if picture is not None:
            j.show("index.html")
            browser.picture(picture)
        return j.done


#: Where each part would show, to see that something is not there.
PLACES = {"flashcards": "cards.html", "quiz": "quiz.html", "glossary": "glossary.html", "timeline": "timeline.html", "summary": "summary.html", "notebox": "mine.html", "review": "review.html",
          "topics": "nav", "search": "find", "progress": "progress", "dark": "dark", "print": "print", "timer": "timer", "shuffle": "mix"}


def _absent(j: _Judge, kind: str) -> tuple[bool, str]:
    place = PLACES.get(kind)
    if place is None:
        return True, "there is nothing of the kind to leave out"
    if place.endswith(".html"):
        there = place in j.pages
    else:
        j.show("index.html")
        there = j.has(place) or bool(place == "nav" and j.b.run("!!document.querySelector('nav')"))
    return not there, "it is not there" if not there else "it is still there"
