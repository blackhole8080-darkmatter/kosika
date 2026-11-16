"""The five tiers, and what each one promises once a fact has been added.

Each tier is asked the same question — what do you still hold — and answers
differently on purpose: working memory forgets under pressure, episodic memory
keeps what a session saw, semantic memory keeps one copy of a fact, procedural
memory counts how often a skill worked, and collective memory keeps nothing
until a peer's facts are applied.
"""

from __future__ import annotations

import time
import unittest
from unittest.mock import patch

from kosika.knowledge_graph import Context, Fact
from kosika.memory_tiers import (
    CollectiveMemory,
    ConsolidationReport,
    EpisodicMemory,
    MemoryStack,
    ProceduralMemory,
    SemanticMemory,
    Skill,
    SkillStep,
    WorkingMemory,
    WorkingMemoryConfig,
)

STAMP = 1_700_000_000_000_000


def fact(
    head: str = "agent:a",
    relation: str = "rel:has-skill",
    tail: str = "skill:search",
    *,
    source: str = "agent:a",
    certainty: float = 1.0,
    stamp: int = STAMP,
) -> Fact:
    return Fact(
        head,
        relation,
        tail,
        Context(source=source, timestamp=stamp, certainty=certainty),
    )


def context() -> Context:
    return Context(source="agent:a", timestamp=STAMP)


class WorkingMemoryTests(unittest.TestCase):
    def test_a_fact_is_remembered_and_found_by_its_head(self) -> None:
        memory = WorkingMemory()
        held = fact()
        self.assertEqual(memory.add_fact(held), str(held.content_hash()))
        self.assertEqual(memory.size(), 1)
        self.assertEqual(
            [f.tail for f in memory.query(head="agent:a")], ["skill:search"]
        )

    def test_capacity_evicts_what_was_least_recently_used(self) -> None:
        memory = WorkingMemory(WorkingMemoryConfig(capacity=2, ttl_seconds=600.0))
        memory.add_fact(fact(tail="first"))
        memory.add_fact(fact(tail="second"))
        memory.add_fact(fact(tail="third"))
        self.assertEqual(memory.size(), 2)
        self.assertEqual(sorted(f.tail for f in memory.query()), ["second", "third"])

    def test_a_fact_older_than_its_ttl_is_gone(self) -> None:
        memory = WorkingMemory(WorkingMemoryConfig(capacity=10, ttl_seconds=5.0))
        memory.add_fact(fact())
        later = time.time() + 10
        with patch("kosika.memory_tiers.time.time", return_value=later):
            self.assertEqual(memory.query(), [])
        self.assertEqual(memory.size(), 0)

    def test_certainty_narrows_what_comes_back(self) -> None:
        memory = WorkingMemory()
        memory.add_fact(fact(tail="weak", certainty=0.4))
        memory.add_fact(fact(tail="strong", certainty=0.9))
        self.assertEqual([f.tail for f in memory.query(min_certainty=0.8)], ["strong"])


class EpisodicMemoryTests(unittest.TestCase):
    def test_an_episode_collects_what_the_session_saw(self) -> None:
        memory = EpisodicMemory()
        episode_id = memory.start_episode(context())
        self.assertEqual(memory.current_episode_id(), episode_id)
        held = fact()
        self.assertEqual(memory.add_fact(held), str(held.content_hash()))
        closed = memory.end_episode()
        assert closed is not None
        self.assertEqual(closed.id, episode_id)
        self.assertEqual(closed.fact_hashes, [str(held.content_hash())])
        self.assertIsNotNone(closed.end_time)
        self.assertIsNone(memory.current_episode_id())
        self.assertEqual(
            [episode.id for episode in memory.list_episodes()], [episode_id]
        )

    def test_an_episode_that_never_started_does_not_end(self) -> None:
        self.assertIsNone(EpisodicMemory().end_episode())

    def test_a_time_window_leaves_out_the_older_fact(self) -> None:
        memory = EpisodicMemory()
        memory.add_fact(fact(tail="early", stamp=STAMP))
        memory.add_fact(fact(tail="late", stamp=STAMP + 3_600_000_000))
        middle = STAMP / 1_000_000 + 1
        found = memory.query(time_start=middle, time_end=middle + 7_200)
        self.assertEqual([f.tail for f in found], ["late"])


class SemanticMemoryTests(unittest.TestCase):
    def test_the_same_fact_is_kept_once(self) -> None:
        memory = SemanticMemory()
        held = fact()
        first = memory.add_fact(held)
        second = memory.add_fact(held)
        self.assertEqual((first, second), (first, first))
        self.assertEqual(memory.size(), 1)

    def test_merging_takes_the_facts_it_lacks(self) -> None:
        mine = SemanticMemory()
        mine.add_fact(fact(tail="mine"))
        theirs = SemanticMemory()
        theirs.add_fact(fact(tail="theirs"))
        added, conflicts = mine.merge(theirs)
        self.assertEqual((added, conflicts), (1, []))
        self.assertEqual(mine.size(), 2)


class ProceduralMemoryTests(unittest.TestCase):
    def test_a_skill_learns_from_being_used(self) -> None:
        memory = ProceduralMemory()
        memory.add_skill(
            Skill(
                id="s1",
                name="search",
                parameters=[],
                steps=[SkillStep(action="call", args=["search"])],
            )
        )
        memory.record_success("s1")
        skill = memory.get_skill("s1")
        assert skill is not None
        after_one = skill.success_rate
        memory.record_success("s1")
        again = memory.get_skill("s1")
        assert again is not None
        self.assertEqual(again.usage_count, 2)
        self.assertGreater(again.success_rate, after_one)
        self.assertEqual([s.id for s in memory.list_skills()], ["s1"])


class CollectiveMemoryTests(unittest.TestCase):
    def test_what_a_peer_sent_lands_only_when_applied(self) -> None:
        memory = CollectiveMemory(local_id="a")
        memory.add_peer("b")
        memory.receive(from_peer="b", facts=[fact(tail="from-b")])
        self.assertEqual(memory.size(), 0)
        added, conflicts = memory.apply_pending()
        self.assertEqual((added, conflicts), (1, []))
        self.assertEqual(memory.size(), 1)
        self.assertEqual([f.tail for f in memory.sync("b")], ["from-b"])

    def test_a_peer_that_was_never_added_is_asked_nothing(self) -> None:
        self.assertEqual(CollectiveMemory(local_id="a").sync("ghost"), [])


class MemoryStackTests(unittest.TestCase):
    def stack(self) -> MemoryStack:
        return MemoryStack(
            working=WorkingMemory(),
            episodic=EpisodicMemory(),
            semantic=SemanticMemory(),
        )

    def test_an_experience_reaches_the_first_two_tiers(self) -> None:
        stack = self.stack()
        stack.add_experience([fact()], episode_context=context())
        sizes = {tier.name: size for tier, size in stack.size().items()}
        self.assertEqual((sizes["WORKING"], sizes["EPISODIC"]), (1, 1))

    def test_consolidation_says_what_it_moved(self) -> None:
        stack = self.stack()
        stack.add_experience([fact()], episode_context=context())
        report = stack.consolidate()
        self.assertIsInstance(report, ConsolidationReport)
        self.assertEqual(report.working_to_episodic, 1)


if __name__ == "__main__":
    unittest.main()
