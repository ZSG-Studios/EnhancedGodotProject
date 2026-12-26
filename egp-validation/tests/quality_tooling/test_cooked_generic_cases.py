"""Portable mutation controls for the generic/cooked peer fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "cooked_generic_cases.h"
EXERCISE = "inline bool exercise(bool physics)"


class CookedGenericCasesTests(unittest.TestCase):
    def assert_mutations(self, check, *mutations):
        source = FIXTURE.read_text(encoding="utf-8")
        check(compact(source))
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                self.assertEqual(source.count(old), 1)
                changed = compact(source.replace(old, new, 1))
                self.assertNotEqual(changed, compact(source))
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_both_modes_use_actual_world_observer_only_when_requested(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_cooked_generic_cases()"), compact("""
                const bool plain = egp::native_world_test::cooked_generic_cases::exercise(false);
                const bool physics = egp::native_world_test::cooked_generic_cases::exercise(true);
                return plain && physics;
            """))
            require_order(body(source, "class Observer final : public PhysicsParticipant"), """
                ~Observer() override { ++trace.releases; }
                bool bind(const World &world, const FixedStep &clock) override {
                    bound = &world;
                    return !clock.completed() && world.snapshot() == expected;
                }
                bool commit(World &world, FixedStep::Count tick) override {
                    ++trace.commits;
                    return bound == &world && tick == 1 && world.snapshot() == expected;
                }
            """)
            require_order(body(source, EXERCISE), """
                const PhysicsFactory make = [&](const World &) {
                    ++trace.factories;
                    return std::make_unique<Observer>(trace, expected);
                };
            """, """
                return physics ? generic.start_with_physics(draft, roles::game, std::move(config), make) :
                                 generic.start(draft, roles::game, std::move(config));
            """, "const int attached = physics ? 1 : 0;")

        self.assert_mutations(
            check,
            ("::exercise(false)", "::exercise(true)"),
            ("return plain && physics;", "return plain || physics;"),
            ("++trace.releases;", ""),
            ("bound = &world;", ""),
            ("!clock.completed() && world.snapshot() == expected", "!clock.completed()"),
            ("++trace.commits;", ""),
            ("bound == &world && tick == 1", "tick == 1"),
            ("tick == 1 && world.snapshot() == expected", "tick == 2"),
            ("std::make_unique<Observer>(trace, expected)", "nullptr"),
            ("generic.start(draft, roles::game, std::move(config));",
             "generic.start_with_physics(draft, roles::game, std::move(config), make);"),
            ("const int attached = physics ? 1 : 0;", "const int attached = 1;"),
        )

    def test_prefill_and_cross_mode_refusals_precede_source_destruction(self):
        def check(source):
            require_order(body(source, EXERCISE), """
                Standalone generic;
                Standalone peer;
                {
                    const auto record = roles::author();
                    if (!record) { return false; }
                    const auto history = roles::reopen(*record);
                    const auto product = launch::cook_v2_fixture();
                    if (!history || !product || !roles::roles_match(history->current().scene(), {}) ||
                        history->current().activation_snapshot() != expected) { return false; }
                    const auto &draft = history->current();
            """, """
                    if (start(launch::prefilled_config()) || !launch::closed(generic) || trace.factories ||
                        !start(launch::config_for(1)) || !peer.start_cooked(*product, std::move(config)) ||
                        generic.start_cooked(*product, launch::config_for(1)) ||
                        peer.start_with_physics(draft, roles::game, launch::config_for(1), make)) {
                        return false;
                    }
                }
                const auto own = launch::initial_members(generic);
                const auto other = launch::initial_members(peer);
            """)

        self.assert_mutations(
            check,
            ("start(launch::prefilled_config()) ||", ""),
            ("!launch::closed(generic) || trace.factories", "trace.factories"),
            ("|| trace.factories ||", "||"),
            ("!start(launch::config_for(1)) ||", ""),
            ("generic.start_cooked(*product, launch::config_for(1)) ||", ""),
            ("peer.start_with_physics(draft, roles::game, launch::config_for(1), make)", "false"),
            ("Standalone peer;\n\t{", "Standalone peer;"),
            ("!roles::roles_match(history->current().scene(), {}) ||", ""),
        )

    def test_peer_deletion_preserves_generic_handles_and_cooked_launch_rows(self):
        def check(source):
            require_order(body(source, EXERCISE),
                          "return Commands{ Destroy{ launch::actor_id } };", """
                const auto intact = [&] {
                    const World *world = generic.world();
                    return own && other && generic.running() && world && world->snapshot() == expected &&
                        world->find(launch::actor_id) == own->actor && world->find(launch::root_id) == own->root &&
                        world->alive(own->actor) && world->alive(own->root) && !world->alive(other->actor) &&
                        !world->alive(other->root) && !generic.cooked_scene() && !generic.role(launch::actor_id) &&
                        !generic.role(launch::root_id) && trace.factories == attached && !trace.releases;
                };
                if (!intact() || !launch::distinct_sessions(generic, *own, peer, *other) || !launch::roles_visible(peer) ||
                    !peer.advance(10) || !peer.world() || peer.world()->alive(other->actor) ||
                    !peer.world()->alive(other->root) || peer.role(launch::actor_id) || !peer.role(launch::root_id) ||
                    !peer.cooked_scene() || peer.cooked_scene()->scene != expected || !intact() || trace.commits) {
                    return false;
                }
            """)

        self.assert_mutations(
            check,
            ("Destroy{ launch::actor_id }", "Destroy{ launch::root_id }"),
            ("world->find(launch::actor_id) == own->actor &&", ""),
            ("world->alive(own->root) &&", ""),
            ("!world->alive(other->actor) &&", ""),
            ("!generic.cooked_scene() &&", ""),
            ("!generic.role(launch::actor_id) &&", ""),
            ("!launch::distinct_sessions(generic, *own, peer, *other) ||", ""),
            ("!launch::roles_visible(peer) ||", ""),
            ("peer.world()->alive(other->actor) ||", ""),
            ("peer.role(launch::actor_id) ||", ""),
            ("peer.cooked_scene()->scene != expected ||", ""),
            ("!= expected || !intact() || trace.commits", "!= expected || trace.commits"),
        )

    def test_peer_stops_before_generic_tick_and_shutdown_releases_once(self):
        def check(source):
            require_order(body(source, EXERCISE), """
                peer.stop();
                if (!launch::closed(peer) || !intact() || !generic.advance(10) || !intact() || trace.commits != attached) {
                    return false;
                }
                const auto outcome = generic.outcome();
                generic.stop();
                return outcome && outcome->completed == 1 && launch::closed(generic) && trace.releases == attached;
            """)

        self.assert_mutations(
            check,
            ("peer.stop();", ""),
            ("!launch::closed(peer) ||", ""),
            ("!generic.advance(10) || !intact()", "!generic.advance(10)"),
            ("trace.commits != attached", "false"),
            ("generic.stop();", ""),
            ("launch::closed(generic) &&", ""),
            ("trace.releases == attached", "trace.releases <= attached"),
        )


if __name__ == "__main__":
    unittest.main()
