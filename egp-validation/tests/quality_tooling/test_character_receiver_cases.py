"""Portable source controls for the five-second character receiver fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/character_receiver_cases.h"
EXERCISE = "inline bool exercise(std::size_t workers)"


class CharacterReceiverCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, verify, *mutations):
        verify(self.source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(self.source.count(needle), 1)
                changed = self.source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, self.source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_donor_seeds_five_seconds_at_start_and_returns_only_a_tick_twenty_pair(self):
        def verify(source):
            require_order(source,
                          "inline constexpr StableId player = 10, original = 20, peer = 30, replacement = 40;",
                          "inline constexpr documents::LocalPlayerRecord record{ 501, -37 };",
                          "inline constexpr TimerEvent event{ 1, player, original, 1, 77 };",
                          "inline constexpr ComponentSwitch disabled{ false };")
            self.assertEqual(body(source, "inline bool same_record("),
                             compact("return value.key == record.key && value.value == record.value;"))
            self.assertEqual(body(source, "struct Donor"), compact("""
                CharacterCheckpoint saved; Handle owner; Handle actor; Handle bystander;
            """))
            case = body(source, "inline std::optional<Donor> save(")
            require_order(
                case,
                "auto draft = Draft::rehydrate(std::move(scene), { { root, player }, { actor, original }, { other, peer } }, {}, peer);",
                "config.duration = 100; config.max_ticks_per_batch = 1; config.workers = workers;",
                "config.types = { schema.link, schema.vector, schema.opaque };",
                """config.components = {
                    { player, schema.link.id, original }, { original, schema.vector.id, motion },
                    { original, schema.opaque.id, original, disabled }, { peer, schema.opaque.id, original },
                };""",
            )
            self.assertTrue(case.endswith(compact("""
                Standalone source;
                if (!draft || !source.start(*draft, root, std::move(config))) { return std::nullopt; }
                const auto timers = RuntimeTimers::attach_bounded(source, 1);
                if (!timers || timers->schedule(player, original, 1, 77, 50) != event.id) { return std::nullopt; }
                for (FixedStep::Count tick = 1; tick <= 20; ++tick) {
                    if (!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}) { return std::nullopt; }
                }
                const auto timed = timers->capture(source);
                if (!timed || timed->world().tick != 20 ||
                    timed->timers() != TimerSnapshot{ 20, 100, 1, { { event, 3000 } } }) { return std::nullopt; }
                return Donor{ { record, player, original, *timed }, source.world()->find(player),
                    source.world()->find(original), source.world()->find(peer) };
            """)))
            self.assertEqual(case.count("source.advance("), 1)
            self.assertEqual(case.count("timers->schedule("), 1)

        self.check_mutations(
            verify,
            ("record{ 501, -37 }", "record{ 501, 37 }"),
            ("value.key == record.key && value.value == record.value", "value.key == record.key"),
            ("CharacterCheckpoint saved; Handle owner;", "CharacterCheckpoint saved; Standalone source; Handle owner;"),
            ("config.duration = 100;", "config.duration = 10;"),
            ("config.workers = workers;", "config.workers = 1;"),
            ("{ original, schema.opaque.id, original, disabled },", "{ original, schema.opaque.id, original },"),
            ("RuntimeTimers::attach_bounded(source, 1)", "RuntimeTimers::attach(source)"),
            ("timers->schedule(player, original, 1, 77, 50)", "timers->schedule(player, original, 1, 77, 49)"),
            ("const auto timers = RuntimeTimers::attach_bounded(source, 1);",
             "source.advance(100); const auto timers = RuntimeTimers::attach_bounded(source, 1);"),
            ("tick <= 20", "tick < 20"),
            ("|| timers->take_due() != std::vector<TimerDelivery>{}", ""),
            ("timers->capture(source)", "source.capture()"),
            ("{ { event, 3000 } }", "{ { event, 2900 } }"),
            ("source.world()->find(original), source.world()->find(peer)",
             "source.world()->find(original), source.world()->find(player)"),
        )

    def test_silent_prefix_and_live_collision_retain_the_exact_held_delivery(self):
        def verify(source):
            case = body(source, EXERCISE)
            self.assertNotIn("returntrue;", case)
            require_order(
                case,
                "types.register_type(schema.link) != RegistrationResult::Added || "
                "types.register_type(schema.vector) != RegistrationResult::Added || "
                "types.register_type(schema.opaque) != RegistrationResult::Added || !types.freeze()",
                """const auto donor = save(workers);
                if (!donor) { return false; }
                auto receiver = CharacterReceiver::restore(types, donor->saved, schema, event, workers);
                if (!receiver || receiver->tick() != 20 || receiver->held()) { return false; }""",
                """const auto p = receiver->find(player), a = receiver->find(original), q = receiver->find(peer);
                if (!donor->owner.epoch || donor->actor.epoch != donor->owner.epoch ||
                    donor->bystander.epoch != donor->owner.epoch || !p.epoch || p.epoch != a.epoch ||
                    p.epoch != q.epoch || p.epoch == donor->owner.epoch || a == donor->actor || q == donor->bystander) {
                    return false;
                }""",
                """auto journal = receiver->events();
                const auto unchanged = [&] {
                    return same_record(receiver->record()) && receiver->events() == journal &&
                           receiver->find(player) == p && receiver->find(original) == a && receiver->find(peer) == q &&
                           receiver->find(replacement) == Handle{} &&
                           receiver->rows(41) == std::vector<ComponentRow>{ { player, p, original } } &&
                           receiver->rows(42) == std::vector<ComponentRow>{ { original, a, motion } } &&
                           receiver->rows(43) == std::vector<ComponentRow>{ { original, a, original, disabled }, { peer, q, original } };
                };""",
                """for (FixedStep::Count tick = 21; tick <= 49; ++tick) {
                    if (!receiver->step_one() || receiver->tick() != tick || receiver->held() || !unchanged()) {
                        return false;
                    }
                }
                const auto last = receiver->capture();
                if (!last || last->player != player || last->character != original || !same_record(last->record) ||
                    last->timed.world().tick != 49 || last->timed.timers() != TimerSnapshot{ 49, 100, 1, { { event, 100 } } } ||
                    receiver->retry_replace(replacement) || !receiver->step_one()) { return false; }
                const auto blocked = [&] {
                    return receiver->held() == TimerDelivery{ 50, event } && !receiver->capture() && !receiver->step_one() &&
                           receiver->tick() == 50 && receiver->held() == TimerDelivery{ 50, event } && unchanged();
                };
                if (!blocked() || receiver->retry_replace(peer) || !blocked() || !receiver->retry_replace(replacement)) {
                    return false;
                }""",
            )

        self.check_mutations(
            verify,
            ("CharacterReceiver::restore(types, donor->saved, schema, event, workers)",
             "CharacterReceiver::restore(types, donor->saved, schema, event, 1)"),
            ("p.epoch == donor->owner.epoch ||", ""),
            ("receiver->events() == journal &&", ""),
            ("&& receiver->find(peer) == q &&", "&&"),
            ("{ original, a, original, disabled }", "{ original, a, original }"),
            ("tick <= 49", "tick < 49"),
            ("receiver->held() || !unchanged()", "!unchanged()"),
            ("{ { event, 100 } }", "{ { event, 200 } }"),
            ("receiver->retry_replace(replacement) || !receiver->step_one()", "!receiver->step_one()"),
            ("&& !receiver->capture() && !receiver->step_one()", "&& !receiver->step_one()"),
            ("&& !receiver->capture() && !receiver->step_one()", "&& !receiver->capture()"),
            ("receiver->tick() == 50 && receiver->held() == TimerDelivery{ 50, event }", "receiver->tick() == 50"),
            ("receiver->retry_replace(peer)", "receiver->retry_replace(50)"),
            ("receiver->retry_replace(peer) || !blocked() ||", "receiver->retry_replace(peer) ||"),
            ("|| !receiver->retry_replace(replacement)", ""),
        )

    def test_publication_and_tick_fifty_one_preserve_retired_identity_and_disabled_switch(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """const auto b = receiver->find(replacement);
                journal.push_back({ EventKind::Created, replacement, player });
                journal.push_back({ EventKind::Destroyed, original, player });""",
                """if (b.epoch != p.epoch || b.slot == a.slot || receiver->held() || receiver->retry_replace(50) ||
                    receiver->step_one() || receiver->tick() != 50 || !same_record(receiver->record()) ||
                    receiver->find(original) != Handle{} || receiver->find(player) != p || receiver->find(peer) != q ||
                    receiver->events() != journal || receiver->rows(41) != std::vector<ComponentRow>{ { player, p, replacement } } ||
                    receiver->rows(42) != std::vector<ComponentRow>{ { replacement, b, motion } } ||
                    receiver->rows(43) != std::vector<ComponentRow>{ { peer, q, original }, { replacement, b, original, disabled } }) {
                    return false;
                }""",
                """const auto applied = receiver->capture();
                receiver.reset();
                const WorldCheckpoint expected{ 50,
                    { { player, 0, { 2, 0, 0 } }, { peer, player, { 0, 0, 7 } }, { replacement, player, { 0, 3, 0 } } },
                    { { schema.link, { { player, replacement } } },
                      { schema.vector, { { replacement, motion } } },
                      { schema.opaque, { { peer, original }, { replacement, original, disabled } } } },
                    { original } };
                return applied && same_record(applied->record) && applied->player == player && applied->character == replacement &&
                       applied->timed.world() == expected && applied->timed.timers() == TimerSnapshot{ 50, 100, 1, {} } &&
                       reopen(types, *applied, b, workers);""",
            )
            self.assertEqual(body(source, "inline bool reopen("), compact("""
                auto clock = FixedStep::from_completed(100, 1, 50);
                auto tail = RuntimeTimers::restore_bounded(types, saved.timed, clock, workers, {}, 1);
                if (!tail || clock || !tail->runtime || tail->runtime->capture() != saved.timed.world()) {
                    return false;
                }
                auto &runtime = *tail->runtime;
                const auto *world = runtime.world();
                const auto current = world->find(saved.character);
                if (world->epoch() == previous.epoch || world->alive(previous) || !world->alive(current) ||
                    world->find(original) != Handle{} || world->parent(current) != world->find(saved.player) ||
                    !runtime.advance(100) || runtime.clock().completed() != 51 ||
                    tail->timers.take_due() != std::vector<TimerDelivery>{}) { return false; }
                auto expected = saved.timed.world();
                expected.tick = 51;
                const auto settled = tail->timers.capture(runtime);
                return settled && settled->world() == expected && settled->timers() == TimerSnapshot{ 51, 100, 1, {} } &&
                       runtime.world()->find(replacement) == current && same_record(saved.record);
            """))
            self.assertEqual(body(source, "inline bool run_character_receiver_cases()"), compact("""
                namespace cases = egp::native_world_test::character_receiver_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.check_mutations(
            verify,
            ("journal.push_back({ EventKind::Created, replacement, player }); journal.push_back({ EventKind::Destroyed, original, player });",
             "journal.push_back({ EventKind::Destroyed, original, player }); journal.push_back({ EventKind::Created, replacement, player });"),
            ("b.slot == a.slot ||", ""),
            ("|| receiver->retry_replace(50)", ""),
            ("receiver->step_one() || receiver->tick() != 50", "receiver->tick() != 50"),
            ("{ replacement, b, original, disabled }", "{ replacement, b, original }"),
            ("receiver.reset();", ""),
            ("{ original } }; return applied", "{} }; return applied"),
            ("applied->timed.world() == expected &&", ""),
            ("TimerSnapshot{ 50, 100, 1, {} }", "TimerSnapshot{ 50, 100, 0, {} }"),
            ("reopen(types, *applied, b, workers)", "true"),
            ("RuntimeTimers::restore_bounded(types, saved.timed, clock, workers, {}, 1)",
             "RuntimeTimers::restore_bounded(types, saved.timed, clock, 1, {}, 1)"),
            ("tail->runtime->capture() != saved.timed.world()", "false"),
            ("world->alive(previous) ||", ""),
            ("world->find(original) != Handle{} ||", ""),
            ("runtime.clock().completed() != 51 ||", ""),
            ("|| tail->timers.take_due() != std::vector<TimerDelivery>{}", ""),
            ("const auto settled = tail->timers.capture(runtime);", "const auto settled = runtime.capture();"),
            ("settled->world() == expected &&", ""),
            ("TimerSnapshot{ 51, 100, 1, {} }", "TimerSnapshot{ 51, 100, 0, {} }"),
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("return serial && parallel;", "return serial || parallel;"),
        )


if __name__ == "__main__":
    unittest.main()
