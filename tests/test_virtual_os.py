import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from kosika.cli import main
from kosika.training import (
    TrainingConfig,
    TrainingError,
    build_training_set,
    train_ranker,
)
from kosika.virtual_model import Passage
from kosika.virtual_os import VirtualOS, VirtualOSError, measure
from tests.test_training import small_config, write_profile


def trained_checkpoint(root: Path) -> Path:
    profile = write_profile(root)
    config = small_config()
    model = train_ranker(build_training_set(profile, config), config)
    return model.save(root / "weights.json")


def run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), patch("sys.argv", argv):
        result = main()
    return result, out.getvalue(), err.getvalue()


class CardTests(unittest.TestCase):
    def test_register_copies_weights_and_records_their_digest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = trained_checkpoint(root)
            kernel = VirtualOS(root / "vmos")
            card = kernel.register(
                name="helper",
                kind="ranker",
                capabilities=["retrieve"],
                weights=checkpoint,
                latency_ms=0.5,
                accuracy=0.9,
                examples=3,
            )
            self.assertEqual(
                card.digest,
                hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
            )
            self.assertEqual(card.weights, "weights/helper.ranker.json")
            cards, problems = kernel.scan()
            self.assertEqual(problems, ())
            self.assertEqual([item.name for item in cards], ["helper"])
            self.assertEqual(cards[0].latency_ms, 0.5)

    def test_tampered_weights_are_reported_not_hidden(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kernel = VirtualOS(root / "vmos")
            kernel.register(
                name="helper",
                kind="ranker",
                capabilities=["retrieve"],
                weights=trained_checkpoint(root),
                latency_ms=0.5,
            )
            (kernel.root / "weights" / "helper.ranker.json").write_text(
                '{"tampered": true}'
            )
            cards, problems = kernel.scan()
            self.assertEqual(cards, ())
            self.assertEqual(len(problems), 1)
            self.assertIn("do not match their digest", problems[0])
            with self.assertRaisesRegex(VirtualOSError, "unusable cards"):
                kernel.resolve("retrieve")

    def test_card_with_unknown_field_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kernel = VirtualOS(root / "vmos")
            card = kernel.register(
                name="base",
                kind="lexical",
                capabilities=["retrieve"],
            )
            path = kernel.root / "models" / f"{card.name}.card.json"
            payload = json.loads(path.read_text())
            payload["borrowed_authority"] = True
            path.write_text(json.dumps(payload))
            _, problems = kernel.scan()
            self.assertIn("unknown fields", problems[0])

    def test_register_refuses_to_replace_without_saying_so(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kernel = VirtualOS(root / "vmos")
            kernel.register(name="base", kind="lexical", capabilities=["retrieve"])
            with self.assertRaisesRegex(VirtualOSError, "already exists"):
                kernel.register(name="base", kind="lexical", capabilities=["retrieve"])
            updated = kernel.register(
                name="base",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=1.0,
                replace=True,
            )
            self.assertEqual(updated.latency_ms, 1.0)


class SelectionTests(unittest.TestCase):
    def test_fastest_measured_card_wins(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = trained_checkpoint(root)
            kernel = VirtualOS(root / "vmos")
            kernel.register(
                name="slow",
                kind="ranker",
                capabilities=["retrieve"],
                weights=checkpoint,
                latency_ms=5.0,
                replace=True,
            )
            kernel.register(
                name="fast",
                kind="ranker",
                capabilities=["retrieve"],
                weights=checkpoint,
                latency_ms=0.5,
                replace=True,
            )
            decision = kernel.resolve("retrieve")
            self.assertEqual(decision.card.name, "fast")
            self.assertIn("fastest measured", decision.reason)
            self.assertEqual(decision.alternatives, ("fast", "slow"))

    def test_smartest_prefers_accuracy_then_latency(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = trained_checkpoint(root)
            kernel = VirtualOS(root / "vmos")
            kernel.register(
                name="quick",
                kind="ranker",
                capabilities=["retrieve"],
                weights=checkpoint,
                latency_ms=0.2,
                accuracy=0.7,
                replace=True,
            )
            kernel.register(
                name="sharp",
                kind="ranker",
                capabilities=["retrieve"],
                weights=checkpoint,
                latency_ms=4.0,
                accuracy=0.95,
                replace=True,
            )
            decision = kernel.resolve("retrieve", prefer="smartest")
            self.assertEqual(decision.card.name, "sharp")
            self.assertIn("highest measured accuracy", decision.reason)

    def test_steady_prefers_the_best_measured_tail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="even",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=100.0,
                latency_samples=4,
                latency_p95_ms=110.0,
            )
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=400.0,
            )
            # The median favors the spiky card; the tail does not.
            self.assertEqual(kernel.resolve("retrieve").card.name, "spiky")
            steady = kernel.resolve("retrieve", prefer="steady")
            self.assertEqual(steady.card.name, "even")
            self.assertIn("steadiest measured tail", steady.reason)
            self.assertIn("p95 110.00 ms/question over 4 calls", steady.reason)

    def test_a_stalling_choice_is_reported_with_its_spread(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="even",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=100.0,
                latency_samples=4,
                latency_p95_ms=110.0,
            )
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            decision = kernel.resolve("retrieve")
            self.assertEqual(decision.card.name, "spiky")
            self.assertEqual(len(decision.warnings), 1)
            self.assertIn(
                "spiky's measured p95 is 9.0x its median", decision.warnings[0]
            )
            self.assertIn("even has a calmer tail", decision.warnings[0])

            steady = kernel.resolve("retrieve", prefer="steady")
            self.assertEqual(steady.card.name, "even")
            self.assertEqual(steady.warnings, ())

    def test_the_guardrail_threshold_is_settable_per_call(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            self.assertEqual(len(kernel.resolve("retrieve").warnings), 1)
            self.assertEqual(
                kernel.resolve("retrieve", tail_spread=10.0).warnings, ()
            )
            with self.assertRaisesRegex(VirtualOSError, "at least 1"):
                kernel.resolve("retrieve", tail_spread=0.5)
            with self.assertRaisesRegex(VirtualOSError, "at least 1"):
                kernel.resolve("retrieve", tail_spread=True)

    def test_guardrail_trips_are_counted_per_card(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="even",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=100.0,
                latency_samples=4,
                latency_p95_ms=110.0,
            )
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            self.assertEqual(kernel.guardrail_trips(), {})

            kernel.resolve("retrieve")
            kernel.resolve("retrieve", prefer="steady")
            trips = kernel.guardrail_trips()
            self.assertEqual(trips["spiky"]["count"], 1)
            self.assertAlmostEqual(trips["spiky"]["last_spread"], 9.0)
            self.assertTrue(trips["spiky"]["last_at"])
            self.assertNotIn("even", trips)

            summary = json.loads((kernel.root / "stalls.json").read_text())
            self.assertEqual(summary["schema"], "kosika.vmos-stalls/v1")
            self.assertEqual(summary["cards"]["spiky"]["count"], 1)

            kernel.set_tail_spread(10.0)
            kernel.resolve("retrieve")
            self.assertEqual(kernel.guardrail_trips()["spiky"]["count"], 1)

            (kernel.root / "stalls.json").write_text(
                json.dumps({"schema": "wrong"})
            )
            with self.assertRaisesRegex(VirtualOSError, "schema"):
                kernel.guardrail_trips()

    def test_require_calm_skips_a_stalling_card(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="even",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=100.0,
                latency_samples=4,
                latency_p95_ms=110.0,
            )
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            decision = kernel.resolve("retrieve", require_calm=True)
            self.assertEqual(decision.card.name, "even")
            self.assertEqual(decision.warnings, ())
            self.assertTrue(decision.require_calm)
            self.assertIn("calm only, skipped spiky (9.0x)", decision.reason)
            self.assertEqual(kernel.guardrail_trips()["spiky"]["count"], 1)
            self.assertNotIn("even", kernel.guardrail_trips())

    def test_require_calm_refuses_when_every_candidate_stalls(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            with self.assertRaisesRegex(
                VirtualOSError, "every candidate for 'retrieve' stalls"
            ):
                kernel.resolve("retrieve", require_calm=True)
            self.assertEqual(kernel.guardrail_trips()["spiky"]["count"], 1)

    def test_require_calm_keeps_cards_without_a_measured_tail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="plain",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=10.0,
            )
            decision = kernel.resolve("retrieve", require_calm=True)
            self.assertEqual(decision.card.name, "plain")
            self.assertEqual(decision.warnings, ())

    def test_the_registry_sets_the_default_guardrail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            self.assertEqual(kernel.default_tail_spread(), 2.0)
            self.assertEqual(len(kernel.resolve("retrieve").warnings), 1)

            self.assertEqual(kernel.set_tail_spread(10.0), 10.0)
            quiet = kernel.resolve("retrieve")
            self.assertEqual(quiet.tail_spread, 10.0)
            self.assertEqual(quiet.warnings, ())
            # A factor given to one call still wins over the registry's.
            self.assertEqual(
                kernel.resolve("retrieve", tail_spread=2.0).tail_spread, 2.0
            )

            with self.assertRaisesRegex(VirtualOSError, "at least 1"):
                kernel.set_tail_spread(0.5)
            (kernel.root / "registry.json").write_text(
                json.dumps({"schema": "wrong"})
            )
            with self.assertRaisesRegex(VirtualOSError, "schema"):
                kernel.resolve("retrieve")

    def test_steady_refuses_a_card_with_no_tail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="once",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=10.0,
                latency_samples=1,
                latency_p95_ms=10.0,
            )
            with self.assertRaisesRegex(VirtualOSError, "measured tail"):
                kernel.resolve("retrieve", prefer="steady")

    def test_unmeasured_cards_are_never_guessed_as_fast(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kernel = VirtualOS(root / "vmos")
            kernel.register(name="base", kind="lexical", capabilities=["retrieve"])
            with self.assertRaisesRegex(VirtualOSError, "measured latency"):
                kernel.resolve("retrieve")
            with self.assertRaisesRegex(VirtualOSError, "measured accuracy"):
                kernel.resolve("retrieve", prefer="smartest")

    def test_missing_capability_and_tools_are_refused_by_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kernel = VirtualOS(root / "vmos")
            kernel.register(
                name="reader",
                kind="lexical",
                capabilities=["retrieve"],
                tools=["read_docs"],
                latency_ms=0.1,
            )
            allowed = kernel.resolve("retrieve", ["read_docs"])
            self.assertEqual(allowed.card.name, "reader")
            with self.assertRaisesRegex(VirtualOSError, "with tools write_code"):
                kernel.resolve("retrieve", ["write_code"])
            with self.assertRaisesRegex(VirtualOSError, "no virtual model serves"):
                kernel.resolve("translate")

    def test_lexical_card_runs_with_no_weights(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            card = kernel.register(
                name="base", kind="lexical", capabilities=["retrieve"], latency_ms=0.1
            )
            passages = (
                Passage("a.md", 1, "budgets limit model calls"),
                Passage("b.md", 1, "a trace records every step"),
            )
            ranked = kernel.rank(card, "model call budgets", passages)
            self.assertEqual(ranked[0][1].source, "a.md")

    def test_dispatch_is_journalled(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="base", kind="lexical", capabilities=["retrieve"], latency_ms=0.1
            )
            decision = kernel.resolve("retrieve")
            path = kernel.record(decision, "retrieve")
            entry = json.loads(path.read_text().splitlines()[0])
            self.assertEqual(entry["model"], "base")
            self.assertEqual(entry["capability"], "retrieve")
            self.assertEqual(entry["kind"], "lexical")


class AdaptationTests(unittest.TestCase):
    def config(self) -> TrainingConfig:
        return TrainingConfig(
            epochs=1,
            batch_size=3,
            learning_rate=1e-9,
            hidden=8,
            feature_dim=128,
            negative_ratio=2,
            seed=7,
        )

    def test_adapt_registers_a_card_only_when_the_gate_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = write_profile(root)
            kernel = VirtualOS(root / "vmos")

            refused = kernel.adapt(
                profile, "helper", ["retrieve"], min_accuracy=1.0, config=self.config()
            )
            self.assertFalse(refused.passed)
            self.assertIsNone(refused.card)
            cards, _ = kernel.scan()
            self.assertEqual(cards, ())

            kept = kernel.adapt(
                profile, "helper", ["retrieve"], min_accuracy=0.0, config=small_config()
            )
            self.assertTrue(kept.passed)
            self.assertIsNotNone(kept.card)
            self.assertGreater(kept.latency_ms or 0.0, 0.0)
            cards, problems = kernel.scan()
            self.assertEqual(problems, ())
            self.assertEqual([card.name for card in cards], ["helper"])
            self.assertEqual(cards[0].accuracy, kept.accuracy)

    def test_adapt_refuses_a_profile_with_no_verified_examples(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = write_profile(root)
            payload = json.loads(profile.read_text())
            payload["verified_examples"] = []
            profile.write_text(json.dumps(payload))
            kernel = VirtualOS(root / "vmos")
            with self.assertRaises(TrainingError):
                kernel.adapt(profile, "helper", ["retrieve"])

    def test_measure_times_both_rules(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = write_profile(root)
            checkpoint = trained_checkpoint(root)
            payload = json.loads(profile.read_text())
            payload["ranker"] = checkpoint.name
            profile.write_text(json.dumps(payload))

            found = measure(profile, samples=2)
            self.assertGreater(found["passages"], 0)
            self.assertGreater(found["lexical_ms"], 0.0)
            self.assertGreater(found["ranker_ms"], 0.0)
            self.assertLess(found["ranker_ms"], found["lexical_ms"] * 50)


def fake_transport(request: object, timeout: float) -> bytes:
    return json.dumps(
        {
            "choices": [
                {
                    "message": {"role": "assistant", "content": "ready"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }
    ).encode("utf-8")


class ProviderCardTests(unittest.TestCase):
    def provider(
        self, kernel: VirtualOS, name: str = "fast-llm", latency_ms: float = 120.0
    ) -> object:
        return kernel.register(
            name=name,
            kind="provider",
            capabilities=["answer"],
            model="qwen2.5-coder:7b",
            endpoint="http://127.0.0.1:11434",
            protocol="openai",
            latency_ms=latency_ms,
        )

    def test_provider_for_builds_the_endpoint_a_card_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            card = self.provider(kernel)
            provider = kernel.provider_for(card, transport=fake_transport)
            self.assertEqual(provider.model, "qwen2.5-coder:7b")
            self.assertTrue(provider.endpoint.endswith("/chat/completions"))
            lexical = kernel.register(
                name="base", kind="lexical", capabilities=["retrieve"]
            )
            with self.assertRaisesRegex(VirtualOSError, "no endpoint"):
                kernel.provider_for(lexical)

    def test_provider_card_names_its_model_and_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            card = self.provider(kernel)
            self.assertEqual(card.kind, "provider")
            self.assertIsNone(card.weights)
            self.assertEqual(card.protocol, "openai")
            cards, problems = kernel.scan()
            self.assertEqual(problems, ())
            self.assertEqual(cards[0].model, "qwen2.5-coder:7b")
            self.assertIn("provider qwen2.5-coder:7b", cards[0].summary())

    def test_provider_card_needs_a_model_and_no_weights(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            with self.assertRaisesRegex(
                VirtualOSError, "needs a model and an endpoint"
            ):
                kernel.register(
                    name="half",
                    kind="provider",
                    capabilities=["answer"],
                    endpoint="http://127.0.0.1:9",
                )
            with self.assertRaisesRegex(VirtualOSError, "no weights"):
                kernel.register(
                    name="mixed",
                    kind="provider",
                    capabilities=["answer"],
                    model="m",
                    endpoint="http://127.0.0.1:9",
                    weights=trained_checkpoint(Path(directory)),
                )
            with self.assertRaisesRegex(VirtualOSError, "only a provider card"):
                kernel.register(
                    name="base",
                    kind="lexical",
                    capabilities=["retrieve"],
                    model="m",
                )

    def test_provider_answers_and_journals_the_call(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            card = self.provider(kernel)
            answer = kernel.answer(
                card, "say ready", transport=fake_transport, record=True
            )
            self.assertEqual(answer.text, "ready")
            self.assertGreater(answer.latency_ms, 0.0)
            entries = [
                json.loads(line)
                for line in (kernel.root / "calls.jsonl").read_text().splitlines()
            ]
            self.assertEqual(entries[0]["provider_model"], "qwen2.5-coder:7b")

    def test_a_declared_key_variable_must_be_set(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            card = kernel.register(
                name="hosted",
                kind="provider",
                capabilities=["answer"],
                model="m",
                endpoint="https://example.invalid/v1",
                key_env="KOSIKA_TEST_UNSET_KEY",
            )
            with patch.dict("os.environ", {"KOSIKA_TEST_UNSET_KEY": ""}):
                with self.assertRaisesRegex(VirtualOSError, "is not set"):
                    kernel.answer(card, "hi", transport=fake_transport)

    def test_kernel_chooses_between_weights_and_a_model(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kernel = VirtualOS(root / "vmos")
            kernel.register(
                name="ranker",
                kind="ranker",
                capabilities=["answer"],
                weights=trained_checkpoint(root),
                latency_ms=50.0,
                accuracy=0.9,
            )
            self.provider(kernel, "llm", latency_ms=5.0)
            self.assertEqual(kernel.resolve("answer").card.name, "llm")
            self.assertEqual(
                kernel.resolve("answer", prefer="smartest").card.name, "ranker"
            )
            provider = kernel.resolve("answer").card
            ranker = kernel.resolve("answer", prefer="smartest").card
            with self.assertRaisesRegex(VirtualOSError, "does not rank"):
                kernel.rank(provider, "q", (Passage("a", 1, "q"),))
            with self.assertRaisesRegex(VirtualOSError, "does not answer"):
                kernel.answer(ranker, "q", transport=fake_transport)

    def test_probe_keeps_the_measured_latency(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            self.provider(kernel)
            answer, updated = kernel.probe(
                "fast-llm", "say ready", transport=fake_transport
            )
            self.assertEqual(updated.latency_ms, answer.latency_ms)
            self.assertLess(updated.latency_ms, 50.0)
            cards, _ = kernel.scan()
            self.assertEqual(cards[0].latency_ms, answer.latency_ms)

    def test_many_calls_settle_the_card_to_a_rolling_median(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            card = self.provider(kernel, latency_ms=500.0)
            durations = [float(ms) for ms in range(1, 26)]
            clock = iter(value for ms in durations for value in (0.0, ms / 1000.0))
            with patch("time.perf_counter", new=lambda: next(clock)):
                for _ in durations:
                    kernel.answer(card, "say ready", transport=fake_transport)

            settled = kernel.scan()[0][0]
            self.assertEqual(settled.latency_samples, 20)
            # The last twenty calls measured 6..25 ms, so the claim of 500 ms
            # is gone and the median of what happened replaced it.
            self.assertAlmostEqual(settled.latency_ms or 0.0, 15.5, places=6)
            # Nearest rank: the 95th percentile of twenty samples is the
            # nineteenth, so the slow tail sits on the card beside the median.
            self.assertEqual(settled.latency_p95_ms, 24.0)
            self.assertIn("p95 24.00", settled.summary())
            self.assertIn("p95 24.00 ms", kernel.resolve("answer").reason)
            entries = [
                json.loads(line)
                for line in (kernel.root / "latency.jsonl").read_text().splitlines()
            ]
            self.assertEqual(len(entries), 25)
            self.assertNotIn("prompt", entries[0])
            self.assertEqual(entries[0]["provider_model"], "qwen2.5-coder:7b")

    def test_a_card_written_before_p95_still_loads(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            card = kernel.register(
                name="base", kind="lexical", capabilities=["retrieve"], latency_ms=0.4
            )
            path = kernel.root / "models" / f"{card.name}.card.json"
            payload = json.loads(path.read_text())
            del payload["latency_p95_ms"]
            path.write_text(json.dumps(payload))
            cards, problems = kernel.scan()
            self.assertEqual(problems, ())
            self.assertIsNone(cards[0].latency_p95_ms)
            self.assertNotIn("p95", cards[0].summary())

    def test_score_records_what_a_card_actually_said(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            card = self.provider(kernel)
            asked = "grants and traces bound every model call"

            def echo(request, timeout: float) -> bytes:
                prompt = json.loads(request.data or b"{}")["messages"][-1]["content"]
                return json.dumps(
                    {"choices": [{"message": {"content": prompt}}]}
                ).encode("utf-8")

            score = kernel.score(
                card.name, [(asked, "grants and traces bound every model call")],
                transport=echo,
            )
            self.assertEqual(score.accuracy, 1.0)
            self.assertEqual(score.examples, 1)
            cards, _ = kernel.scan()
            self.assertEqual(cards[0].accuracy, 1.0)
            self.assertEqual(cards[0].examples, 1)
            entry = json.loads(
                (kernel.root / "scores.jsonl").read_text().splitlines()[0]
            )
            self.assertEqual(entry["accuracy"], 1.0)
            self.assertEqual(entry["results"][0]["recall"], 1.0)

            silent = kernel.score(
                card.name,
                [(asked, "retries exponential backoff jitter")],
                transport=fake_transport,
            )
            self.assertEqual(silent.accuracy, 0.0)
            self.assertEqual(kernel.scan()[0][0].accuracy, 0.0)
            self.assertEqual(silent.card.latency_samples, 2)

            kernel.register(name="base", kind="lexical", capabilities=["retrieve"])
            with self.assertRaisesRegex(VirtualOSError, "does not answer"):
                kernel.score("base", [(asked, asked)], transport=echo)


class CliTests(unittest.TestCase):
    def test_adapt_list_and_resolve(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = write_profile(root)
            vmos = str(root / "vmos")

            result, printed, error = run(
                [
                    "kosika",
                    "vmos",
                    "adapt",
                    str(profile),
                    "--name",
                    "helper",
                    "--capability",
                    "retrieve",
                    "--root",
                    vmos,
                    "--min-accuracy",
                    "0.0",
                    "--epochs",
                    "20",
                    "--hidden",
                    "8",
                    "--feature-dim",
                    "128",
                ]
            )
            self.assertEqual(result, 0, error)
            self.assertIn("registered helper", printed)
            self.assertIn("ms/question", printed)

            result, printed, error = run(["kosika", "vmos", "list", "--root", vmos])
            self.assertEqual(result, 0, error)
            self.assertIn("helper", printed)
            self.assertIn("tail spread guardrail: 2x", printed)

            result, printed, error = run(
                [
                    "kosika",
                    "vmos",
                    "resolve",
                    "--capability",
                    "retrieve",
                    "--root",
                    vmos,
                    "--record",
                ]
            )
            self.assertEqual(result, 0, error)
            self.assertIn("helper", printed)
            trace = Path(vmos) / "dispatch.jsonl"
            self.assertTrue(trace.is_file())
            self.assertEqual(
                json.loads(trace.read_text().splitlines()[0])["model"], "helper"
            )

    def test_adapt_that_misses_the_gate_registers_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = write_profile(root)
            vmos = root / "vmos"
            result, printed, error = run(
                [
                    "kosika",
                    "vmos",
                    "adapt",
                    str(profile),
                    "--name",
                    "helper",
                    "--root",
                    str(vmos),
                    "--min-accuracy",
                    "1.0",
                    "--epochs",
                    "1",
                    "--learning-rate",
                    "1e-9",
                    "--hidden",
                    "8",
                    "--feature-dim",
                    "128",
                ]
            )
            self.assertEqual(result, 1, error)
            self.assertIn("nothing registered", printed)
            self.assertFalse((vmos / "models" / "helper.card.json").exists())

    def test_provider_card_registers_and_a_missing_server_fails_safely(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            vmos = str(Path(directory) / "vmos")
            result, printed, error = run(
                [
                    "kosika",
                    "vmos",
                    "register",
                    "--name",
                    "fast-llm",
                    "--model",
                    "tiny",
                    "--endpoint",
                    "http://127.0.0.1:9",
                    "--capability",
                    "answer",
                    "--latency-ms",
                    "12",
                    "--root",
                    vmos,
                    "--json",
                ]
            )
            self.assertEqual(result, 0, error)
            payload = json.loads(printed)
            self.assertEqual(payload["kind"], "provider")
            self.assertEqual(payload["model"], "tiny")

            result, _, error = run(
                [
                    "kosika",
                    "vmos",
                    "call",
                    "--name",
                    "fast-llm",
                    "--prompt",
                    "hi",
                    "--root",
                    vmos,
                    "--timeout",
                    "1",
                ]
            )
            self.assertEqual(result, 2)
            self.assertIn("vmos failed safely", error)

    def test_serve_and_run_refuse_an_unregistered_capability(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = write_profile(root)
            empty = str(root / "vmos")

            result, _, error = run(
                [
                    "kosika",
                    "virtual-model",
                    "serve",
                    str(profile),
                    "--capability",
                    "answer",
                    "--vmos-root",
                    empty,
                ]
            )
            self.assertEqual(result, 2)
            self.assertIn("Serve refused", error)
            self.assertIn("no virtual models", error)

            result, _, error = run(
                [
                    "kosika",
                    "run",
                    "examples/model_answer.kos",
                    "--capability",
                    "answer",
                    "--vmos-root",
                    empty,
                    "--workflow",
                    "answer",
                ]
            )
            self.assertNotEqual(result, 0)
            self.assertIn("could not be routed", error)

    def test_score_refuses_an_unregistered_card(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = write_profile(root)
            result, _, error = run(
                [
                    "kosika",
                    "vmos",
                    "score",
                    "--name",
                    "fast-llm",
                    "--profile",
                    str(profile),
                    "--root",
                    str(root / "vmos"),
                ]
            )
            self.assertEqual(result, 2)
            self.assertIn("vmos failed safely", error)

    def test_list_reports_a_broken_registry_with_exit_two(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kernel = VirtualOS(root / "vmos")
            kernel.register(
                name="helper",
                kind="ranker",
                capabilities=["retrieve"],
                weights=trained_checkpoint(root),
                latency_ms=0.5,
            )
            (kernel.root / "weights" / "helper.ranker.json").write_text("{}")
            result, _, error = run(["kosika", "vmos", "list", "--root", str(kernel.root)])
            self.assertEqual(result, 2)
            self.assertIn("unusable", error)

    def test_list_shows_the_registry_guardrail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="helper",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=0.5,
            )
            result, printed, error = run(
                ["kosika", "vmos", "list", "--root", str(kernel.root)]
            )
            self.assertEqual(result, 0, error)
            self.assertIn("tail spread guardrail: 2x", printed)

            kernel.set_tail_spread(3.0)
            result, printed, error = run(
                [
                    "kosika",
                    "vmos",
                    "list",
                    "--root",
                    str(kernel.root),
                    "--json",
                ]
            )
            self.assertEqual(result, 0, error)
            self.assertEqual(json.loads(printed)["tail_spread"], 3.0)

            (kernel.root / "registry.json").write_text(
                json.dumps({"schema": "wrong"})
            )
            result, _, error = run(
                ["kosika", "vmos", "list", "--root", str(kernel.root)]
            )
            self.assertEqual(result, 2)
            self.assertIn("vmos failed safely", error)

    def test_require_calm_refuses_on_the_command_line(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            result, _, error = run(
                [
                    "kosika",
                    "vmos",
                    "resolve",
                    "--capability",
                    "retrieve",
                    "--require-calm",
                    "--root",
                    str(kernel.root),
                ]
            )
            self.assertEqual(result, 2)
            self.assertIn("every candidate for 'retrieve' stalls", error)
            self.assertIn("spiky 9.0x", error)

    def test_list_counts_guardrail_trips(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            for _ in range(2):
                result, _, error = run(
                    [
                        "kosika",
                        "vmos",
                        "resolve",
                        "--capability",
                        "retrieve",
                        "--root",
                        str(kernel.root),
                    ]
                )
                self.assertEqual(result, 0, error)

            result, printed, error = run(
                ["kosika", "vmos", "list", "--root", str(kernel.root)]
            )
            self.assertEqual(result, 0, error)
            self.assertIn("tail trips: 2", printed)
            self.assertIn("(last", printed)

            result, printed, error = run(
                [
                    "kosika",
                    "vmos",
                    "list",
                    "--root",
                    str(kernel.root),
                    "--json",
                ]
            )
            self.assertEqual(result, 0, error)
            trips = json.loads(printed)["guardrail_trips"]
            self.assertEqual(trips["spiky"]["count"], 2)

    def test_a_stalling_choice_warns_on_stderr_and_in_the_journal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            result, printed, error = run(
                [
                    "kosika",
                    "vmos",
                    "resolve",
                    "--capability",
                    "retrieve",
                    "--root",
                    str(kernel.root),
                    "--record",
                ]
            )
            self.assertEqual(result, 0, error)
            self.assertIn("spiky", printed)
            self.assertIn("warn:", error)
            self.assertIn("no other measured candidate has a calmer tail", error)
            entry = json.loads(
                (kernel.root / "dispatch.jsonl").read_text().splitlines()[0]
            )
            self.assertEqual(len(entry["warnings"]), 1)
            self.assertIn("9.0x its median", entry["warnings"][0])
            self.assertEqual(entry["tail_spread"], 2.0)

            result, _, error = run(
                [
                    "kosika",
                    "vmos",
                    "resolve",
                    "--capability",
                    "retrieve",
                    "--root",
                    str(kernel.root),
                    "--tail-spread",
                    "10",
                    "--record",
                ]
            )
            self.assertEqual(result, 0, error)
            self.assertNotIn("warn:", error)
            entry = json.loads(
                (kernel.root / "dispatch.jsonl").read_text().splitlines()[-1]
            )
            self.assertEqual(entry["warnings"], [])
            self.assertEqual(entry["tail_spread"], 10.0)

    def test_config_sets_the_default_guardrail_for_later_resolutions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            kernel = VirtualOS(Path(directory) / "vmos")
            kernel.register(
                name="spiky",
                kind="lexical",
                capabilities=["retrieve"],
                latency_ms=50.0,
                latency_samples=4,
                latency_p95_ms=450.0,
            )
            result, printed, error = run(
                [
                    "kosika",
                    "vmos",
                    "config",
                    "--tail-spread",
                    "10",
                    "--root",
                    str(kernel.root),
                ]
            )
            self.assertEqual(result, 0, error)
            self.assertIn("10x", printed)

            result, printed, error = run(
                ["kosika", "vmos", "config", "--root", str(kernel.root)]
            )
            self.assertEqual(result, 0, error)
            self.assertIn("10x", printed)

            result, _, error = run(
                [
                    "kosika",
                    "vmos",
                    "resolve",
                    "--capability",
                    "retrieve",
                    "--root",
                    str(kernel.root),
                ]
            )
            self.assertEqual(result, 0, error)
            self.assertNotIn("warn:", error)

            result, _, error = run(
                [
                    "kosika",
                    "vmos",
                    "config",
                    "--tail-spread",
                    "0.5",
                    "--root",
                    str(kernel.root),
                ]
            )
            self.assertEqual(result, 2)
            self.assertIn("failed safely", error)

    def test_resolve_refuses_when_nothing_is_registered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result, _, error = run(
                [
                    "kosika",
                    "vmos",
                    "resolve",
                    "--capability",
                    "retrieve",
                    "--root",
                    str(Path(directory) / "vmos"),
                ]
            )
            self.assertEqual(result, 2)
            self.assertIn("no virtual models", error)


if __name__ == "__main__":
    unittest.main()
