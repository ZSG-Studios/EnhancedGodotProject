"""Portable source controls for the four-map retained publisher fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/player_chain_cases.h"


class PlayerChainCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))
        cls.chain = body(cls.source, "inline bool retained_publisher_chain()")

    def check_fragments(self, source, fragments, mutations):
        require_order(source, *fragments)
        for before, after in mutations:
            needle, replacement = compact(before), compact(after)
            with self.subTest(mutation=before):
                self.assertEqual(source.count(needle), 1)
                self.assertNotEqual(needle, replacement)
                with self.assertRaises(AssertionError):
                    require_order(source.replace(needle, replacement, 1), *fragments)

    def test_four_maps_and_crossed_reference_mapping(self):
        self.check_fragments(body(self.source, "inline std::unique_ptr<History> next_level("), (
            "const Instance host = last ? Instance{ 10 } : Instance{ 9 };",
            "scene.entry.doc = last ? Doc{ 105 } : Doc{ 104 };",
            'const SceneTreeId tree{ last ? "delta" : "charlie" };',
            'const SceneSequenceId task{ last ? "delta_task" : "charlie_task" };',
            'last ? f::right(host) : f::left(host), "traveller_actor", SceneNodeRole::behavior_player, tree',
            "{ { f::root(host), last ? 140 : 40 }, { f::left(host), last ? 170 : 70 }, "
            "{ f::right(host), last ? 120 : 20 }, { f::excluded(host), 90 } }",
        ), (
            ("Doc{ 105 } : Doc{ 104 }", "Doc{ 104 } : Doc{ 104 }"),
            ("last ? f::right(host) : f::left(host)", "f::left(host)"),
            ("last ? 120 : 20", "last ? 20 : 120"),
        ))
        self.check_fragments(body(self.source, "inline std::optional<PersistentSelection> crossing("), (
            "return capture_authoring_reference(draft, key(draft.scene().instance));",
            "return PersistentSelection{ { *root, *parent }, { { *left, *second }, { *right, *first } }, { f::marker.id } };",
        ), (
            ("{ { *left, *second }, { *right, *first } }", "{ { *left, *first }, { *right, *second } }"),
        ))
        self.check_fragments(self.chain, (
            "auto a = player_travel_cases::role_history(false); auto b = player_travel_cases::role_history(true); "
            "auto c = next_level(false); auto d = next_level(true);",
            "const auto ab = crossing(*a, *b), bc = crossing(*b, *c), cd = crossing(*c, *d);",
        ), (
            ("cd = crossing(*c, *d)", "cd = crossing(*a, *d)"),
        ))

    def test_released_predecessors_and_abandoned_ticket_at_real_barrier(self):
        self.check_fragments(self.chain, (
            "auto first = PlayerTravel::bind(input, *publisher, *a, *b, levels, donor->ticket, role(*a)); input = {};",
            "if (!tb || tb == donor->ticket || !first->publish(tb) || !levels.world() || "
            "!retired(*levels.world(), donor->handles) || first->bind_next(donor->ticket, *c))",
            "auto abandoned = first->bind_next(tb, *c); auto peer = first->bind_next(tb, *c);",
            "first.reset(); publisher.reset(); a.reset(); const auto on_b =",
            "if (!on_b(*abandoned) || !on_b(*peer))",
            "const auto dropped = abandoned->prepare(*bc, role(*c), { f::cell });",
            "if (!dropped || peer->prepare(*bc, role(*c), { f::cell }) || peer->publish(dropped) || "
            "peer->cancel(dropped) || !on_b(*peer))",
            "abandoned.reset(); if (levels.publish(dropped) || levels.cancel(dropped) || "
            "peer->resolve(dropped) || !on_b(*peer))",
            "const auto tc = peer->prepare(*bc, role(*c), { f::cell });",
            "if (!tc || tc == tb || tc == donor->ticket || tc == dropped || peer->publish(dropped) || "
            "peer->cancel(dropped) || !on_b(*peer) || !peer->publish(tc) || !levels.world() || "
            "peer->resolve(tb) || !retired(*levels.world(), hb) || !retired(*levels.world(), donor->handles) || peer->bind_next(tb, *d))",
            "auto last = peer->bind_next(tc, *d); if (!last) { return false; } peer.reset(); b.reset();",
        ), (
            ("input = {};", ""),
            ("first.reset(); publisher.reset(); a.reset();", "publisher.reset(); first.reset(); a.reset();"),
            ("publisher.reset();", ""),
            ("a.reset();", ""),
            ("!on_b(*abandoned) || !on_b(*peer)", "!on_b(*peer)"),
            ("!dropped || peer->prepare(*bc, role(*c), { f::cell }) ||", "!dropped ||"),
            ("peer->publish(dropped) || peer->cancel(dropped) || !on_b(*peer))", "!on_b(*peer))"),
            ("abandoned.reset();", ""),
            ("levels.publish(dropped) || levels.cancel(dropped) ||", ""),
            ("peer->resolve(dropped) ||", ""),
            ("tc == dropped ||", ""),
            ("peer->bind_next(tb, *d)", "false"),
            ("peer.reset(); b.reset();", "peer.reset();"),
        ))

    def test_destination_revision_drift_refuses_and_requires_fresh_retry(self):
        self.check_fragments(self.chain, (
            'return current(levels, *last, tc, Instance{ 9 }, hc, "charlie", "charlie_task");',
            "auto copy = last->record(); copy.value = 0; if (!on_c() || copy.value == last->record().value)",
            "const auto stale = last->prepare(*cd, role(*d), { f::cell });",
            "const auto revision = d->revision(); const auto pin = d->current().scene().entry;",
            'if (!stale || !d->commit(revision, { Rename{ pin, Object{ 1 }, "Changed" } }) || '
            "!d->undo(d->revision()) || d->revision() != revision + 2 || last->publish(stale) || "
            "last->cancel(stale) || last->resolve(stale) || !on_c())",
            "const auto td = last->prepare(*cd, role(*d), { f::cell });",
            "if (!td || td == stale || last->publish(stale) || last->cancel(stale) || !on_c() || "
            "!last->publish(td) || !levels.world())",
        ), (
            ("copy.value == last->record().value", "false"),
            ("!d->undo(d->revision()) ||", ""),
            ("d->revision() != revision + 2 ||", ""),
            ("last->cancel(stale) || last->resolve(stale) ||", "last->cancel(stale) ||"),
            ("td == stale ||", ""),
            ("!last->publish(td) ||", ""),
        ))

    def test_final_mapping_and_old_handles_and_tickets_remain_invalid(self):
        self.check_fragments(body(self.source, "inline bool current("), (
            "levels.instance() != host || world->epoch() != ticket ||",
            "handles(*world, right) != expected || actor->handle != expected[0] || "
            "actor->id != (right ? 120u : 70u) || world->parent(actor->handle) != expected[1] ||",
            "owner.record().key != 501 || owner.record().value != -37 || "
            "actor->player.key != 501 || actor->player.value != -37 ||",
            'actor->role.key < key || key < actor->role.key || actor->role.identity != "traveller_actor" ||',
            "actor->role.behavior_tree->value != tree || actor->task.value != task",
            "{ 170, StableId{ 303 }, ComponentSwitch{ false } }",
            "{ f::link, { { 140, StableId{ 170 } }, { 170, StableId{ 120 } } } }",
            "return image && image->components == (right ? remapped : f::expected_components(f::Payload::Carried)) && "
            "image->retired_ids.empty() && !image->tags;",
        ), (
            ("world->parent(actor->handle) != expected[1]", "false"),
            ("actor->player.value != -37", "false"),
            ("actor->task.value != task", "false"),
            ("ComponentSwitch{ false }", "ComponentSwitch{ true }"),
            ("{ 170, StableId{ 120 } }", "{ 170, StableId{ 70 } }"),
        ))
        self.check_fragments(self.chain, (
            "for (const auto old : { donor->ticket, tb, dropped, tc, stale }) { "
            "if (old == td || last->resolve(old) || last->publish(old) || last->cancel(old))",
            "if (!retired(*levels.world(), donor->handles) || !retired(*levels.world(), hb) || "
            "!retired(*levels.world(), hc) || clock.begun() || clock.completed() || "
            '!current(levels, *last, td, Instance{ 10 }, hd, "delta", "delta_task"))',
            'return d->commit(d->revision(), { Rename{ pin, Object{ 1 }, "After arrival" } }) && '
            "!last->bind_next(td, *c) && !last->resolve(td) && levels.world()->epoch() == td && "
            "handles(*levels.world(), true) == hd;",
        ), (
            ("donor->ticket, tb, dropped, tc, stale", "donor->ticket, tb, tc, stale"),
            ("!retired(*levels.world(), hc) ||", ""),
            ('"delta", "delta_task"', '"charlie", "charlie_task"'),
            ("!last->bind_next(td, *c) &&", ""),
            ("handles(*levels.world(), true) == hd;", "true;"),
        ))

    def test_wrapper_reports_failure(self):
        signature = "inline bool run_player_chain_cases()"
        self.assertEqual(self.source.count(compact(signature)), 1)
        self.assertNotIn(compact(signature), body(self.source, "namespace egp::native_world_test::player_chain_cases"))
        self.check_fragments(body(self.source, signature), (
            "if (!egp::native_world_test::player_chain_cases::retained_publisher_chain()) {",
            "return false; } return true;",
        ), (
            ("!egp::native_world_test::player_chain_cases::retained_publisher_chain()", "false"),
            ("return false;", "return true;"),
        ))


if __name__ == "__main__":
    unittest.main()
