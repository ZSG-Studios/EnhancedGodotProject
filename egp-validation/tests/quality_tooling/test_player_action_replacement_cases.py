"""Source controls for a retained action receipt across an A–B–A replacement."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/player_action_replacement_cases.h"


class PlayerActionReplacementCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = compact(FIXTURE.read_text(encoding="utf-8"))
        cls.exercise = body(cls.fixture, "bool exercise(bool replace)")

    def reject_edits(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            before, after = compact(before), compact(after)
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_cancelled_and_failed_publications_preserve_the_donor_request(self):
        def verify(source):
            require_order(
                source, "const auto old = actions.queue_enabled(issuer, a, f::marker.id, false);",
                "if (!issuer || !old || !clock.advance(10)) { return false; }",
                "return calls == 0 && clock.begun() == 0 && clock.completed() == 0 && clock.outstanding() == 1;",
                "const auto cancelled = issuer->prepare(out, arrival, { f::cell });",
                "if (!cancelled || actions.run(issuer, *old, clock, scheduler, jobs) != Result::Blocked || "
                "!issuer->cancel(cancelled) || !untouched() || !f::unchanged(*donor, publisher, *home, levels)) "
                "{ return false; }",
                "const auto stale = issuer->prepare(out, arrival, { f::cell });",
                "const auto revision = away->revision(); const auto pin = away->current().scene().entry;",
                'if (!stale || stale == cancelled || !away->commit(revision, { Rename{ pin, Object{ 1 }, "Probe" } }) || '
                "!away->undo(away->revision()) || away->revision() != revision + 2 || issuer->publish(stale) || "
                "issuer->cancel(stale) || !untouched() || !f::unchanged(*donor, publisher, *home, levels) || "
                "actions.queue_enabled(issuer, a, f::marker.id, true)) { return false; }",
            )
            self.assertEqual(body(source, "if (!replace)"), compact("""
                return actions.run(issuer, *old, clock, scheduler, jobs) == Result::Changed &&
                       actions.run(issuer, *old, clock, scheduler, jobs) == Result::Stale &&
                       delivered(donor->checkpoint);
            """))

        self.reject_edits(
            self.exercise, verify,
            ("!issuer->cancel(cancelled) ||", ""),
            ("!= Result::Blocked", "!= Result::Stale"),
            ("!away->undo(away->revision()) ||", ""),
            ("away->revision() != revision + 2", "away->revision() != revision"),
            ("|| issuer->publish(stale)", "|| false"),
            ("actions.queue_enabled(issuer, a, f::marker.id, true)", "false"),
            ("== Result::Changed &&\n actions.run(issuer, *old", "== Result::Stale && actions.run(issuer, *old"),
            ("delivered(donor->checkpoint);", "true;"),
        )

    def test_away_uses_the_same_roles_and_stable_id_in_a_different_host(self):
        def verify(source):
            require_order(
                source, "const auto base = f::make_history(f::Layout::Destination);",
                "auto scene = base->current().scene(); scene.roles = roles;",
                "for (auto &node : scene.roles->nodes) { node.key.scene = scene.instance; }",
                "const auto host = scene.instance;",
                "{ { f::root(host), 40 }, { f::left(host), 70 }, { f::right(host), 20 }, { f::excluded(host), 90 } }",
            )

        self.reject_edits(
            body(self.fixture, "std::unique_ptr<History> away_level("), verify,
            ("f::Layout::Destination", "f::Layout::Donor"),
            ("node.key.scene = scene.instance;", ""),
            ("{ f::left(host), 70 }", "{ f::left(host), 120 }"),
        )

    def test_successful_replacement_reuses_the_role_and_id_but_not_handles(self):
        def verify(source):
            require_order(
                source, "auto away = away_level(*home->current().scene().roles);",
                "const auto b = issuer->prepare(out, arrival, { f::cell });",
                "if (!b || b == a || !issuer->publish(b)) { return false; }",
                "const auto middle = issuer->resolve(b);",
                "middle->id != 70 || middle->role.identity != departure.identity || "
                "middle->role.role != departure.role || middle->role.behavior_tree != departure.behavior_tree || "
                'middle->task.value != "depart_task" || middle->player.key != 501 || middle->player.value != -37 || '
                "middle->handle != levels.world()->find(70) || levels.world()->alive(donor->handles[1])",
                "const auto c = back->prepare(reverse, departure, { f::cell });",
                "if (!c || c == a || c == b || !back->publish(c)) { return false; }",
                "const auto actor = back->resolve(c);",
                "actor->id != 70 || actor->handle != world->find(70) || actor->handle.epoch != c || "
                "actor->player.key != 501 || actor->player.value != -37 || actor->role.key < departure.key || "
                "departure.key < actor->role.key || actor->role.identity != departure.identity || "
                "actor->role.role != departure.role || actor->role.behavior_tree != departure.behavior_tree || "
                'actor->task.value != "depart_task" || world->alive(donor->handles[1]) || world->alive(middle->handle)',
            )

        self.reject_edits(
            self.exercise, verify,
            ("middle->id != 70", "middle->id != 120"),
            ("middle->role.behavior_tree != departure.behavior_tree ||", ""),
            ("!back->publish(c)", "!back->cancel(c)"),
            ("c == a || c == b ||", "c == b ||"),
            ("actor->handle.epoch != c ||", ""),
            ("departure.key < actor->role.key ||", ""),
            ("world->alive(donor->handles[1]) || world->alive(middle->handle)", "world->alive(middle->handle)"),
            ("|| world->alive(middle->handle)", ""),
        )

    def test_same_live_issuer_cannot_dispatch_its_original_receipt(self):
        def verify(source):
            require_order(
                source, "const auto old = actions.queue_enabled(issuer, a, f::marker.id, false);",
                "return calls == 0 && clock.begun() == 0 && clock.completed() == 0 && clock.outstanding() == 1;",
                "const WorldCheckpoint expected{ 0, donor->checkpoint.records, "
                "f::expected_components(f::Payload::Carried) };",
                "if (actions.run(issuer, *old, clock, scheduler, jobs) != Result::Stale || "
                "actions.run(back, *old, clock, scheduler, jobs) != Result::Stale || !untouched() || "
                "levels.capture() != expected) { return false; }",
                "const auto fresh = actions.queue_enabled(back, c, f::marker.id, false);",
            )
            window = source[source.index(compact("const auto b = issuer->prepare")):
                            source.index(compact("const auto fresh = actions.queue_enabled"))]
            self.assertEqual(window.count("actions.run("), 2)
            for bypass in ("clock.advance(", "actions.queue_enabled(", "issuer.reset(", "std::move(issuer)"):
                self.assertNotIn(bypass, window)

        self.reject_edits(
            self.exercise, verify,
            ("actions.run(issuer, *old, clock, scheduler, jobs) != Result::Stale ||", ""),
            ("if (actions.run(issuer, *old", "if (actions.run(back, *old"),
            ("!= Result::Stale || !untouched() || levels.capture() != expected", "!= Result::Stale"),
            ("const auto actor = back->resolve(c);",
             "actions.queue_enabled(back, c, f::marker.id, false); const auto actor = back->resolve(c);"),
            ("const auto actor = back->resolve(c);", "issuer.reset(); const auto actor = back->resolve(c);"),
            ("const auto actor = back->resolve(c);", "clock.advance(10); const auto actor = back->resolve(c);"),
        )

    def test_fresh_action_delivers_once_and_both_branches_are_required(self):
        def fresh_delivery(source):
            self.assertEqual(source.count("return"), 17)
            self.assertEqual(source.count(compact("return false;")), 12)
            require_order(
                source,
                "++calls; return rows == donor->checkpoint.records ? Commands{} : Commands{ Destroy{ 999 } };",
                "expected.tick = 1; auto &marker = expected.components.front().rows.at(2); "
                "if (marker.owner != 70) { return false; } marker.activation = ComponentSwitch{ false }; "
                "return calls == 1 && clock.completed() == 1 && !clock.outstanding() && levels.capture() == expected;",
            )
            self.assertTrue(source.endswith(compact("""
                return fresh && actions.run(back, *fresh, clock, scheduler, jobs) == Result::Changed &&
                    actions.run(back, *fresh, clock, scheduler, jobs) == Result::Stale && delivered(expected);
            """)))

        self.reject_edits(
            self.exercise, fresh_delivery,
            ("rows == donor->checkpoint.records ? Commands{} : Commands{ Destroy{ 999 } }", "Commands{}"),
            ("marker.owner != 70", "marker.owner != 20"),
            ("return calls == 1 && clock.completed() == 1", "return clock.completed() == 1"),
            ("actions.run(back, *fresh, clock, scheduler, jobs) == Result::Stale &&", ""),
            ("delivered(expected);", "true;"),
            ("const auto fresh = actions.queue_enabled", "return true; const auto fresh = actions.queue_enabled"),
            ("levels.capture() != expected) { return false; }",
             "levels.capture() != expected) { return true; }"),
        )

        def wrapper(source):
            self.assertEqual(body(source, "bool run_player_action_replacement_cases()"), compact("""
                const bool preserved = egp::native_world_test::player_action_replacement_cases::exercise(false);
                const bool replaced = egp::native_world_test::player_action_replacement_cases::exercise(true);
                return preserved && replaced;
            """))

        self.reject_edits(
            self.fixture, wrapper,
            ("::exercise(true);", "::exercise(false);"),
            ("return preserved && replaced;", "return preserved;"),
            ("return preserved && replaced;", "return replaced;"),
        )
