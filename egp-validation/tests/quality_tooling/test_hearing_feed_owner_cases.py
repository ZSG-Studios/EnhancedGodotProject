"""Portable controls for the direct hearing-feed owner fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "hearing_feed_owner_cases.h"


class HearingFeedOwnerCasesTests(unittest.TestCase):
    def assert_controls(self, check, *mutations):
        source = FIXTURE.read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_equal_provider_values_cannot_consume_the_staged_pulse(self):
        def check(source):
            require_order(body(source, "inline bool providers()"), """
                World world;
                World other;
                FixedStep clock(10, 1);
                FixedStep twin(10, 1);
                const auto listener = world.create(1);
                const auto emitter = world.create(2, { 2, 0, 0 });
                const auto rows = world.snapshot();
                if (!other.restore(rows) || other.snapshot() != rows || other.epoch() == world.epoch()) {
                    return false;
                }
                auto source = bind_listener(world, clock);
                if (!source) { return false; }
                const auto feed = source->feed();
                const auto copy = feed;
                const HearingPulse pulse{ 1, 9, 2, emitter, 7 };
                if (!feed.stage(std::array{ pulse }) || copy.stage({})) { return false; }
                HearingFeedOwner owner(std::move(*source));
                if (source->feed().stage({}) || copy.stage({}) || !clock.advance(20) || !twin.advance(20) ||
                        clock.begin_tick() != 1 || twin.begin_tick() != 1 || source->tick(world, clock) ||
                        owner.tick(world, twin) || owner.tick(other, clock) || feed.completed() ||
                        !owner.tick(world, clock) || owner.tick(world, clock) || copy.completed() || feed.stage({}) ||
                        !clock.complete_tick(1) || copy.completed() != expected(listener, 1, pulse)) {
                    return false;
                }
            """)

        self.assert_controls(check,
                             ("FixedStep twin(10, 1);", "FixedStep twin(10, 2);"),
                             ("!twin.advance(20)", "!twin.advance(10)"),
                             ("other.snapshot() != rows || ", ""),
                             ("other.epoch() == world.epoch()", "false"),
                             ("!feed.stage(std::array{ pulse }) || copy.stage({})", "!feed.stage(std::array{ pulse })"),
                             ("|| source->tick(world, clock)", ""),
                             ("owner.tick(world, twin) || ", ""),
                             ("owner.tick(other, clock) || ", ""),
                             ("|| owner.tick(world, clock) || copy.completed()", "|| copy.completed()"),
                             ("copy.completed() != expected(listener, 1, pulse)", "false"))

    def test_active_tick_debt_drains_once_and_returns_acknowledged_empty_miss(self):
        def check(source):
            self.assertEqual(body(source, "inline std::vector<HearingObservation> expected("), compact("""
                return { { tick, 1, listener, pulse ? HearingStatus::Hit : HearingStatus::Miss,
                           pulse ? std::size_t{ 1 } : std::size_t{ 0 }, pulse } };
            """))
            self.assertTrue(body(source, "inline bool providers()").endswith(compact("""
                return clock.outstanding() == 1 && !clock.begin_tick() && clock.advance(0) && clock.begin_tick() == 2 &&
                       !feed.completed() && owner.tick(world, clock) && !copy.completed() && clock.complete_tick(2) &&
                       feed.completed() == expected(listener, 2) && !owner.tick(world, clock);
            """)))

        self.assert_controls(check,
                             ("clock.outstanding() == 1 && !clock.begin_tick() && clock.advance(0)", "clock.advance(10)"),
                             ("!copy.completed() && clock.complete_tick(2)", "clock.complete_tick(2)"),
                             ("feed.completed() == expected(listener, 2)", "feed.completed().has_value()"),
                             ("pulse ? std::size_t{ 1 } : std::size_t{ 0 }", "std::size_t{ 1 }"),
                             ("&& !owner.tick(world, clock);", ";"))

    def test_replacement_expires_old_feeds_but_preserves_incoming_empty_slot_and_owned_hit(self):
        def check(source):
            require_order(body(source, "inline bool replacement()"), """
                const auto retained = alias.completed();
                auto incoming = bind_listener(world, clock);
                if (retained != expected(listener, 1, first) || !incoming) { return false; }
                const auto next = incoming->feed();
                const HearingPulse second{ 2, 2, 2, emitter, 7 };
                if (!next.stage({}) || incoming->feed().stage(std::array{ second })) { return false; }
                *slot = std::move(*incoming);
                if (old.completed() || alias.completed() || old.stage(std::array{ second }) || alias.stage({}) ||
                        incoming->feed().stage({}) || next.stage(std::array{ second }) || slot->feed().completed() ||
                        !clock.advance(1) || clock.begin_tick() != 2 || incoming->tick(world, clock) ||
                        !slot->tick(world, clock) || next.completed() || !clock.complete_tick(2) ||
                        next.completed() != expected(listener, 2)) {
                    return false;
                }
                const auto surviving = slot->feed();
                slot.reset();
                return !next.completed() && !surviving.completed() && !next.stage({}) && !surviving.stage({}) &&
                       retained == expected(listener, 1, first);
            """)

        self.assert_controls(check,
                             ("retained != expected(listener, 1, first)", "false"),
                             ("!next.stage({}) || incoming->feed().stage(std::array{ second })", "!next.stage({})"),
                             ("*slot = std::move(*incoming);", "slot.reset(); slot = bind_listener(world, clock);"),
                             ("old.completed() || alias.completed() || old.stage(std::array{ second }) || alias.stage({})", "false"),
                             ("incoming->feed().stage({}) || next.stage(std::array{ second })", "false"),
                             ("|| incoming->tick(world, clock)", ""),
                             ("|| next.completed() ||", "||"),
                             ("slot.reset();", ""),
                             ("retained == expected(listener, 1, first)", "retained.has_value()"))

    def test_listener_reload_requires_explicit_rebind_for_same_visible_id(self):
        def check(source):
            require_order(source, '#include "cell_cases.h"', '#include "core/egp_world/hearing_feed.h"')
            require_order(body(source, "inline bool epoch_change()"),
                          "if (!reloaded_listener()) { return false; }", "World world;")
            require_order(body(source, "inline bool reloaded_listener()"), """
                const documents::Draft draft(fixture_scene(), west_root);
                CellLifecycle cells(world, draft);
                const auto west_ticket = cells.prepare(west);
                const auto east_ticket = cells.prepare(east);
                if (!west_ticket || !east_ticket || !cells.activate(west_ticket) || !cells.activate(east_ticket)) {
                    return false;
                }
                const auto original = world.find(west_root);
                const auto survivor = world.find(east_root);
                const auto emitter = world.find(east_child);
                const std::array listeners{
                    HearingListener{ west_root, original, 7, 3, 1 },
                    HearingListener{ east_root, survivor, 7, 3, 1 },
                };
                auto owner = HearingFeedOwner::bind(world, clock, listeners, 1);
                if (!owner) { return false; }
                const auto feed = owner->feed();
                const HearingPulse first{ 1, 1, east_child, emitter, 7 };
                if (!feed.stage(std::array{ first }) || !clock.advance(1) || clock.begin_tick() != 1 || !cells.deactivate(west)) {
                    return false;
                }
                const auto reload = cells.prepare(west);
                if (!reload || !cells.activate(reload)) { return false; }
                const auto current = world.find(west_root);
                if (!world.alive(current) || world.alive(original) || current.epoch != original.epoch ||
                        current.slot != original.slot || current.generation == original.generation ||
                        world.find(east_root) != survivor || world.find(east_child) != emitter ||
                        !owner->tick(world, clock) || feed.completed() || !clock.complete_tick(1)) {
                    return false;
                }
                const auto observed = [&](HearingPulse pulse) {
                    return std::vector<HearingObservation>{
                        { pulse.tick, west_root, original, HearingStatus::Lost, 0, std::nullopt },
                        { pulse.tick, east_root, survivor, HearingStatus::Hit, 1, pulse },
                    };
                };
                const auto retained = feed.completed();
                if (retained != observed(first) || HearingFeedOwner::bind(world, clock, listeners, 1)) {
                    return false;
                }
                const std::array fresh_listener{ HearingListener{ west_root, current, 7, 3, 1 } };
                auto fresh = HearingFeedOwner::bind(world, clock, fresh_listener, 1);
                const HearingPulse second{ 2, 1, east_child, emitter, 7 };
                return fresh && feed.stage(std::array{ second }) && fresh->feed().stage(std::array{ second }) &&
                       clock.advance(1) && clock.begin_tick() == 2 && owner->tick(world, clock) && fresh->tick(world, clock) &&
                       !feed.completed() && !fresh->feed().completed() && clock.complete_tick(2) &&
                       feed.completed() == observed(second) && retained == observed(first) &&
                       fresh->feed().completed() == std::vector<HearingObservation>{
                           { 2, west_root, current, HearingStatus::Hit, 1, second }
                       };
            """)

        self.assert_controls(check,
                             ("!reloaded_listener()", "false"),
                             ("!cells.deactivate(west)", "false"),
                             ("!cells.activate(reload)", "false"),
                             ("current.slot != original.slot || current.generation == original.generation", "false"),
                             ("world.find(east_child) != emitter", "false"),
                             ("HearingPulse first{ 1, 1, east_child, emitter, 7 }", "HearingPulse first{ 1, 1, east_root, survivor, 7 }"),
                             ("|| feed.completed() || !clock.complete_tick(1)", "|| !clock.complete_tick(1)"),
                             ("west_root, original, HearingStatus::Lost, 0, std::nullopt", "west_root, current, HearingStatus::Hit, 1, pulse"),
                             ("east_root, survivor, HearingStatus::Hit, 1, pulse", "east_root, survivor, HearingStatus::Miss, 0, std::nullopt"),
                             ("|| HearingFeedOwner::bind(world, clock, listeners, 1)", ""),
                             ("fresh_listener{ HearingListener{ west_root, current", "fresh_listener{ HearingListener{ west_root, original"),
                             ("fresh->feed().stage(std::array{ second })", "fresh->feed().stage({})"),
                             ("!feed.completed() && !fresh->feed().completed() && clock.complete_tick(2)", "clock.complete_tick(2)"),
                             ("feed.completed() == observed(second) && retained == observed(first)", "feed.completed() == observed(second)"),
                             ("west_root, current, HearingStatus::Hit, 1, second", "west_root, current, HearingStatus::Miss, 0, std::nullopt"))

    def test_same_world_address_at_new_epoch_requires_a_fresh_owner(self):
        def check(source):
            require_order(body(source, "inline bool epoch_change()"), """
                const auto stale = owner->feed();
                if (!clock.advance(1) || clock.begin_tick() != 1 || !owner->tick(world, clock) ||
                        !clock.complete_tick(1) || stale.completed() != expected(original, 1)) {
                    return false;
                }
                const auto rows = world.snapshot();
                if (!world.restore(rows) || world.snapshot() != rows || world.epoch() == original.epoch ||
                        stale.completed() || stale.stage({})) {
                    return false;
                }
                auto fresh = bind_listener(world, clock);
                return fresh && fresh->feed().stage({}) && clock.advance(1) && clock.begin_tick() == 2 &&
                       !owner->tick(world, clock) && fresh->tick(world, clock) && clock.complete_tick(2) &&
                       fresh->feed().completed() == expected(world.find(1), 2) && !stale.completed() && !stale.stage({});
            """)
            self.assertEqual(body(source, "inline bool run_hearing_feed_owner_cases()"), compact("""
                namespace cases = egp::native_world_test::hearing_feed_owner_cases;
                const bool providers = cases::providers();
                const bool replacement = cases::replacement();
                const bool epoch_change = cases::epoch_change();
                return providers && replacement && epoch_change;
            """))

        self.assert_controls(check,
                             ("!world.restore(rows) || world.snapshot() != rows", "!world.restore({})"),
                             ("world.epoch() == original.epoch ||", "false ||"),
                             ("stale.completed() || stale.stage({})", "false"),
                             ("!owner->tick(world, clock) && fresh->tick(world, clock)", "fresh->tick(world, clock)"),
                             ("expected(world.find(1), 2)", "expected(original, 2)"),
                             ("return providers && replacement && epoch_change;", "return providers && replacement;"))


if __name__ == "__main__":
    unittest.main()
