"""The page experiment: a page described in Kosika, checked, and played."""

from __future__ import annotations

import copy
import unittest
from pathlib import Path
from typing import Any

from kosika.modules import load_program
from kosika.page import check_page, to_html
from kosika.runtime import run

ORB_SCENE: dict[str, Any] = {
    "width": 400,
    "height": 300,
    "seconds": 4,
    "background": "#05030a",
    "shapes": [
        {
            "id": "scout",
            "kind": "orb",
            "x": 200,
            "y": 150,
            "size": 140,
            "color": "#7c5cff",
            "color2": "#22d3ee",
            "orbstyle": "dots",
            "text": "",
        }
    ],
    "moves": [],
}

PAGE: dict[str, Any] = {
    "title": "A test page",
    "brand": "Kosika",
    "kicker": "described in kosika",
    "heading": "Pages that move.",
    "sub": "One record, one file.",
    "background": "#05030a",
    "ink": "#f4f1ff",
    "accent": "#8ab6ff",
    "accent2": "#e18cff",
    "sections": [
        {"kind": "words", "heading": "Hello", "text": "Some words."},
        {
            "kind": "cards",
            "heading": "Cards",
            "text": "",
            "items": [{"title": "One", "text": "The first card."}],
        },
        {"kind": "scene", "heading": "Moving", "text": "", "scene": ORB_SCENE},
    ],
}


class PageTests(unittest.TestCase):
    def test_a_page_checks_and_plays(self) -> None:
        self.assertEqual(check_page(PAGE), [])
        html = to_html(copy.deepcopy(PAGE))
        self.assertIn("Pages that move.", html)
        self.assertIn("<svg", html)
        self.assertIn("The first card.", html)

    def test_reduced_motion_still_shows_every_section(self) -> None:
        # A reader who turns motion off must still see the words: the reveal
        # starts hidden, so switching its animation off must also unhide it.
        html = to_html(copy.deepcopy(PAGE))
        reduced = html.split("prefers-reduced-motion: reduce", 1)[1]
        self.assertIn(".rev{opacity:1;transform:none}", reduced)

    def test_a_page_needs_a_heading(self) -> None:
        page = copy.deepcopy(PAGE)
        page["heading"] = ""
        problems = check_page(page)
        self.assertTrue(any("heading" in problem for problem in problems))

    def test_a_bad_colour_is_named(self) -> None:
        page = copy.deepcopy(PAGE)
        page["accent"] = "violet"
        problems = check_page(page)
        self.assertEqual(len(problems), 1)
        self.assertIn("accent", problems[0])

    def test_an_unknown_section_kind_is_named(self) -> None:
        page = copy.deepcopy(PAGE)
        page["sections"][0]["kind"] = "marquee"
        problems = check_page(page)
        self.assertEqual(len(problems), 1)
        self.assertIn("marquee", problems[0])

    def test_a_cards_section_needs_items(self) -> None:
        page = copy.deepcopy(PAGE)
        page["sections"][1]["items"] = []
        problems = check_page(page)
        self.assertTrue(any("no items" in problem for problem in problems))

    def test_a_card_needs_a_title(self) -> None:
        page = copy.deepcopy(PAGE)
        page["sections"][1]["items"][0]["title"] = ""
        problems = check_page(page)
        self.assertTrue(any("needs a title" in problem for problem in problems))

    def test_scene_problems_are_carried_up(self) -> None:
        page = copy.deepcopy(PAGE)
        page["sections"][2]["scene"]["shapes"] = []
        problems = check_page(page)
        self.assertTrue(any("at least one shape" in problem for problem in problems))

    def test_a_broken_page_refuses_to_play(self) -> None:
        page = copy.deepcopy(PAGE)
        page["title"] = ""
        with self.assertRaises(ValueError):
            to_html(page)

    def test_the_site_example_checks_and_plays(self) -> None:
        site = Path(__file__).resolve().parent.parent / "examples" / "motion" / "site.kos"
        program = load_program(site)
        lines = [{"speaker": "Scout", "hearer": "Forge", "says": "one"}]
        page = run(program, "main", None, inputs={"ask": {"lines": lines}})
        self.assertEqual(check_page(page), [])
        html = to_html(page)
        self.assertIn("Pages that move, written in Kosika.", html)
        self.assertIn("<svg", html)


if __name__ == "__main__":
    unittest.main()
