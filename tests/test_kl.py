"""Kosika Logic: what the parser reads, and what the interpreter answers.

A query is written as S-expressions, so the tests check both halves: that a
well-formed one becomes the shape it says it is, and that running it over a
graph returns the facts that match rather than merely not crashing.
"""

from __future__ import annotations

import unittest

from kosika.kl import (
    BindingSet,
    KLInterpreter,
    KLParseError,
    MatchPattern,
    parse_query,
)
from kosika.knowledge_graph import Context, Fact, Hyperedge, KnowledgeGraph

STAMP = 1_700_000_000_000_000


def fact(head: str, relation: str, tail: str) -> Fact:
    return Fact(
        head,
        relation,
        tail,
        Context(source="agent:a", timestamp=STAMP, certainty=0.95),
    )


def graph_with_facts() -> KnowledgeGraph:
    graph = KnowledgeGraph()
    graph.add_hyperedge(
        Hyperedge(
            id="he:1",
            facts=[
                fact("agent:a", "rel:has-skill", "skill:search"),
                fact("agent:b", "rel:has-skill", "skill:plan"),
                fact("agent:a", "rel:located-in", "room:1"),
            ],
            context=Context(source="agent:a", timestamp=STAMP, certainty=0.95),
        )
    )
    return graph


class ParseTests(unittest.TestCase):
    def test_a_match_is_read_as_constants_and_variables(self) -> None:
        query = parse_query(
            "(query (where (match agent:a rel:has-skill ?s)) (project ?s) (limit 2))"
        )
        self.assertIsInstance(query.pattern, MatchPattern)
        built = query.pattern
        if not isinstance(built, MatchPattern):  # narrows for the reader and mypy
            self.fail("a match was read as some other pattern")
        pattern = built.fact_pattern
        self.assertEqual(
            (pattern.head.type, pattern.head.value), ("constant", "agent:a")
        )
        self.assertEqual((pattern.tail.type, pattern.tail.value), ("variable", "?s"))
        self.assertEqual(query.projection, ["?s"])
        self.assertEqual(query.limit, 2)

    def test_the_parser_reads_project_not_find(self) -> None:
        # The module docstring writes `(find ...)`, while `build_query` reads
        # `(project ...)`. Hold the behaviour as it is, so the two cannot drift
        # apart without a test noticing.
        query = parse_query("(query (where (match ?a ?r ?t)) (find ?a))")
        self.assertEqual(query.projection, [])

    def test_bad_syntax_is_refused_with_a_reason(self) -> None:
        for text in (
            "(query (where (match ?a ?r ?t))",
            "(query (where (rel:has-skill ?a ?s)))",
            "(query (where (match ?a ?r)))",
            "(not-a-query)",
        ):
            with self.subTest(text=text):
                with self.assertRaises(KLParseError):
                    parse_query(text)


class ExecuteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.interpreter = KLInterpreter(graph_with_facts())

    def rows(self, text: str) -> list[BindingSet]:
        return self.interpreter.execute(parse_query(text))

    def test_every_matching_fact_comes_back(self) -> None:
        rows = self.rows("(query (where (match ?a rel:has-skill ?s)) (project ?a ?s))")
        self.assertEqual(
            {(row.get("?a"), row.get("?s")) for row in rows},
            {("agent:a", "skill:search"), ("agent:b", "skill:plan")},
        )

    def test_a_constant_head_narrows_to_one_agent(self) -> None:
        rows = self.rows("(query (where (match agent:b ?r ?t)) (project ?r ?t))")
        self.assertEqual(
            [(row.get("?r"), row.get("?t")) for row in rows],
            [("rel:has-skill", "skill:plan")],
        )

    def test_a_limit_stops_after_that_many(self) -> None:
        rows = self.rows("(query (where (match ?a ?r ?t)) (project ?a) (limit 1))")
        self.assertEqual(len(rows), 1)

    def test_a_regex_filter_matches_from_the_start_of_the_value(self) -> None:
        # Two details the tokens decide: `_eval_filter` uses `re.match`, which
        # is anchored at the start, so "sea" would miss "skill:search"; and the
        # tokenizer keeps quotes, so a quoted pattern is searched for literally.
        rows = self.rows(
            "(query (where (filter (match ?a rel:has-skill ?s) "
            "(regex ?s skill:sea))) (project ?a))"
        )
        self.assertEqual([row.get("?a") for row in rows], ["agent:a"])

    def test_an_equality_filter_compares_the_bound_value(self) -> None:
        rows = self.rows(
            "(query (where (filter (match ?a ?r ?t) (= ?t room:1))) (project ?a))"
        )
        self.assertEqual([row.get("?a") for row in rows], ["agent:a"])

    def test_ordering_sorts_on_the_bound_value(self) -> None:
        rows = self.rows(
            "(query (where (match ?a rel:has-skill ?s)) (project ?s) "
            "(order-by (?s desc)))"
        )
        self.assertEqual(
            [row.get("?s") for row in rows], ["skill:search", "skill:plan"]
        )

    def test_a_graph_with_no_facts_answers_nothing(self) -> None:
        empty = KLInterpreter(KnowledgeGraph())
        rows = empty.execute(parse_query("(query (where (match ?a ?r ?t)))"))
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
