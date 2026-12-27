"""Portable source controls for the character timer retirement fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


CASES = Path(__file__).resolve().parents[1] / "native_world/character_timer_cases.h"


class CharacterTimerCasesTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(CASES.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_two_second_capture_preserves_exact_timer_ids_and_order(self):
        def verify(source):
            require_order(source,
                          "TimerEvent player_due{ 1, 1, 2, 1, 71 };",
                          "TimerEvent character_target{ 2, 1, 3, 1, 72 };",
                          "TimerEvent character_owner{ 3, 3, 2, 1, 73 };",
                          "TimerEvent companion{ 4, 1, 2, 1, 74 };",
                          "TimerEvent early{ 5, 1, 3, 1, 75 };")
            require_order(body(source, "std::optional<Saved> two_seconds("), """
                World world;
                FixedStep clock(100, 1);
                TimerQueue queue(world, clock);
                if (!timer_cases::bindings(world) || queue.schedule(1, 2, 1, 71, 50) != 1 ||
                    queue.schedule(1, 3, 1, 72, 50) != 2 || queue.schedule(3, 2, 1, 73, 50) != 3 ||
                    queue.schedule(1, 2, 1, 74, 50) != 4 || queue.schedule(1, 3, 1, 75, 21) != 5 ||
                    !silent_ticks(clock, queue, 1, 20)) { return std::nullopt; }
                const auto image = queue.capture();
                if (!image || *image != TimerSnapshot{ 20, 100, 5, {
                    { early, 100 }, { player_due, 3000 }, { character_target, 3000 },
                    { character_owner, 3000 }, { companion, 3000 } } }) { return std::nullopt; }
                old_player = world.find(2);
                old_character = world.find(3);
                return Saved{ world.snapshot(), world.retired_ids(), *image };
            """)

        self.check(verify,
                   ("character_owner{ 3, 3, 2, 1, 73 }", "character_owner{ 3, 1, 2, 1, 73 }"),
                   ("queue.schedule(1, 3, 1, 75, 21) != 5", "queue.schedule(1, 3, 1, 75, 21) != 4"),
                   ("!silent_ticks(clock, queue, 1, 20)", "!silent_ticks(clock, queue, 1, 19)"),
                   ("TimerSnapshot{ 20, 100, 5,", "TimerSnapshot{ 20, 100, 4,"),
                   ("{ early, 100 }, { player_due, 3000 }", "{ player_due, 3000 }, { early, 100 }"),
                   ("{ character_target, 3000 }, { character_owner, 3000 }",
                    "{ character_owner, 3000 }, { character_target, 3000 }"),
                   ("return Saved{ world.snapshot(), world.retired_ids(), *image };",
                    "return Saved{ world.snapshot(), {}, *image };"))

    def test_slot_reuse_still_retires_both_timer_bindings(self):
        def verify(source):
            require_order(body(source, "std::optional<Saved> five_seconds("), """
                auto clock = FixedStep::from_completed(100, 1, 20);
                if (!clock || !world.restore_checkpoint(saved.rows, saved.retired) ||
                    world.epoch() == old_player.epoch || world.alive(old_player) || world.alive(old_character)) {
                    return std::nullopt;
                }
                const auto player = world.find(2);
                const auto character = world.find(3);
                auto queue = TimerQueue::restore(world, *clock, saved.timers);
                if (!queue || !world.alive(player) || !world.alive(character) || queue->capture() != saved.timers ||
                    queue->poll() != Events{} || !timer_cases::complete(*clock, 100, 21, 1)) { return std::nullopt; }
                const auto observed_tick = clock->completed();
                const auto observed = queue->poll();
                if (observed != Events{ early } || !world.destroy(character)) { return std::nullopt; }
                const auto replacement = world.create(4);
                if (replacement.epoch != character.epoch || replacement.slot != character.slot ||
                    replacement.generation == character.generation || world.id(replacement) != 4 ||
                    world.alive(character) || world.find(3) != Handle{} || world.find(2) != player ||
                    world.retired_ids() != std::vector<StableId>{ 3 } || queue->poll() != Events{} ||
                    queue->cancel(2) || queue->cancel(3) ||
                    queue->capture() != TimerSnapshot{ 21, 100, 5, { { player_due, 2900 }, { companion, 2900 } } }) {
                    return std::nullopt;
                }
            """)

        self.check(verify,
                   ("world.alive(old_player) || world.alive(old_character)", "world.alive(old_player)"),
                   ("observed != Events{ early } || !world.destroy(character)", "observed != Events{ early }"),
                   ("const auto replacement = world.create(4);", "const auto replacement = world.create(3);"),
                   ("replacement.slot != character.slot || ", ""),
                   ("replacement.generation == character.generation || ", ""),
                   ("world.alive(character) || world.find(3) != Handle{} || ", ""),
                   ("world.retired_ids() != std::vector<StableId>{ 3 } || queue->poll() != Events{}",
                    "world.retired_ids() != std::vector<StableId>{ 3 }"),
                   ("queue->cancel(2) || queue->cancel(3) || ", "queue->cancel(3) || "),
                   ("queue->cancel(2) || queue->cancel(3) || ", "queue->cancel(2) || "),
                   ("{ player_due, 2900 }, { companion, 2900 }",
                    "{ player_due, 2900 }, { character_target, 2900 }, { companion, 2900 }"))

    def test_4999_is_silent_and_5000_delivers_only_the_surviving_pair(self):
        def verify(source):
            self.assertEqual(body(source, "bool silent_ticks("), compact("""
                for (Count tick = first; tick <= last; ++tick) {
                    if (!timer_cases::complete(clock, 100, tick, 1) || queue.poll() != Events{}) { return false; }
                }
                return true;
            """))
            require_order(body(source, "std::optional<Saved> five_seconds("), """
                if (!silent_ticks(*clock, *queue, 22, 49) || !clock->advance(99) || clock->begin_tick() != 0 ||
                    clock->completed() != 49 || clock->remainder() != 99 || queue->poll() != Events{} ||
                    !timer_cases::complete(*clock, 1, 50, 1) || queue->poll() != Events{ player_due, companion } ||
                    queue->poll() != Events{} || observed_tick != 21 || observed != Events{ early } ||
                    world.find(2) != player || world.find(4) != replacement) { return std::nullopt; }
                const auto settled = queue->capture();
                if (!settled || *settled != TimerSnapshot{ 50, 100, 5, {} }) { return std::nullopt; }
                return Saved{ world.snapshot(), world.retired_ids(), *settled };
            """)

        self.check(verify,
                   ("tick <= last", "tick < last"),
                   ("|| queue.poll() != Events{}", ""),
                   ("clock->advance(99)", "clock->advance(100)"),
                   ("clock->remainder() != 99 || queue->poll() != Events{}", "clock->remainder() != 99"),
                   ("timer_cases::complete(*clock, 1, 50, 1)", "timer_cases::complete(*clock, 2, 50, 1)"),
                   ("Events{ player_due, companion }", "Events{ companion, player_due }"),
                   ("Events{ player_due, companion }", "Events{ player_due, character_owner }"),
                   ("queue->poll() != Events{} || observed_tick != 21", "observed_tick != 21"),
                   ("observed_tick != 21 || observed != Events{ early }", "observed_tick != 21"),
                   ("TimerSnapshot{ 50, 100, 5, {} }", "TimerSnapshot{ 50, 100, 4, {} }"))

    def test_settled_reopen_preserves_reservation_and_next_id(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_character_timer_cases()"), compact(
                "return egp::native_world_test::character_timer_cases::run();"))
            require_order(body(source, "bool run()"), """
                Handle old_player, old_character;
                const auto saved = two_seconds(old_player, old_character);
                if (!saved) { return false; }
                const auto settled = five_seconds(*saved, old_player, old_character);
                World world;
                auto clock = FixedStep::from_completed(100, 1, 50);
                if (!settled || !clock || !world.restore_checkpoint(settled->rows, settled->retired) ||
                    world.retired_ids() != std::vector<StableId>{ 3 } || world.create(3) != Handle{} ||
                    !world.alive(world.find(4))) { return false; }
                auto queue = TimerQueue::restore(world, *clock, settled->timers);
                return queue && queue->capture() == settled->timers && queue->poll() == Events{} &&
                    silent_ticks(*clock, *queue, 51, 51) && queue->schedule(1, 2, 1, 76, 1) == 6;
            """)

        self.check(verify,
                   ("FixedStep::from_completed(100, 1, 50)", "FixedStep::from_completed(100, 1, 20)"),
                   ("world.restore_checkpoint(settled->rows, settled->retired)",
                    "world.restore_checkpoint(saved->rows, saved->retired)"),
                   ("world.create(3) != Handle{} || ", ""),
                   ("!world.alive(world.find(4))", "false"),
                   ("TimerQueue::restore(world, *clock, settled->timers)",
                    "TimerQueue::restore(world, *clock, saved->timers)"),
                   ("silent_ticks(*clock, *queue, 51, 51) && ", ""),
                   ("queue->schedule(1, 2, 1, 76, 1) == 6", "queue->schedule(1, 2, 1, 76, 1) == 1"))


if __name__ == "__main__":
    unittest.main()
