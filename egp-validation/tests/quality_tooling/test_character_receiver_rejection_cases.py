"""Portable source controls for CharacterReceiver refusal and recovery."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "character_receiver_rejection_cases.h"


class CharacterReceiverRejectionCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                original, replacement = compact(original), compact(replacement)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_distinct_input_refusals_precede_clean_retry_and_paired_capture(self):
        def verify(source):
            self.assertEqual(
                body(source, "inline bool inputs("),
                compact("""const auto donor = f::save(workers);
                           if (!donor) { return false; }
                           const auto &saved = donor->saved;
                           const auto refuses = [&](const CharacterCheckpoint &pair, const CharacterSchema &schema, TimerEvent event) {
                               return !CharacterReceiver::restore(types, pair, schema, event, workers);
                           };
                           auto schema = f::schema;
                           ++schema.vector.version;
                           bool passed = refuses(saved, schema, f::event);
                           TypeRegistry newer;
                           if (newer.register_type(schema.link) != RegistrationResult::Added ||
                               newer.register_type(schema.vector) != RegistrationResult::Added ||
                               newer.register_type(schema.opaque) != RegistrationResult::Added || !newer.freeze()) { return false; }
                           passed &= !CharacterReceiver::restore(newer, saved, schema, f::event, workers);
                           schema = f::schema;
                           schema.link.name = "player.other";
                           passed &= refuses(saved, schema, f::event);
                           schema = f::schema;
                           schema.opaque.kind = ValueKind::Vec3;
                           passed &= refuses(saved, schema, f::event);
                           schema.opaque = schema.link;
                           passed &= refuses(saved, schema, f::event);
                           for (const auto wrong : { TimerEvent{ 2, f::player, f::original, 1, 77 },
                                       TimerEvent{ 1, f::peer, f::original, 1, 77 }, TimerEvent{ 1, f::player, f::peer, 1, 77 },
                                       TimerEvent{ 1, f::player, f::original, 2, 77 }, TimerEvent{ 1, f::player, f::original, 1, 78 } }) {
                               passed &= refuses(saved, f::schema, wrong);
                           }
                           auto invalid = saved;
                           invalid.record.key = 0;
                           passed &= refuses(invalid, f::schema, f::event);
                           for (const StableId owner : { StableId{}, f::original, f::peer }) {
                               passed &= refuses({ f::record, owner, f::original, saved.timed }, f::schema, f::event);
                           }
                           for (const StableId target : { StableId{}, f::player, f::peer }) {
                               passed &= refuses({ f::record, f::player, target, saved.timed }, f::schema, f::event);
                           }
                           auto clean = CharacterReceiver::restore(types, saved, f::schema, f::event, workers);
                           if (!clean || clean->held() || clean->tick() != 20) { return false; }
                           const auto copy = clean->capture();
                           return passed && copy && f::same_record(copy->record) && copy->player == f::player &&
                               copy->character == f::original && copy->timed.world() == saved.timed.world() &&
                               copy->timed.timers() == saved.timed.timers();"""),
            )

        self.check_mutations(
            verify,
            ("return !CharacterReceiver::restore(types, pair, schema, event, workers);", "return true;"),
            ("++schema.vector.version;", ""),
            ("restore(newer, saved, schema, f::event, workers)", "restore(types, saved, schema, f::event, workers)"),
            ("invalid.record.key = 0;", ""),
            ("TimerEvent{ 1, f::player, f::original, 1, 78 }", "TimerEvent{ 1, f::player, f::original, 2, 77 }"),
            ("{ StableId{}, f::original, f::peer }", "{ StableId{}, f::original }"),
            ("refuses({ f::record, f::player, target, saved.timed }", "refuses({ f::record, target, f::original, saved.timed }"),
            ("auto clean = CharacterReceiver::restore(types, saved, f::schema, f::event, workers);",
             "if (!passed) { return false; } auto clean = CharacterReceiver::restore(types, saved, f::schema, f::event, workers);"),
            ("|| clean->held()", ""),
            ("copy->character == f::original &&", ""),
            ("copy->timed.world() == saved.timed.world() &&", ""),
            ("copy->timed.timers() == saved.timed.timers()", "true"),
        )

    def test_live_donor_builds_distinct_shapes_and_real_timer_ids(self):
        def verify(source):
            require_order(
                body(source, "inline bool simulation("),
                "shape == Shape::Nonleaf ? actor.object : root.object",
                """config.components = {
                       { f::player, f::schema.link.id, shape == Shape::WrongLink ? f::peer : f::original,
                           shape == Shape::DisabledLink ? f::disabled : ComponentSwitch{} },
                       { shape == Shape::MissingVector ? f::peer : f::original, f::schema.vector.id, f::motion },
                       { shape == Shape::MissingOpaque ? f::peer : f::original,
                           shape == Shape::OtherColumn ? extra.id : f::schema.opaque.id, f::original, f::disabled },
                   };
                   if (shape == Shape::Incoming) {
                       config.components.push_back({ f::peer, f::schema.link.id, f::original, f::disabled });
                   } else if (shape == Shape::Outgoing) {
                       config.components.push_back({ f::original, f::schema.link.id, f::peer });
                   } else if (shape == Shape::ExtraColumn) {
                       config.components.push_back({ f::peer, extra.id, f::original });
                   }""",
                "config.tags = RuntimeTags{ *policy, { { marked, f::peer } } };",
                """Standalone source;
                   if (!draft || !source.start(*draft, root, std::move(config))) { return false; }
                   auto event = f::event;
                   if (shape == Shape::OtherOwner) { event.owner = f::peer; }
                   else if (shape == Shape::OtherTarget) { event.target = f::peer; }
                   const auto timers = RuntimeTimers::attach_bounded(source, 2);
                   if (!timers || timers->schedule(event.owner, event.target, event.version, event.cause, 2) != event.id) {
                       return false;
                   }
                   TimerSnapshot expected{ 1, 100, 1, { { event, 100 } } };
                   if (shape == Shape::Cancelled) {
                       if (!timers->cancel(event.id)) { return false; }
                       expected.pending.clear();
                   } else if (shape == Shape::Twice) {
                       auto second = event;
                       second.id = 2;
                       if (timers->schedule(event.owner, event.target, event.version, event.cause, 2) != second.id) {
                           return false;
                       }
                       expected.last_id = second.id;
                       expected.pending.push_back({ second, 100 });
                   }
                   if (!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}) { return false; }
                   const auto saved = timers->capture(source);
                   if (!saved || saved->timers() != expected || saved->world().tick != 1) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("shape == Shape::Nonleaf ? actor.object : root.object", "root.object"),
            ("Shape::DisabledLink ? f::disabled : ComponentSwitch{}", "ComponentSwitch{}"),
            ("Shape::MissingVector ? f::peer : f::original", "f::original"),
            ("Shape::MissingOpaque ? f::peer : f::original", "f::original"),
            ("Shape::OtherColumn ? extra.id : f::schema.opaque.id", "f::schema.opaque.id"),
            ("{ f::peer, f::schema.link.id, f::original, f::disabled }", "{ f::peer, f::schema.link.id, f::original }"),
            ("config.tags = RuntimeTags{ *policy, { { marked, f::peer } } };", "config.tags = RuntimeTags{ *policy, {} };"),
            ("event.owner = f::peer;", "event.target = f::peer;"),
            ("if (!timers->cancel(event.id)) { return false; }", ""),
            ("second.id = 2;", "second.id = event.id;"),
            ("if (timers->schedule(event.owner, event.target, event.version, event.cause, 2) != second.id) { return false; }", ""),
            ("|| saved->timers() != expected", ""),
        )

    def test_failed_receiver_is_observed_before_ordinary_restore_and_exact_recapture(self):
        def verify(source):
            self.assertTrue(body(source, "inline bool simulation(").endswith(compact("""
                const CharacterCheckpoint pair{ f::record, f::player, f::original, *saved };
                auto receiver = CharacterReceiver::restore(types, pair, f::schema, event, workers);
                if (shape == Shape::Control) {
                    return receiver && receiver->tick() == 1 && receiver->step_one() && receiver->held() == TimerDelivery{ 2, event };
                }
                if (receiver) { return false; }
                auto clock = FixedStep::from_completed(100, 1, 1);
                auto fork = RuntimeTimers::restore_bounded(types, *saved, clock, workers, {}, 2, policy);
                if (!fork || clock || !fork->runtime) { return false; }
                const auto again = fork->timers.capture(*fork->runtime);
                return again && again->world() == saved->world() && again->timers() == expected;
            """)))

        self.check_mutations(
            verify,
            ("restore(types, pair, f::schema, event, workers)", "restore(types, pair, f::schema, f::event, workers)"),
            ("receiver->step_one() && receiver->held() == TimerDelivery{ 2, event }",
             "receiver->held() == TimerDelivery{ 2, event } && receiver->step_one()"),
            ("if (receiver) { return false; }", ""),
            (
                "if (receiver) { return false; } auto clock = FixedStep::from_completed(100, 1, 1);",
                "auto clock = FixedStep::from_completed(100, 1, 1); if (receiver) { return false; }",
            ),
            ("workers, {}, 2, policy", "workers, {}, 1, policy"),
            ("!fork || clock || !fork->runtime", "!fork || !fork->runtime"),
            ("again->world() == saved->world() &&", ""),
            ("again->timers() == expected", "true"),
        )

    def test_every_shape_and_both_worker_counts_contribute_independently(self):
        def verify(source):
            self.assertTrue(body(source, "inline bool exercise(").endswith(compact("""
                bool passed = inputs(types, workers);
                for (const auto shape : { Shape::Control, Shape::Cancelled, Shape::Twice, Shape::OtherOwner, Shape::OtherTarget,
                            Shape::DisabledLink, Shape::WrongLink, Shape::Incoming, Shape::Outgoing, Shape::Nonleaf,
                            Shape::MissingVector, Shape::MissingOpaque, Shape::ExtraColumn, Shape::OtherColumn, Shape::Tagged }) {
                    passed &= simulation(types, shape, workers);
                }
                return passed;
            """)))
            self.assertEqual(
                body(source, "inline bool run_character_receiver_rejection_cases()"),
                compact("""namespace cases = egp::native_world_test::character_receiver_rejection_cases;
                           const bool serial = cases::exercise(1);
                           const bool parallel = cases::exercise(2);
                           return serial && parallel;"""),
            )

        self.check_mutations(
            verify,
            ("Shape::Control, Shape::Cancelled, Shape::Twice", "Shape::Control, Shape::Twice, Shape::Cancelled"),
            ("Shape::OtherColumn, Shape::Tagged })", "Shape::OtherColumn })"),
            ("passed &= simulation(types, shape, workers);", "passed = passed && simulation(types, shape, workers);"),
            ("passed &= simulation(types, shape, workers);", "simulation(types, shape, workers);"),
            ("const bool parallel = cases::exercise(2);", "const bool parallel = serial && cases::exercise(2);"),
            ("return serial && parallel;", "return serial;"),
        )


if __name__ == "__main__":
    unittest.main()
