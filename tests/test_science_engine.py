"""The science engine: one library in Kosika, one capability on the bus."""

import unittest

from kosika.brains import build_default_brain
from kosika.capabilities import from_skill
from kosika.science_engine import OPERATIONS, SCIENCE, ask, science_skill


class ScienceEngineTests(unittest.TestCase):
    def test_the_engine_is_one_capability_row(self):
        capability = from_skill(science_skill())
        self.assertEqual(capability.name, SCIENCE)
        self.assertEqual(capability.kind, "skill")
        # In-process arithmetic reaches nothing a host grants, so it declares
        # no authority, like every other skill.
        self.assertIsNone(capability.access)

    def test_a_brain_holds_the_engine_beside_its_other_skills(self):
        self.assertIn(SCIENCE, build_default_brain().capabilities().names())

    def test_a_formula_is_read_into_its_atoms(self):
        answer = ask("atoms", formula="Ca(OH)2")
        self.assertTrue(answer["ok"])
        self.assertEqual(answer["text"], "Ca1 O2 H2")
        self.assertEqual(answer["value"], 3)

    def test_mass_and_moles(self):
        self.assertEqual(ask("mass", formula="H2O")["value"], 18.015)
        self.assertEqual(ask("moles", formula="H2O", value=36.03)["value"], 2)

    def test_a_formula_that_cannot_be_read_is_refused(self):
        answer = ask("mass", formula="Xx2")
        self.assertFalse(answer["ok"])
        self.assertIn("Xx2", answer["problem"])

    def test_a_reaction_balances_and_a_quantity_converts(self):
        balanced = ask("balance", formula="C3H8 + O2 -> CO2 + H2O")
        self.assertTrue(balanced["ok"])
        self.assertEqual(balanced["value"], 4)  # four species
        converted = ask("convert", value=60, from_unit="km/h", to_unit="m/s")
        self.assertTrue(converted["ok"])
        self.assertAlmostEqual(converted["value"], 16.66668, places=4)

    def test_an_unknown_question_is_refused_before_anything_runs(self):
        with self.assertRaises(ValueError):
            ask("boil")
        self.assertEqual(
            set(OPERATIONS), {"atoms", "mass", "moles", "balance", "convert"}
        )

    def test_the_skill_answers_over_the_bus(self):
        from kosika.skills_framework import SkillMessage, SkillRegistry

        registry = SkillRegistry()
        registry.load_skill(science_skill())
        reply = registry.route(
            SkillMessage("test", SCIENCE, "mass", {"formula": "CO2"})
        )
        self.assertEqual(reply.type, "result")
        self.assertEqual(reply.payload["value"]["value"], 44.009)


if __name__ == "__main__":
    unittest.main()
