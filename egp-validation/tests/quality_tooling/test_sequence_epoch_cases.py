"""Portable source controls for sequence identity across a World restore."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "sequence_epoch_cases.h"
REPLACED = "inline bool replaced(const World &world, Handle before, Handle after, const Snapshot &rows)"
RESTART = "inline bool restart()"
OBSERVATION = "inline bool owned_observation()"
WRAPPER = "inline bool run_sequence_epoch_cases()"


class SequenceEpochCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, signature, verify, *mutations):
        source = body(self.source, signature)
        verify(source)
        for old, new in mutations:
            with self.subTest(removed_or_changed=old):
                original = compact(old)
                self.assertEqual(source.count(original), 1)
                changed = source.replace(original, compact(new), 1)
                self.assertNotEqual(source, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_replacement_changes_epoch_without_changing_rows_slot_or_generation(self):
        def verify(source):
            self.assertEqual(source, compact("""
                return world.snapshot() == rows && !world.events().empty() &&
                    world.events().back().kind == EventKind::Restored &&
                    world.epoch() != before.epoch && world.alive(after) &&
                    !world.alive(before) && world.id(after) == 70 &&
                    after.slot == before.slot && after.generation == before.generation;
            """))

        self.check_mutations(
            REPLACED, verify,
            ("world.snapshot() == rows && ", ""),
            ("world.events().back().kind == EventKind::Restored && ", ""),
            ("world.epoch() != before.epoch", "world.epoch() == before.epoch"),
            ("world.alive(after) && ", ""),
            ("!world.alive(before) && ", ""),
            ("world.id(after) == 70 && ", ""),
            ("after.slot == before.slot && ", ""),
            (" && after.generation == before.generation", ""),
        )

    def test_stale_actor_cancels_once_and_only_reacquired_actor_can_start_fresh(self):
        def verify(source):
            require_order(
                source,
                "const auto rows = world.snapshot(); const auto before = world.find(70);",
                "auto old = BehaviorSequence::bind(world, clock, *product, before, base::actor, 2);",
                "!base::step(world, clock, scheduler, *old, 1, Status::Running)",
                """!clock.advance(10) || clock.begin_tick() != 2 ||
                    !scheduler.run(world, { { Phase::Simulate, 1, [](const Snapshot &view) {
                        return Commands{ Restore{ view } };
                    } } })) { return false; }""",
                "const auto after = world.find(70);",
                """constexpr std::array<SequenceTrace, 3> expected{ {
                    { 1, Event::Entered, "start", 0 },
                    { 1, Event::Entered, "zeta", 1 },
                    { 2, Event::Cancelled, "zeta", 1 },
                } };""",
                """return old->status() == Status::Cancelled && old->last_tick() == 2 && old->actor() == before &&
                    std::equal(trace.begin(), trace.end(), expected.begin(), expected.end());""",
                """if (!replaced(world, before, after, rows) || old->tick() != Status::Cancelled || !cancelled() ||
                    old->cancel() || old->tick() != Status::Rejected || !clock.complete_tick(2) ||
                    !clock.advance(10) || clock.begin_tick() != 3 || old->tick() != Status::Rejected ||
                    !cancelled() || !clock.complete_tick(3)) { return false; }""",
                """FixedStep fresh_clock(10, 1);
                    if (BehaviorSequence::bind(world, fresh_clock, *product, before, base::actor, 2)) {
                        return false;
                    }
                    auto fresh = BehaviorSequence::bind(world, fresh_clock, *product, after, base::actor, 2);""",
                """if (!fresh || fresh->actor() != after || fresh->status() != Status::Ready || fresh->last_tick() ||
                    !fresh->trace().empty() || !base::step(world, fresh_clock, scheduler, *fresh, 1, Status::Running)) {
                    return false;
                }""",
                """return std::equal(trace.begin(), trace.end(), expected.begin(), expected.begin() + 2) &&
                    cancelled();""",
            )

        self.check_mutations(
            RESTART, verify,
            ("Restore{ view }", "Restore{ {} }"),
            ("!replaced(world, before, after, rows) || ", ""),
            ('{ 2, Event::Cancelled, "zeta", 1 }', '{ 3, Event::Cancelled, "zeta", 1 }'),
            ("old->cancel() || ", ""),
            ("clock.begin_tick() != 3 || old->tick() != Status::Rejected", "clock.begin_tick() != 3"),
            ("old->actor() == before", "old->actor() == after"),
            ("if (BehaviorSequence::bind(world, fresh_clock, *product, before, base::actor, 2))",
             "if (false)"),
            ("auto fresh = BehaviorSequence::bind(world, fresh_clock, *product, after, base::actor, 2);",
             "auto fresh = BehaviorSequence::bind(world, fresh_clock, *product, before, base::actor, 2);"),
            ("fresh->status() != Status::Ready || ", ""),
            ("!fresh->trace().empty() || ", ""),
            (" && cancelled();", ";"),
        )

    def test_saved_observation_keeps_cancelled_handle_and_trace_after_teardown(self):
        def verify(source):
            require_order(
                source,
                "std::optional<SequenceObservation> saved; Handle before; {",
                "restore_requested.exchange(false) ? Commands{ Restore{ view } } : Commands{}",
                "session.start_cooked_with_sequences(*product, std::move(config), { { 70, 2, {} } })",
                """const auto running = session.sequence(70);
                    if (!running || running->status != Status::Running || running->last_tick != 1) { return false; }
                    before = running->actor;
                    const auto rows = session.world()->snapshot();
                    restore_requested.store(true);""",
                """if (!session.advance(10) || !session.world() ||
                    !replaced(*session.world(), before, session.world()->find(70), rows) || !session.role(70) ||
                    session.cancel_sequence(70) || !session.advance(10)) { return false; }""",
                """saved = session.sequence(70);
                    session.stop();
                    if (session.world() || session.cooked_scene() || session.sequence(70)) { return false; }
                    }""",
                """return saved && saved->actor == before && saved->status == Status::Cancelled &&
                    saved->last_tick == 2 && saved->trace == std::vector<SequenceObservationEvent>{
                        { 1, Event::Entered, "start", 0 },
                        { 1, Event::Entered, "zeta", 1 },
                        { 2, Event::Cancelled, "zeta", 1 },
                    };""",
            )

        self.check_mutations(
            OBSERVATION, verify,
            ("restore_requested.exchange(false)", "restore_requested.load()"),
            ("!replaced(*session.world(), before, session.world()->find(70), rows) || ", ""),
            ("!session.role(70) || ", ""),
            ("session.cancel_sequence(70) || !session.advance(10)", "session.cancel_sequence(70)"),
            ("saved = session.sequence(70);", "saved = running;"),
            ("saved = session.sequence(70); session.stop();", "session.stop(); saved = session.sequence(70);"),
            ("saved->actor == before && ", ""),
            ("saved->status == Status::Cancelled && ", ""),
            ('{ 2, Event::Cancelled, "zeta", 1 },', ""),
        )

    def test_wrapper_requires_both_independent_paths(self):
        def verify(source):
            self.assertEqual(source, compact("""
                namespace cases = egp::native_world_test::sequence_epoch_cases;
                const bool restart = cases::restart();
                const bool owned = cases::owned_observation();
                return restart && owned;
            """))

        self.check_mutations(
            WRAPPER, verify,
            ("cases::restart()", "true"),
            ("cases::owned_observation()", "true"),
            ("return restart && owned;", "return restart || owned;"),
        )


if __name__ == "__main__":
    unittest.main()
