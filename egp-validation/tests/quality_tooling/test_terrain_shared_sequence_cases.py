"""Portable source controls for the shared terrain sequence fixture."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/terrain_shared_sequence_cases.h"
RECOVER = "inline bool recover("
REFUSED = """!view && !runtime->running() && !runtime->world() && !runtime->components() && !runtime->tags() &&
             !runtime->capture() && !runtime->advance(10) && !jobs && checks::clean(runtime->clock(), 1)"""
ADVANCED = """runtime->advance(10) && jobs == 1 && checks::clean(runtime->clock(), 2) &&
              checks::observed(*view, slow, fast, 2) && runtime->capture() == expected"""
TRIALS = (
    ("plain_shared", "false", "plain", "bound", "Shared"),
    ("bound_shared", "true", "bound", "plain", "Shared"),
    ("plain_crossed", "false", "plain", "bound", "Crossed"),
    ("bound_crossed", "true", "bound", "plain", "Crossed"),
    ("plain_independent", "false", "plain", "bound", "Independent"),
    ("bound_independent", "true", "bound", "plain", "Independent"),
)


class TerrainSharedSequenceCasesTests(unittest.TestCase):
    def reject_edits(self, verify, *edits):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in edits:
            with self.subTest(original=original, replacement=replacement):
                old, new = compact(original), compact(replacement)
                self.assertEqual(source.count(old), 1)
                self.assertNotEqual(old, new)
                with self.assertRaises(AssertionError):
                    verify(source.replace(old, new, 1))

    def assert_nonfailure_returns(self, code, *expressions):
        actual = re.findall(r"return([^;]*);", code)
        self.assertEqual([result for result in actual if result != "false"],
                         [compact(expression) for expression in expressions])

    def test_real_startup_captures_two_complete_owned_images(self):
        def verify(source):
            capture = body(source, "inline bool correct(")
            require_order(
                capture,
                """capture.duration() != 10 || capture.max_ticks_per_batch() != 2 || capture.policy() ||
                   capture.checkpoint() != expected || rows.size() != 2""",
                """return slow.actor == 20 && slow.target == 70 && !(slow.key < fixture::right) &&
                    !(fixture::right < slow.key) && slow.state.tick() == 1 && slow.state.next == 1 &&
                    slow.state.open == std::vector<std::size_t>{ 0 } &&
                    fast.actor == 70 && !fast.target && !(fast.key < fixture::left) && !(fixture::left < fast.key) &&
                    fast.state.tick() == 1 && fast.state.next == 2 && fast.state.open == std::vector<std::size_t>{ 0, 1 } &&
                    Probe::siblings(slow.state, fast.state, capture.checkpoint());""",
            )
            self.assertEqual(len(re.findall(r"return[^;]*;", capture)), 2)
            produce = body(source, "inline bool produce(")
            require_order(
                produce,
                """const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
                   if (!product || !product->get() || !binding) { return false; }
                   WorldCheckpoint expected{ 1, product->get()->scene, {}, { 200 } };
                   if (bound) { expected.generator = terrain::current_identity(); }""",
                """const bool started = bound
                    ? source.start_cooked_with_sequences_bound(*binding, *product, std::move(config), limits)
                    : source.start_cooked_with_sequences(*product, std::move(config), limits);
                   if (!started || !source.advance(10) || !source.world() ||
                       source.world()->generator() != expected.generator) { return false; }""",
                """out.slow = source.world()->find(20);
                   out.fast = source.world()->find(70);
                   const auto first = source.capture_sequences();
                   const auto second = source.capture_sequences();
                   if (!source.world()->alive(out.slow) || !source.world()->alive(out.fast) ||
                       !first || !second || !correct(*first, expected) || !correct(*second, expected) ||
                       !Probe::independent(first->rows()[0].state, second->rows()[1].state, expected)) { return false; }""",
                """out.image = first->checkpoint();
                   out.first = first->rows();
                   out.second = second->rows();
                   out.shared = Probe::witness(out.first[0].state);
                   out.independent = Probe::witness(out.second[1].state);
                   return true;""",
            )
            self.assert_nonfailure_returns(produce, "Commands{ Spawn{ { { 200, 40, {} } } }, Destroy{ 200 } }", "true")
            self.assertIn(compact("std::weak_ptr<const void> shared, independent;"), source)

        self.reject_edits(
            verify,
            ("capture.checkpoint() != expected", "capture.checkpoint().tick != expected.tick"),
            ("slow.target == 70", "slow.target == 20"),
            ("Probe::siblings(slow.state, fast.state, capture.checkpoint())", "true"),
            ("const auto &slow = rows[0];", "return true; const auto &slow = rows[0];"),
            ("if (bound) { expected.generator = terrain::current_identity(); }", ""),
            ("source.start_cooked_with_sequences_bound(*binding, *product, std::move(config), limits)",
             "source.start_cooked_with_sequences(*product, std::move(config), limits)"),
            ("Destroy{ 200 }", "Destroy{ 201 }"),
            ("const auto second = source.capture_sequences();", "const auto second = first;"),
            ("!correct(*second, expected) ||", ""),
            ("!Probe::independent(first->rows()[0].state, second->rows()[1].state, expected)", "false"),
            ("out.second = second->rows();", "out.second = first->rows();"),
            ("Probe::witness(out.second[1].state)", "Probe::witness(out.first[1].state)"),
            ("std::weak_ptr<const void> shared, independent;", "std::shared_ptr<const void> shared, independent;"),
            ("out.slow = source.world()->find(20);", "if (bound) { return true; } out.slow = source.world()->find(20);"),
        )

    def test_fresh_receivers_validate_both_donor_epochs_and_explicit_metadata(self):
        def verify(source):
            recover = body(source, RECOVER)
            require_order(
                recover,
                """const auto destination = terrain::GeneratorBinding::make(terrain::current_identity());
                   auto clock = FixedStep::from_completed(10, 2, 1);
                   if (!destination || !clock || source.shared.expired() || source.independent.expired()) {
                       return false;
                   }""",
                """auto runtime = bound
                    ? RestoredRuntime::create_bound(types, *destination, source.image, clock, 1, std::move(systems))
                    : RestoredRuntime::create(types, source.image, clock, 1, std::move(systems));
                   if (!runtime || clock || !runtime->running() || !runtime->world() || jobs ||
                       !checks::clean(runtime->clock(), 1) || runtime->capture() != source.image) { return false; }
                   const auto &world = *runtime->world();
                   const auto slow = world.find(20);
                   const auto fast = world.find(70);
                   if (world.generator() != source.image.generator || world.epoch() <= source.fast.epoch ||
                       world.epoch() <= other.fast.epoch || !world.alive(slow) || !world.alive(fast) ||
                       world.alive(source.slow) || world.alive(source.fast) ||
                       world.alive(other.slow) || world.alive(other.fast) ||
                       world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } }) { return false; }""",
                """auto rows = source.first;
                   if (pairing == Pairing::Crossed) { rows[1].state = other.first[1].state; }
                   else if (pairing == Pairing::Independent) { rows[1].state = source.second[1].state; }
                   const auto view = RestoredSequence::attach(*runtime, product, rows);
                   if (jobs || !checks::clean(runtime->clock(), 1)) { return false; }""",
                f"if (pairing == Pairing::Crossed) {{ return {REFUSED}; }}",
            )
            self.assert_nonfailure_returns(recover, "Commands{}", REFUSED, ADVANCED)

        self.reject_edits(
            verify,
            ("const auto destination = terrain::GeneratorBinding::make(terrain::current_identity());",
             "const auto destination = terrain::GeneratorBinding::make(*source.image.generator);"),
            ("!runtime || clock ||", "!runtime ||"),
            ("!checks::clean(runtime->clock(), 1) || runtime->capture() != source.image)",
 "!checks::clean(runtime->clock(), 1) || runtime->capture()->records != source.image.records)"),
            ("world.generator() != source.image.generator ||", ""),
            ("world.epoch() <= other.fast.epoch ||", ""),
            ("world.alive(other.slow) || world.alive(other.fast) ||", ""),
            ("const auto slow = world.find(20);", "const auto slow = source.slow;"),
            ("rows[1].state = other.first[1].state;", "rows[0].state = other.first[0].state;"),
            ("rows[1].state = source.second[1].state;", "rows[1].state = source.first[1].state;"),
            ("!runtime->advance(10) && !jobs", "!jobs"),
            ("const auto &world = *runtime->world();",
             "if (pairing == Pairing::Crossed) { return true; } const auto &world = *runtime->world();"),
        )

    def test_independent_rows_release_weak_witnesses_before_dispatch(self):
        def verify(source):
            recover = body(source, RECOVER)
            require_order(
                recover,
                """if (!view || !checks::observed(*view, slow, fast, 1) ||
                       runtime->capture() != source.image) { return false; }""",
                """if (pairing == Pairing::Independent) {
                       source.first.clear();
                       source.second.clear();
                       if (source.shared.expired() || source.independent.expired()) { return false; }
                       rows.pop_back();
                       if (!source.independent.expired() || source.shared.expired()) { return false; }
                   }
                   rows.clear();
                   if (pairing == Pairing::Independent && !source.shared.expired()) { return false; }
                   auto expected = source.image;
                   expected.tick = 2;""",
                f"return {ADVANCED};",
            )
            self.assert_nonfailure_returns(recover, "Commands{}", REFUSED, ADVANCED)

        self.reject_edits(
            verify,
            ("source.first.clear();", ""),
            ("source.second.clear();", ""),
            ("rows.pop_back();", "rows.clear();"),
            ("!source.independent.expired() || source.shared.expired()", "source.independent.expired()"),
            ("if (pairing == Pairing::Independent && !source.shared.expired())", "if (false)"),
            ("expected.tick = 2;", "expected.tick = 1;"),
            ("jobs == 1", "jobs <= 1"),
            ("checks::observed(*view, slow, fast, 2)", "true"),
            ("source.first.clear();", "return true; source.first.clear();"),
        )

    def test_six_distinct_results_are_independently_required(self):
        calls = [
            f"const bool {name} = recover(types, *fresh, {checked}, {donor}, {other}, Pairing::{pairing});"
            for name, checked, donor, other, pairing in TRIALS
        ]
        outcome = " && ".join(trial[0] for trial in TRIALS)

        def verify(source):
            self.assertEqual(body(source, "inline bool exercise()"), compact("""
                Donor plain, bound;
                if (!produce(plain, false) || !produce(bound, true) || plain.image.generator) { return false; }
                auto expected = plain.image;
                expected.generator = terrain::current_identity();
                TypeRegistry types;
                const auto fresh = fixture::cook(fixture::Shape::Ordered);
                if (bound.image != expected || !types.freeze() || !fresh || !fresh->get()) { return false; }
            """ + " ".join(calls) + f"return {outcome};"))


        self.reject_edits(
            verify,
            *((call, "") for call in calls),
            (calls[2], calls[2].replace("plain, bound", "plain, plain")),
            (calls[3], calls[3].replace("Pairing::Crossed", "Pairing::Shared")),
            (calls[5], calls[5].replace("= recover", "= plain_independent && recover")),
            (calls[2] + calls[3], calls[3] + calls[2]),
            (outcome, outcome.replace(" && bound_crossed", "")),
            (outcome, outcome.replace("&& bound_independent", "|| bound_independent")),
            ("if (bound.image != expected", "if (false"),
            (calls[0], "return true;" + calls[0]),
        )


    def test_partial_startup_releases_jobs_without_publishing_or_falling_back(self):
        def verify(source):
            self.assertEqual(body(source, "struct StartupJob"), compact("""
                std::size_t calls = 0;
                std::weak_ptr<int> retained;
                RuntimeConfig config() {
                    RuntimeConfig result;
                    result.duration = 10;
                    result.max_ticks_per_batch = 2;
                    auto token = std::make_shared<int>(1);
                    retained = token;
                    result.systems = {
                        { { Phase::Simulate, 1, [this, token](const Snapshot &) {
                            calls += *token;
                            return Commands{};
                        } }, {}, {}, {} },
                    };
                    return result;
                }
            """))
            startup = body(source, "inline bool checked_startup()")
            require_order(
                startup,
                """namespace live = standalone_sequence_cases;
                   const auto product = fixture::cook(fixture::Shape::Ordered);
                   const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
                   if (!product || !product->get() || !binding) { return false; }
                   StartupJob original, duplicate, rejected, retry;
                   Standalone control;
                   const std::vector<SequenceLimit> valid{ { 70, 2 }, { 20, 1 } };
                   if (!control.start_cooked_with_sequences_bound(*binding, *product, original.config(), valid) ||
                       !control.world()) { return false; }""",
                """return control.running() && control.world() == world && world->epoch() == epoch &&
                       world->generator() == terrain::current_identity() && control.cooked_scene() == product->get() &&
                       world->alive(fast) && world->alive(slow) && !original.retained.expired() && !original.calls &&
                       outcome && !outcome->scheduled && !outcome->completed && !outcome->outstanding && !outcome->remainder &&
                       live::at(control, 70, fast, SequenceStatus::Ready, 0, {}) &&
                       live::at(control, 20, slow, SequenceStatus::Ready, 0, {});""",
                """if (!ready() || control.start_cooked_with_sequences_bound(*binding, *product, duplicate.config(), valid)) {
                       return false;
                   }
                   if (!ready() || !duplicate.retained.expired() || duplicate.calls || !control.advance(10) ||
                       original.calls != 1 || duplicate.calls || control.world() != world || world->epoch() != epoch ||
                       world->generator() != terrain::current_identity() ||
                       !live::at(control, 70, fast, SequenceStatus::Running, 1, live::Trace(live::fast.begin(), live::fast.begin() + 2)) ||
                       !live::at(control, 20, slow, SequenceStatus::Running, 1, live::Trace(live::slow.begin(), live::slow.begin() + 1))) {
                       return false;
                   }
                   control.stop();
                   if (!original.retained.expired() || !live::closed(control)) { return false; }""",
                """Standalone failed;
                   if (failed.start_cooked_with_sequences_bound(*binding, *product, rejected.config(), { { 70, 2 }, { 20, 0 } })) {
                       return false;
                   }
                   const auto closed = [&]() {
                       return live::closed(failed) && !failed.capture_sequences() && !failed.cancel_sequence(20) &&
                               !rejected.calls && rejected.retained.expired();
                   };
                   if (!closed() || failed.advance(10) || !closed()) { return false; }
                   if (failed.start_cooked_with_sequences_bound(*binding, *product, retry.config(), valid)) { return false; }
                   if (!closed() || retry.calls || !retry.retained.expired()) { return false; }
                   failed.stop();
                   failed.stop();
                   return closed() && !failed.advance(10) && closed();""",
            )
            self.assertEqual(len(re.findall(r"return(?!false;)[^;]*;", startup)), 3)
            self.assertEqual(startup.count("start_cooked_with_sequences_bound("), 4)
            self.assertNotIn("start_cooked_with_sequences(", startup)
            self.assertTrue(startup.endswith(compact("return closed() && !failed.advance(10) && closed();")))

        self.reject_edits(
            verify,
            ("std::weak_ptr<int> retained;", "std::shared_ptr<int> retained;"),
            ("[this, token](const Snapshot &)", "[this](const Snapshot &)"),
            ("!control.start_cooked_with_sequences_bound(*binding, *product, original.config(), valid)", "false"),
            ("live::at(control, 70, fast, SequenceStatus::Ready, 0, {}) &&", ""),
            ("&& live::at(control, 20, slow, SequenceStatus::Ready, 0, {})", ""),
            ("control.start_cooked_with_sequences_bound(*binding, *product, duplicate.config(), valid)", "false"),
            ("!duplicate.retained.expired() ||", ""),
            ("original.calls != 1 || duplicate.calls ||", "original.calls != 1 ||"),
            ("!original.retained.expired() || !live::closed(control)", "!live::closed(control)"),
            ("rejected.config(), { { 70, 2 }, { 20, 0 } }", "rejected.config(), { { 70, 0 }, { 20, 2 } }"),
            ("rejected.config(), { { 70, 2 }, { 20, 0 } }", "rejected.config(), { { 20, 0 } }"),
            ("rejected.config(), { { 70, 2 }, { 20, 0 } }", "rejected.config(), valid"),
            ("failed.start_cooked_with_sequences_bound(*binding, *product, rejected.config(), { { 70, 2 }, { 20, 0 } })",
             "false"),
            ("&& !failed.capture_sequences()", ""),
            ("&& !failed.cancel_sequence(20)", ""),
            ("!rejected.calls && rejected.retained.expired()", "rejected.retained.expired()"),
            ("&& rejected.retained.expired()", ""),
            ("if (!closed() || failed.advance(10) || !closed()) { return false; }", ""),
            ("failed.start_cooked_with_sequences_bound(*binding, *product, retry.config(), valid)", "false"),
            ("failed.start_cooked_with_sequences_bound(*binding, *product, retry.config(), valid)",
             "failed.start_cooked_with_sequences(*product, retry.config(), valid)"),
            ("|| !retry.retained.expired()", ""),
            ("failed.stop(); failed.stop();", "failed.stop();"),
            ("Standalone failed;", "return true; Standalone failed;"),
        )

    def test_startup_and_recovery_wrappers_both_run_and_can_fail(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_terrain_shared_sequence_cases()"), compact("""
                namespace cases = egp::native_world_test::terrain_shared_sequence_cases;
                const bool recovery = cases::exercise();
                const bool startup = cases::checked_startup();
                return recovery && startup;
            """))

        self.reject_edits(
            verify,
            ("const bool recovery = cases::exercise();", ""),
            ("const bool startup = cases::checked_startup();", ""),
            ("const bool startup = cases::checked_startup();",
             "const bool startup = recovery && cases::checked_startup();"),
            ("return recovery && startup;", "return recovery;"),
            ("return recovery && startup;", "return startup;"),
        )


if __name__ == "__main__":
    unittest.main()
