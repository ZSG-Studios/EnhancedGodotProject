"""Portable source controls for the structural sequence sharing fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "sequence_sharing_cases.h"
FORK = "inline bool fork_lifetime()"
DIRECT = "inline bool direct_images()"
WRAPPER = "inline bool run_sequence_sharing_cases()"


class SequenceSharingCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_images_distinguish_control_blocks_and_nonempty_buffers(self):
        def verify(source):
            probe = body(source, "struct SequenceSharingProbe")
            witness = "static std::weak_ptr<const void> witness(const BehaviorSequenceState &state)"
            self.assertEqual(body(probe, witness), compact("return state.image();"))
            self.assertEqual(body(probe, "static bool siblings("), compact("""
                const auto x = a.image();
                const auto y = b.image();
                return x && y && x.get() == y.get() && !x.owner_before(y) && !y.owner_before(x) &&
                       !x->records.empty() && !x->retired.empty() &&
                       x->records == checkpoint.records && x->retired == checkpoint.retired_ids &&
                       x->generator == checkpoint.generator &&
                       x->records.data() != checkpoint.records.data() && x->retired.data() != checkpoint.retired_ids.data();
            """))
            independent = ("static bool independent(const BehaviorSequenceState &a, const BehaviorSequenceState &b, "
                           "const WorldCheckpoint &checkpoint)")
            self.assertEqual(body(probe, independent), compact("""
                const auto x = a.image();
                const auto y = b.image();
                return x && y && x.get() != y.get() && (x.owner_before(y) || y.owner_before(x)) &&
                       !x->records.empty() && !x->retired.empty() &&
                       x->records == y->records && x->retired == y->retired &&
                       x->generator == y->generator && x->generator == checkpoint.generator &&
                       x->records.data() != y->records.data() && x->retired.data() != y->retired.data();
            """))

        self.check_mutations(
            verify,
            ("std::weak_ptr<const void> witness", "std::shared_ptr<const void> witness"),
            ("x.get() == y.get() &&", ""),
            ("!x.owner_before(y) && !y.owner_before(x) &&", ""),
            ("x.get() != y.get() &&", ""),
            ("(x.owner_before(y) || y.owner_before(x)) &&", ""),
            ("!x->retired.empty() && x->records == checkpoint.records", "x->records == checkpoint.records"),
            ("x->records.data() != checkpoint.records.data() &&", ""),
            ("x->retired.data() != checkpoint.retired_ids.data()", "true"),
            ("x->records.data() != y->records.data() &&", ""),
            ("x->retired.data() != y->retired.data()", "true"),
            ("x->retired == checkpoint.retired_ids && x->generator == checkpoint.generator &&",
             "x->retired == checkpoint.retired_ids &&"),
            ("x->retired == checkpoint.retired_ids && x->generator == checkpoint.generator &&",
             "x->retired == checkpoint.retired_ids && !x->generator &&"),
            ("x->generator == y->generator && x->generator == checkpoint.generator &&",
             "x->generator == y->generator &&"),
            ("x->generator == y->generator &&", ""),
            ("x->generator == y->generator", "x->generator.has_value() == y->generator.has_value()"),
        )

    def test_batch_capture_and_detached_continuation_release_independent_images(self):
        def verify(source):
            fork = body(source, FORK)
            self.assertEqual(fork.count("capture_sequences("), 2)
            self.assertEqual(fork.count("->capture("), 2)
            require_order(
                fork,
                """config.components = { { 20, marker.id, StableId{ 212 }, ComponentSwitch{ false } } };
                   config.tags = RuntimeTags{ policy, { { tag, 20 } } };""",
                "return Commands{ Spawn{ { { 200, 40, {} } } }, Destroy{ 200 } };",
                """!source.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 70 } }) ||
                       !source.advance(10) || !source.world()""",
                """const auto first = source.capture_sequences(); auto second = source.capture_sequences();
                   if (!first || !second || first->rows().size() != 2 || second->rows().size() != 2) { return false; }""",
                """checkpoint = first->checkpoint(); rows = first->rows();
                   if (checkpoint.tick != 1 || checkpoint.records != product->get()->scene ||
                       checkpoint.retired_ids != std::vector<StableId>{ 200 } || checkpoint.components.empty() ||
                       checkpoint.tags != TagSnapshot{ { tag, { 20 } } } || second->checkpoint() != checkpoint ||""",
                """!Probe::siblings(first->rows()[0].state, first->rows()[1].state, first->checkpoint()) ||
                   !Probe::siblings(second->rows()[0].state, second->rows()[1].state, second->checkpoint()) ||
                   !Probe::independent(first->rows()[0].state, second->rows()[0].state, checkpoint)) { return false; }""",
                """image = Probe::witness(first->rows()[0].state);
                   const auto other = Probe::witness(second->rows()[0].state);
                   if (other.expired()) { return false; }
                   second.reset();
                   if (!other.expired() || image.expired()) { return false; } }
                   const auto fresh = fixture::cook(fixture::Shape::Ordered);""",
                "if (image.expired() || !fresh || registry.register_type(marker) != RegistrationResult::Added || !registry.freeze())",
                """auto bad = rows; ++bad[1].state.next;
                   auto rejected = RestoredRuntime::from_checkpoint(registry, checkpoint, 10, 2, 1, {}, policy);
                   if (!rejected || rejected->capture() != checkpoint || RestoredSequence::attach(*rejected, *fresh, bad) ||
                       rejected->running() || rejected->world()) { return false; }""",
                "const auto view = RestoredSequence::attach(*runtime, *fresh, rows); if (!view) { return false; }",
                """{ const auto last = rows[1];
                     rows.clear();
                     if (image.expired() || last.state.tick() != 1) { return false; } }
                   if (!image.expired() || !runtime->advance(10) || runtime->clock().completed() != 2 || !runtime->world()) {
                       return false;
                   }""",
                """fast->trace == live::Trace(live::fast.begin(), live::fast.begin() + 6) &&
                   slow->trace == live::Trace(live::slow.begin(), live::slow.begin() + 2);""",
            )

        self.check_mutations(
            verify,
            ("auto second = source.capture_sequences();", "auto second = first;"),
            ("auto second = source.capture_sequences();",
             "auto second = source.capture_sequences(); auto extra = source.capture_sequences();"),
            ("checkpoint.retired_ids != std::vector<StableId>{ 200 } ||", ""),
            ("checkpoint.components.empty() ||", ""),
            ("checkpoint.tags != TagSnapshot{ { tag, { 20 } } } ||", ""),
            ("!Probe::siblings(second->rows()[0].state, second->rows()[1].state, second->checkpoint()) ||", ""),
            ("Probe::independent(first->rows()[0].state, second->rows()[0].state, checkpoint)",
             "Probe::independent(first->rows()[0].state, second->rows()[0].state, WorldCheckpoint{})"),
            ("second.reset();", ""),
            ("!other.expired() || image.expired()", "!other.expired()"),
            ("++bad[1].state.next;", "++bad[0].state.next;"),
            ("rejected->running() || rejected->world()", "false"),
            ("{ const auto last = rows[1];", "const auto last = rows[1]; {"),
            ("rows.clear();", ""),
            ("!image.expired() || !runtime->advance(10)", "!runtime->advance(10)"),
            ("live::fast.begin() + 6", "live::fast.begin() + 2"),
        )

    def test_independent_direct_images_and_later_row_mismatches_on_fresh_receivers(self):
        def verify(source):
            direct = body(source, DIRECT)
            self.assertEqual(direct.count("scene.capture("), 3)
            self.assertEqual(direct.count("State::capture("), 5)
            receiver = body(source, "inline bool direct_resume(")
            self.assertEqual(receiver.count("receiver.snapshot()"), 1)
            require_order(
                receiver,
                """World receiver;
                   auto clock = FixedStep::from_completed(10, 2, checkpoint.tick);
                   if (!clock || !receiver.restore_checkpoint(checkpoint.records, checkpoint.retired_ids) ||
                       receiver.snapshot() != checkpoint.records || receiver.retired_ids() != checkpoint.retired_ids ||
                       receiver.generator() != checkpoint.generator) { return false; }""",
                "const auto owner = state.resume(receiver, *clock, product, actor, fixture::left);",
                "if (!expected) { return !owner; }",
            )
            join = body(source, "inline bool join(")
            self.assertTrue(join.startswith(compact(
                "auto runtime = RestoredRuntime::from_checkpoint(registry, checkpoint, 10, 2, 1, {});"
            )))
            require_order(
                join,
                "if (!runtime || !runtime->running() || runtime->capture() != checkpoint) { return false; }",
                "const Rows rows{ { 20, fixture::right, slow, 70 }, { 70, fixture::left, fast, {} } };",
                "const auto view = RestoredSequence::attach(*runtime, product, rows);",
                "if (!expected) { return !view && !runtime->running() && !runtime->world() && !runtime->capture(); }",
                "return view && runtime->running() && view->sequence(20) && view->sequence(70) && runtime->capture() == checkpoint;",
            )
            require_order(
                body(source, DIRECT),
                """auto first = State::capture(*fast); const auto second = State::capture(*fast);
                   const auto sibling = State::capture(*slow);
                   if (!base || base->records != product->get()->scene || base->retired_ids != std::vector<StableId>{ 200 } ||
                       !first || !second || !sibling || !Probe::independent(*first, *second, *base) ||
                       !Probe::independent(*sibling, *second, *base)) { return false; }""",
                """const auto weak = Probe::witness(*first);
                   { const auto copy = *first; first.reset(); if (weak.expired() || copy.tick() != 1) { return false; } }
                   if (!weak.expired() || Probe::witness(*second).expired()) { return false; }""",
                """const Vec3 shifted{ 7, 3, -2 };
                   if (!world.apply_root_translations({ { 40, root, shifted } })) { return false; }""",
                "const auto moved = scene.capture(clock.completed()); const auto moved_fast = State::capture(*fast);",
                """if (!moved || !moved_fast || *moved != expected_move || *moved == *base ||
                       !world.apply_root_translations({ { 40, root, *original } }) ||
                       !world.destroy(world.create(201))) { return false; }""",
                """const auto retired = scene.capture(clock.completed()); const auto retired_fast = State::capture(*fast);
                   auto expected_retired = *base; expected_retired.retired_ids.push_back(201);
                   if (!retired || !retired_fast || *retired != expected_retired) { return false; }""",
                """auto substituted = *base; substituted.retired_ids = { 201 };
                   return direct_resume(*product, *base, *second, true) &&
                          direct_resume(*product, *moved, *moved_fast, true) &&
                          direct_resume(*product, *retired, *retired_fast, true) &&
                          direct_resume(*product, *base, *moved_fast, false) &&
                          direct_resume(*product, *base, *retired_fast, false) &&
                          direct_resume(*product, substituted, *second, false) &&
                          join(registry, *product, *base, *sibling, *second, true) &&
                          join(registry, *product, *base, *sibling, *moved_fast, false) &&
                          join(registry, *product, *base, *sibling, *retired_fast, false) &&
                          join(registry, *product, *moved, *sibling, *second, false);""",
            )

        self.check_mutations(
            verify,
            ("receiver.retired_ids() != checkpoint.retired_ids", "false"),
            ("receiver.generator() != checkpoint.generator", "false"),
            ("receiver.generator() != checkpoint.generator",
             "receiver.generator().has_value() != checkpoint.generator.has_value()"),
            ("const auto owner = state.resume(receiver, *clock, product, actor, fixture::left);",
             "auto extra = receiver.snapshot(); const auto owner = state.resume(receiver, *clock, product, actor, fixture::left);"),
            ("Probe::independent(*first, *second, *base)", "Probe::independent(*first, *second, WorldCheckpoint{})"),
            ("Probe::independent(*sibling, *second, *base)", "Probe::independent(*sibling, *second)"),
            ("auto runtime = RestoredRuntime::from_checkpoint(registry, checkpoint, 10, 2, 1, {});",
             "static auto runtime = RestoredRuntime::from_checkpoint(registry, checkpoint, 10, 2, 1, {});"),
            ("{ 20, fixture::right, slow, 70 }, { 70, fixture::left, fast, {} }",
             "{ 70, fixture::left, fast, {} }, { 20, fixture::right, slow, 70 }"),
            ("!view && !runtime->running() && !runtime->world() && !runtime->capture()", "!view"),
            ("const auto second = State::capture(*fast);", "const auto second = first;"),
            ("const auto second = State::capture(*fast);",
             "const auto second = State::capture(*fast); auto extra = State::capture(*fast);"),
            ("const auto base = scene.capture(clock.completed());",
             "const auto base = scene.capture(clock.completed()); auto extra = scene.capture(clock.completed());"),
            ("first.reset();", ""),
            ("!weak.expired() || Probe::witness(*second).expired()", "Probe::witness(*second).expired()"),
            ("*moved == *base ||", ""),
            ("expected_retired.retired_ids.push_back(201);", ""),
            ("substituted.retired_ids = { 201 };", "substituted.retired_ids.clear();"),
            ("join(registry, *product, *base, *sibling, *moved_fast, false)",
             "join(registry, *product, *base, *moved_fast, *second, false)"),
            ("join(registry, *product, *base, *sibling, *retired_fast, false) &&", ""),
            ("join(registry, *product, *moved, *sibling, *second, false)",
             "join(registry, *product, *base, *sibling, *second, true)"),
        )

    def test_same_count_different_reservations_refuse_old_images_on_fresh_receivers(self):
        guard = "if (!reservation_receivers(registry, *product, *base, *sibling, *second)) { return false; }"
        old_pair = "join(registry, product, base, old_slow, old_fast, true)"
        stale_pair = "join(registry, product, *changed, old_slow, old_fast, false)"
        current_pair = "join(registry, product, *changed, *current_slow, *current_fast, true)"
        mixed_pair = "join(registry, product, *changed, *current_slow, old_fast, false)"

        def verify(source):
            require_order(
                body(source, DIRECT),
                "const auto base = scene.capture(clock.completed());",
                "if (!base || base->records != product->get()->scene || base->retired_ids != std::vector<StableId>{ 200 } ||",
                guard,
                "const Vec3 shifted{ 7, 3, -2 };",
            )
            require_order(
                body(source, "inline bool reservation_receivers("),
                """CheckpointScene donor(registry); auto &world = donor.world(); FixedStep clock(10, 2);
                   if (!world.spawn_batch(base.records)) { return false; }""",
                """auto slow = BehaviorSequence::bind(world, clock, product, world.find(20), fixture::right, 1, world.find(70));
                   auto fast = BehaviorSequence::bind(world, clock, product, world.find(70), fixture::left, 2);
                   if (!slow || !fast || !clock.advance(10) || clock.begin_tick() != 1 ||
                       slow->tick() != SequenceStatus::Running || fast->tick() != SequenceStatus::Running ||
                       !clock.complete_tick(1) || !world.destroy(world.create(201))) { return false; }""",
                """const auto changed = donor.capture(clock.completed());
                   const auto current_slow = State::capture(*slow); const auto current_fast = State::capture(*fast);
                   auto expected = base; expected.retired_ids = { 201 };
                   if (!changed || *changed != expected || !current_slow || !current_fast) { return false; }""",
                f"return {old_pair} && {stale_pair} && {current_pair} && {mixed_pair};",
            )

        self.check_mutations(
            verify,
            (guard, ""),
            (guard, guard.replace("return false;", "return true;")),
            ("if (!world.spawn_batch(base.records))", "if (false)"),
            ("!clock.complete_tick(1) || !world.destroy(world.create(201)))",
             "!clock.complete_tick(1) || !world.destroy(world.create(200)))"),
            ("expected.retired_ids = { 201 };", "expected.retired_ids.clear();"),
            ("*changed != expected", "changed->retired_ids.size() != expected.retired_ids.size()"),
            ("!current_slow || !current_fast", "!current_slow"),
            (f"{old_pair} &&", ""),
            (f"{stale_pair} &&", ""),
            (stale_pair, stale_pair.replace("false", "true")),
            (f"{current_pair} &&", ""),
            (f"{stale_pair} && {current_pair}", f"{current_pair} && {stale_pair}"),
            (mixed_pair, current_pair),
            (mixed_pair, mixed_pair.replace("*current_slow", "old_slow")),
            (mixed_pair, mixed_pair.replace("false", "true")),
        )

    def test_global_wrapper_requires_both_fixture_paths(self):
        def verify(source):
            self.assertEqual(source.count(compact(WRAPPER)), 1)
            self.assertNotIn(compact(WRAPPER), body(source, "namespace egp"))
            self.assertEqual(body(source, WRAPPER), compact("""
                namespace cases = egp::native_world_test::sequence_sharing_cases;
                return cases::fork_lifetime() && cases::direct_images();
            """))

        self.check_mutations(
            verify,
            ("cases::fork_lifetime() && cases::direct_images()", "cases::fork_lifetime()"),
            ("cases::fork_lifetime() && cases::direct_images()", "cases::direct_images()"),
        )


if __name__ == "__main__":
    unittest.main()
