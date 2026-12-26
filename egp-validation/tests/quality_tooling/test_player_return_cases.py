"""Portable source controls for the two-barrier player return fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/player_return_cases.h"


class PlayerReturnCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = compact(FIXTURE.read_text(encoding="utf-8"))
        cls.trip = body(cls.fixture, "bool round_trip()")

    def reject_edits(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            before, after = compact(before), compact(after)
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_two_commits_on_distinct_epochs_without_clock_advance(self):
        def verify(source):
            require_order(
                source,
                "FixedStep clock(10, 1); LevelTransition levels(types, clock);",
                "const auto a = donor->ticket;",
                "if (!outbound || !at(*outbound, a, false, original) || outbound->bind_next(a, *from))",
                "const auto b = outbound->prepare(outward, arrival, { f::cell });",
                "if (!b || b == a || outbound->bind_next(b, *from) || outbound->resolve(b) || "
                "!f::unchanged(*donor, publisher, *from, levels) || !outbound->publish(b)",
                "!at(*outbound, b, true, interim[0])",
                "const auto c = back->prepare(reverse, departure, { f::cell });",
                "if (!c || c == a || c == b ||",
                "!still_away() || !back->publish(c) || !levels.world()",
                "at(*back, c, false, home)",
                "!clock.begun() && !clock.completed();",
            )
            self.assertIn(compact("world->epoch() == ticket && world->alive(expected)"), source)
            self.assertNotIn("clock.advance(", source)

        self.reject_edits(
            self.trip, verify,
            ("!at(*outbound, a, false, original) ||", ""),
            ("b == a ||", ""),
            ("c == a || c == b ||", "c == b ||"),
            ("!outbound->publish(b)", "!outbound->cancel(b)"),
            ("!back->publish(c) || !levels.world()", "!back->cancel(c) || !levels.world()"),
            ("world->epoch() == ticket &&", ""),
            ("const auto home = levels.world()->find(70);", "clock.advance(10); const auto home = levels.world()->find(70);"),
            ("!clock.begun() && !clock.completed();", "!clock.completed();"),
        )

    def test_role_identity_and_bidirectional_carried_remap(self):
        def verify(source):
            require_order(
                source,
                "const PersistentSelection outward{ { refs.root, *root }, "
                "{ { refs.left, *right }, { refs.right, *left } }, { f::marker.id } };",
                "const PersistentSelection reverse{ { *root, refs.root }, "
                "{ { *right, refs.left }, { *left, refs.right } }, { f::marker.id } };",
                "const auto key = away ? f::right(f::destination) : f::left(f::source); "
                "const StableId id = away ? 120 : 70;",
                "actor->handle == expected && actor->id == id && actor->player.key == 501 && actor->player.value == -37 && "
                "owner.record().key == 501 && owner.record().value == -37 && "
                "world->parent(expected) == world->find(away ? 140 : 40) && "
                "!(key < actor->role.key) && !(actor->role.key < key) && "
                'actor->role.identity == "traveller_actor" && actor->role.role == SceneNodeRole::behavior_player && '
                'actor->role.behavior_tree && actor->role.behavior_tree->value == (away ? "arrival" : "departure") && '
                'actor->task.value == (away ? "arrive_task" : "depart_task");',
                "const ComponentSnapshot carried{ "
                "{ f::marker, { { 120, StableId{ 212 } }, { 140, StableId{ 101 } }, "
                "{ 170, StableId{ 303 }, ComponentSwitch{ false } } } }, "
                "{ f::link, { { 140, StableId{ 170 } }, { 170, StableId{ 120 } } } }, };",
                "image->components != carried",
                "final_image->records == f::expected_rows(f::Layout::Donor) && "
                "final_image->components == f::expected_components(f::Payload::Carried)",
            )

        self.reject_edits(
            self.trip, verify,
            ("{ refs.left, *right }, { refs.right, *left }", "{ refs.left, *left }, { refs.right, *right }"),
            ("{ *right, refs.left }, { *left, refs.right }", "{ *right, refs.right }, { *left, refs.left }"),
            ("!(actor->role.key < key) &&", ""),
            ('away ? "arrive_task" : "depart_task"', '"depart_task"'),
            ("StableId{ 212 }", "StableId{ 202 }"),
            ("ComponentSwitch{ false }", "ComponentSwitch{ true }"),
            ("{ 170, StableId{ 120 } }", "{ 170, StableId{ 140 } }"),
            ("f::expected_components(f::Payload::Carried)", "f::expected_components(f::Payload::Seed)"),
        )

    def test_peer_cannot_publish_return_and_predecessor_outlives_borrowers(self):
        def verify(source):
            require_order(
                source,
                "auto outbound = PlayerTravel::bind({ 501, -37 }, publisher, *from, *to, levels, a, departure);",
                "!outbound->publish(b)",
                "auto back = outbound->bind_next(b, *from); auto peer = outbound->bind_next(b, *from);",
                "!at(*outbound, b, true, interim[0]) || !at(*back, b, true, interim[0]) || "
                "!at(*peer, b, true, interim[0]) || levels.capture() != image",
                "for (const auto handle : interim) { if (!levels.world()->alive(handle)) { return false; } }",
                "peer->prepare(reverse, departure, { f::cell }) || peer->publish(c) || peer->cancel(c) || "
                "!still_away() || !back->publish(c)",
                "!outbound->resolve(a) && !outbound->resolve(b) && !outbound->resolve(c) && "
                "!outbound->bind_next(b, *from) && !back->resolve(a) && !back->resolve(b) && "
                "!peer->resolve(b) && !peer->resolve(c) && !peer->prepare(reverse, departure, { f::cell }) && "
                "!peer->publish(c) && !peer->cancel(c) && !back->publish(c)",
                "at(*back, c, false, home)",
            )
            for decl in ("auto outbound =", "auto back =", "auto peer ="):
                prefix = source[:source.index(compact(decl))]
                self.assertEqual(prefix.count("{"), prefix.count("}"), decl)
            self.assertNotIn("outbound.reset()", source)
            self.assertNotIn("std::move(outbound)", source)

        self.reject_edits(
            self.trip, verify,
            ("auto peer = outbound->bind_next(b, *from);",
             "auto peer = outbound->bind_next(b, *from); outbound.reset();"),
            ("const auto still_away = [&]", "auto displaced = std::move(outbound); const auto still_away = [&]"),
            ("levels.capture() != image", "false"),
            ("peer->publish(c) || peer->cancel(c) ||", "peer->cancel(c) ||"),
            ("peer->prepare(reverse, departure, { f::cell }) || peer->publish(c)", "peer->publish(c)"),
            ("!peer->resolve(b) && !peer->resolve(c) &&", "!peer->resolve(c) &&"),
            ("!peer->publish(c) && !peer->cancel(c) &&", "!peer->cancel(c) &&"),
        )

    def test_all_old_handles_die_even_when_the_actor_id_is_reused(self):
        def verify(source):
            require_order(
                source,
                "const auto retired = [&](const std::array<Handle, 4> &handles) { "
                "for (const auto handle : handles) { if (levels.world()->alive(handle)) { return false; } } return true; };",
                "const auto original = levels.world()->find(70);",
                "outbound->bind_next(a, *from) || !retired(donor->handles)",
                "const std::array<Handle, 4> interim{ levels.world()->find(120), levels.world()->find(140), "
                "levels.world()->find(170), levels.world()->find(90) };",
                "const auto home = levels.world()->find(70);",
                "return home != original && home != interim[0] && retired(donor->handles) && retired(interim)",
            )

        self.reject_edits(
            self.trip, verify,
            ("if (levels.world()->alive(handle))", "if (levels.world()->alive(handles.front()))"),
            ("levels.world()->find(170), levels.world()->find(90)", "levels.world()->find(170), levels.world()->find(170)"),
            ("home != original &&", ""),
            ("retired(donor->handles) && retired(interim)", "retired(interim)"),
        )

    def test_wrapper_propagates_round_trip_failure(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_player_return_cases()"), compact("""
                if (!egp::native_world_test::player_return_cases::round_trip()) {
                    std::cerr << "native_world player return: barrier, actor or carried state mismatch\\n";
                    return false;
                }
                return true;
            """))

        self.reject_edits(self.fixture, verify, (
            "if (!egp::native_world_test::player_return_cases::round_trip())",
            "if (false)",
        ))
