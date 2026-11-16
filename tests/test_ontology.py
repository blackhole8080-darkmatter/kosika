"""The upper ontology: a hierarchy you can walk, and relations that check facts.

Two promises are worth holding. A type answers whether it is a kind of another
type, by climbing to the root rather than by a lookup table of pairs. And a
relation says what may sit at each end of it, so a fact can be refused before
it is stored rather than after it is relied on.
"""

from __future__ import annotations

import unittest

from kosika.ontology import (
    CoreEntityType,
    CoreRelation,
    DomainOntology,
    OntologyRegistry,
    RelationAxiom,
    get_core_relation,
    get_ontology_registry,
    is_subtype,
    research_domain,
    robotics_domain,
    validate_fact,
)

AGENT = CoreEntityType.AGENT
DEVICE = CoreEntityType.DEVICE
PROCESS = CoreEntityType.PROCESS


class SubtypeTests(unittest.TestCase):
    def test_a_type_is_a_subtype_of_itself(self) -> None:
        for kind in (AGENT, PROCESS, CoreEntityType.ENTITY):
            self.assertTrue(is_subtype(kind, kind))

    def test_the_walk_climbs_to_the_root(self) -> None:
        self.assertTrue(is_subtype(AGENT, CoreEntityType.MATERIAL_ENTITY))
        self.assertTrue(is_subtype(AGENT, CoreEntityType.ENTITY))
        self.assertTrue(is_subtype(PROCESS, CoreEntityType.OCCURRENT))

    def test_another_branch_is_not_a_subtype(self) -> None:
        self.assertFalse(is_subtype(AGENT, PROCESS))
        self.assertFalse(is_subtype(PROCESS, CoreEntityType.CONTINUANT))


class FactValidationTests(unittest.TestCase):
    def test_an_unknown_relation_is_allowed(self) -> None:
        # A domain may add a relation the core has never heard of.
        self.assertEqual(validate_fact(AGENT, "rel:not-in-core", AGENT), [])

    def test_a_fact_inside_the_constraints_passes(self) -> None:
        self.assertEqual(validate_fact(AGENT, "rel:part-of", DEVICE), [])
        self.assertEqual(validate_fact(AGENT, "rel:participates-in", PROCESS), [])

    def test_a_head_outside_the_domain_is_named(self) -> None:
        self.assertEqual(
            validate_fact(PROCESS, "rel:part-of", CoreEntityType.CONTINUANT),
            ["Head type process is not a subtype of relation domain continuant"],
        )

    def test_a_tail_outside_the_range_is_named(self) -> None:
        self.assertEqual(
            validate_fact(AGENT, "rel:participates-in", DEVICE),
            ["Tail type device is not a subtype of relation range occurrent"],
        )


class CoreRelationTests(unittest.TestCase):
    def test_part_of_is_transitive_and_has_an_inverse(self) -> None:
        part_of = get_core_relation("rel:part-of")
        assert part_of is not None
        self.assertTrue(part_of.has_axiom(RelationAxiom.TRANSITIVE))
        self.assertFalse(part_of.has_axiom(RelationAxiom.SYMMETRIC))
        self.assertEqual(part_of.inverse, "rel:has-part")
        self.assertEqual(part_of.domain, CoreEntityType.CONTINUANT)
        self.assertEqual(part_of.range, CoreEntityType.CONTINUANT)

    def test_an_unknown_relation_is_none(self) -> None:
        self.assertIsNone(get_core_relation("rel:imaginary"))


class DomainTests(unittest.TestCase):
    def test_a_domain_adds_its_own_types_and_relations(self) -> None:
        robotics = robotics_domain()
        self.assertIn("robot:Robot", robotics.entities)
        sensor = robotics.relations["rel:has-sensor"]
        self.assertEqual(sensor.domain, AGENT)
        self.assertEqual(sensor.range, DEVICE)
        self.assertEqual(sensor.inverse, "rel:sensor-of")

    def test_the_domains_are_separate_things(self) -> None:
        robotics, research = robotics_domain(), research_domain()
        self.assertNotEqual(robotics.id, research.id)
        self.assertTrue(robotics.entities)
        self.assertTrue(research.entities)

    def test_a_domain_reads_back_from_the_registry(self) -> None:
        registry = OntologyRegistry()
        domain = DomainOntology(id="testing:domain", label="testing")
        domain.add_entity("test:Widget", CoreEntityType.IMMATERIAL_ENTITY)
        domain.add_relation(
            CoreRelation(
                id="rel:test-of",
                label="test-of",
                domain=AGENT,
                range=DEVICE,
            )
        )
        registry.register_domain(domain)
        self.assertIs(registry.get_domain("testing:domain"), domain)
        relation = registry.get_relation("rel:test-of")
        assert relation is not None
        self.assertEqual(relation.range, DEVICE)
        self.assertTrue(registry.is_subtype(AGENT, CoreEntityType.ENTITY))
        self.assertEqual(registry.validate_fact(AGENT, "rel:test-of", DEVICE), [])

    def test_the_merged_view_has_the_three_tables(self) -> None:
        self.assertEqual(
            set(get_ontology_registry().merged()),
            {"entities", "relations", "axioms"},
        )

    def test_the_global_registry_is_one_object(self) -> None:
        self.assertIs(get_ontology_registry(), get_ontology_registry())


if __name__ == "__main__":
    unittest.main()
