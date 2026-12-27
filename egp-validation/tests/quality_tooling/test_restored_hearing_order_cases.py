"""Portable source controls for the receiver-side hearing order fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "restored_hearing_order_cases.h"
SAMPLE = "inline bool sample(RestoredRuntime &runtime, const SequenceCapture &saved, bool move)"
WRAPPER = "inline bool run_restored_hearing_order_cases()"


class RestoredHearingOrderCasesTests(unittest.TestCase):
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

    def test_checkpoint_builds_two_independent_receivers_and_requires_both_samples(self):
        def verify(source):
            require_order(
                body(source, "inline std::optional<SequenceCapture> save()"),
                "const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);",
                "config.duration = 10; config.max_ticks_per_batch = 2;",
                "return Commands{ Spawn{ { { 103, 0, outside } } } };",
                """Standalone donor;
                   if (!product || !donor.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 70 } }) ||
                       !donor.advance(10)) { return std::nullopt; }
                   return donor.capture_sequences();""",
            )
            require_order(
                body(source, "inline bool run()"),
                """const auto saved = save();
                   TypeRegistry types;
                   if (!saved || saved->checkpoint().tick != 1 || saved->rows().size() != 2 ||
                       !types.freeze() || !std::ranges::equal(types.view(), saved->schema())) { return false; }""",
                """const auto restore = [&] {
                       return RestoredRuntime::from_checkpoint(types, saved->checkpoint(), saved->duration(),
                           saved->max_ticks_per_batch(), 2, sequence_capture_cases::systems(standalone_sequence_cases::Route::Normal),
                           saved->policy());
                   };""",
                """auto stationary = restore();
                   auto moving = restore();
                   if (!stationary || !moving || !stationary->world() || !moving->world() ||
                       stationary->world()->epoch() == moving->world()->epoch()) { return false; }
                   const bool missed = sample(*stationary, *saved, false);
                   const bool heard = sample(*moving, *saved, true);
                   return missed && heard;""",
            )
            self.assertEqual(source.count(compact(WRAPPER)), 1)
            self.assertNotIn(compact(WRAPPER), body(source, "namespace egp::native_world_test::restored_hearing_order_cases"))
            self.assertEqual(body(source, WRAPPER),
                             compact("return egp::native_world_test::restored_hearing_order_cases::run();"))

        self.check_mutations(
            verify,
            ("Spawn{ { { 103, 0, outside } } }", "Spawn{ { { 103, 40, outside } } }"),
            ("!donor.advance(10)", "!donor.advance(0)"),
            ("saved->checkpoint().tick != 1 ||", ""),
            ("!std::ranges::equal(types.view(), saved->schema())", "false"),
            ("auto moving = restore();", "auto &moving = stationary;"),
            ("stationary->world()->epoch() == moving->world()->epoch()", "false"),
            ("sample(*stationary, *saved, false)", "sample(*stationary, *saved, true)"),
            ("sample(*moving, *saved, true)", "sample(*stationary, *saved, true)"),
            ("const bool heard = sample(*moving, *saved, true);", "const bool heard = missed && sample(*moving, *saved, true);"),
            ("return missed && heard;", "return heard;"),
            ("return egp::native_world_test::restored_hearing_order_cases::run();", "return true;"),
        )

    def test_participant_commits_only_the_independent_emitter_after_graph_at_open_tick_two(self):
        def verify(source):
            require_order(source, "inline constexpr Vec3 outside{ 8, 1, 0 };", "inline constexpr Vec3 inside{ 0, 1, 0 };")
            owner = body(source, "class MoveEmitter final : public PhysicsParticipant")
            require_order(
                owner,
                "explicit MoveEmitter(Handle source) : emitter(source) {}",
                """bool bind(const World &world, const FixedStep &clock) override {
                       if (timer || clock.begun() != 1 || clock.completed() != 1 || world.id(emitter) != 103 ||
                           world.parent(emitter) != Handle{} || world.world_position(emitter) != outside) { return false; }
                       timer = &clock;
                       return true;
                   }""",
                """bool commit(World &world, FixedStep::Count tick) override {
                       if (!timer || tick != 2 || timer->begun() != tick || timer->completed() != 1 ||
                           !world.alive(world.find(104)) || world.world_position(emitter) != outside) { return false; }
                       return world.apply_root_translations({ { 103, emitter, inside } });
                   }""",
                "Handle emitter; const FixedStep *timer = nullptr;",
            )

        self.check_mutations(
            verify,
            ("outside{ 8, 1, 0 }", "outside{ 0, 1, 0 }"),
            ("inside{ 0, 1, 0 }", "inside{ 8, 1, 0 }"),
            ("world.id(emitter) != 103 ||", ""),
            ("world.parent(emitter) != Handle{} ||", ""),
            ("timer = &clock;", ""),
            ("tick != 2 ||", ""),
            ("timer->begun() != tick ||", ""),
            ("timer->completed() != 1 ||", ""),
            ("!world.alive(world.find(104)) ||", ""),
            ("return world.apply_root_translations({ { 103, emitter, inside } });", "return true;"),
            ("apply_root_translations({ { 103, emitter, inside } })", "apply_root_translations({ { 103, emitter, outside } })"),
        )

    def test_same_listener_contract_and_current_emitter_stage_before_acknowledgement(self):
        def verify(source):
            require_order(
                body(source, SAMPLE),
                """const auto *world = runtime.world();
                   if (!world || runtime.capture() != saved.checkpoint()) { return false; }
                   const auto emitter = world->find(103);
                   const auto slow = world->find(20);
                   const auto fast = world->find(70);""",
                """if (!world->alive(emitter) || world->parent(emitter) != Handle{} || world->world_position(emitter) != outside ||
                       world->world_position(slow) != inside || world->world_position(fast) != inside ||
                       world->alive(world->find(104))) { return false; }""",
                """if (move && !runtime.attach_physics(std::make_unique<MoveEmitter>(emitter))) { return false; }
                   const std::array listeners{ HearingListener{ 20, slow, 7, 2, 1 }, HearingListener{ 70, fast, 7, 2, 1 } };
                   const auto batch = RestoredSequence::attach_with_hearing(runtime, saved.product(), saved.rows(), listeners, 2);
                   const HearingPulse pulse{ 2, 11, 103, emitter, 7 };""",
                """if (!batch || !batch->feed.stage(std::array{ pulse }) || !runtime.advance(4) ||
                       runtime.clock().completed() != 1 || runtime.clock().remainder() != 4 || batch->feed.completed() ||
                       world->world_position(emitter) != outside || !runtime.advance(6) || !runtime.running() ||
                       runtime.clock().begun() != 2 || runtime.clock().completed() != 2 || runtime.clock().remainder() != 0) {
                       return false;
                   }""",
            )

        self.check_mutations(
            verify,
            ("runtime.capture() != saved.checkpoint()", "false"),
            ("const auto slow = world->find(20);", "const auto slow = world->find(70);"),
            ("const auto emitter = world->find(103);", "const auto emitter = world->find(40);"),
            ("world->alive(world->find(104)))", "false)"),
            ("if (move && !runtime.attach_physics", "if (!runtime.attach_physics"),
            ("HearingListener{ 70, fast, 7, 2, 1 }", "HearingListener{ 70, fast, 7, move ? 9 : 2, 1 }"),
            ("saved.rows(), listeners, 2", "saved.rows(), listeners, 1"),
            ("const HearingPulse pulse{ 2, 11, 103, emitter, 7 };", "const HearingPulse pulse{ 1, 11, 103, emitter, 7 };"),
            ("!batch->feed.stage(std::array{ pulse }) ||", ""),
            ("runtime.clock().remainder() != 4 || batch->feed.completed() ||", "runtime.clock().remainder() != 4 ||"),
            ("!runtime.advance(6) ||", "!runtime.advance(10) ||"),
        )

    def test_committed_pose_discriminates_exact_misses_from_hits_with_unchanged_listeners(self):
        def verify(source):
            require_order(
                body(source, SAMPLE),
                """const auto a = batch->sequences.sequence(20);
                   const auto b = batch->sequences.sequence(70);
                   const auto rows = batch->feed.completed();
                   return a && b && a->actor == slow && b->actor == fast && a->last_tick == 2 && b->last_tick == 2 &&
                          a->status == SequenceStatus::Running && b->status == SequenceStatus::Running &&
                          world->alive(world->find(104)) && world->find(103) == emitter && world->parent(emitter) == Handle{} &&
                          world->world_position(slow) == inside && world->world_position(fast) == inside &&
                          world->world_position(emitter) == (move ? inside : outside) &&
                          rows == (move ? hearing_feed_cases::expected(2, slow, fast, 1, pulse) :
                                          hearing_feed_cases::expected(2, slow, fast, 1));""",
            )

        self.check_mutations(
            verify,
            ("a->actor == slow && b->actor == fast &&", ""),
            ("a->last_tick == 2 && b->last_tick == 2 &&", ""),
            ("world->find(103) == emitter &&", ""),
            ("world->world_position(slow) == inside && world->world_position(fast) == inside &&", ""),
            ("world->world_position(emitter) == (move ? inside : outside) &&", ""),
            ("hearing_feed_cases::expected(2, slow, fast, 1, pulse)", "hearing_feed_cases::expected(2, slow, fast, 1)"),
            ("hearing_feed_cases::expected(2, slow, fast, 1));", "hearing_feed_cases::expected(2, slow, fast, 1, pulse));"),
            ("rows == (move ?", "rows.has_value() && (move ?"),
        )


if __name__ == "__main__":
    unittest.main()
