"""MayaOS's page keeps the hologram style's rules: amber and red only ever
mean something, every state is said in words, and the words can be read."""

from __future__ import annotations

import re
import unittest

from kosika import fonts
from tools import hologram

PAGE = hologram.MAYA.read_text(encoding="utf-8")
MACHINE = PAGE[PAGE.index(hologram.START) : PAGE.index(hologram.END)]
STYLE = PAGE[PAGE.index("<style>") : PAGE.index("</style>")]
VALUES = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6})\b", STYLE))
RULES = re.findall(r"^([.\w][^{\n]*)\{([^}]*)\}", STYLE, flags=re.M)


def light(colour: str) -> float:
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (
        p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one: str, other: str) -> float:
    high, low = sorted((light(VALUES[one]), light(VALUES[other])), reverse=True)
    return (high + 0.05) / (low + 0.05)


class MayaosLookTests(unittest.TestCase):
    def users_of(self, name: str) -> list[str]:
        return [who.strip() for who, what in RULES if f"var(--{name}" in what]

    def test_amber_only_asks_for_attention(self) -> None:
        users = self.users_of("amber")
        self.assertTrue(users)
        for who in users:
            self.assertRegex(who, r"warn|watch|hot|paused")

    def test_red_only_means_failed(self) -> None:
        users = self.users_of("red")
        self.assertTrue(users)
        for who in users:
            self.assertRegex(who, r"error|urgent|failed")

    def test_words_can_be_read_on_their_ground(self) -> None:
        for words, ground in (
            ("ink", "ground"),
            ("ink", "teal"),
            ("soft", "navy"),
            ("soft", "panel"),
            ("faint", "panel"),
            ("faint", "head"),
            ("cyan", "cyan-fill"),
            ("amber", "amber-fill"),
            ("red", "red-fill"),
        ):
            with self.subTest(words=words, ground=ground):
                self.assertGreaterEqual(contrast(words, ground), 4.5)

    def test_states_are_words_as_well_as_colours(self) -> None:
        self.assertIn('h("span", {class: "state"}, h("i"), state)', PAGE)
        self.assertIn('home.studio ? "open" : "closed"', PAGE)

    def test_only_the_machine_moves_at_rest_and_it_can_be_stopped(self) -> None:
        self.assertNotIn("requestAnimationFrame", PAGE.replace(MACHINE, ""))
        self.assertIn('"Pause picture"', PAGE)
        self.assertIn("!calm.matches", MACHINE)
        self.assertIn("prefers-reduced-motion: reduce", STYLE)
        for who, what in RULES:
            if "infinite" in what:
                self.assertRegex(who, r"thinking|loading")

    def test_the_machine_is_the_one_kosika_works_out(self) -> None:
        # After a change to std/hologram_lab.kos: tools/hologram.py --maya
        self.assertEqual(hologram.maya(PAGE), PAGE)

    def test_a_reading_that_is_missing_is_not_drawn_as_a_low_one(self) -> None:
        self.assertIn('part === null ? h("b", {class: "none"}, "not known")', PAGE)
        self.assertIn("nearly full", PAGE)

    def test_every_font_it_asks_for_is_carried_with_its_licence(self) -> None:
        asked = re.findall(r'url\("/fonts/([^"]+)"\)', STYLE)
        self.assertTrue(asked)
        for name in asked:
            self.assertIsNotNone(fonts.served(name), name)
            licence = f"{re.split('[-.]', name)[0]}-OFL.txt"
            self.assertTrue((fonts.FOLDER / licence).is_file(), licence)


if __name__ == "__main__":
    unittest.main()
