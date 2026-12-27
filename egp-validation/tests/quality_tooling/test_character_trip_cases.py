"""Source controls for the authored Character trip fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "character_trip_cases.h"
EXERCISE = "inline bool exercise(std::size_t workers)"


class CharacterTripCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, signature, verify, *changes):
        source = body(self.source, signature)
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                anchor = compact(original)
                self.assertEqual(source.count(anchor), 1)
                mutant = source.replace(anchor, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_actual_applied_donor_is_consumed_before_source_observation(self):
        self.assertIn('#include"character_authored_donor.h"', self.source)

        def verify(source):
            require_order(
                source,
                """auto donor = character_authored_donor::make(workers);
                if (!donor || !donor->applied || !donor->origin || !donor->settled || !donor->initial) {
                    return false;
                }
                auto &authored = donor->authored;
                std::shared_ptr<documents::History> after(std::move(authored.after));
                std::shared_ptr<documents::History> destination(std::move(authored.destination));
                const auto &saved = *donor->settled;
                const auto replaced = donor->applied->find(f::replacement);
                const auto startup = donor->initial->owner.epoch;""",
                """if (!after || !destination || !root_role(*after, authored.selection.root.source, false) ||
                        !root_role(*destination, authored.selection.root.destination, true) ||
                        donor->startup.floor != 30 || after->current().high_water() != 40 ||
                        destination->current().high_water() != 140 || after->current().id(donor->startup.actor.key) ||
                        after->current().id(authored.selected.key) != f::replacement || !replaced.epoch ||
                        saved.timed.world().retired_ids != std::vector<StableId>{ f::original }) { return false; }""",
                """auto trip = CharacterTrip::begin(donor->applied, donor->types, *donor->origin, after,
                        donor->source_revision, authored.selected, destination);
                if (!trip || donor->applied) { return false; }
                after.reset();
                destination.reset();
                donor->origin.reset();
                authored.before.reset();
                const auto source = trip->ticket();
                const auto departure = trip->resolve(source);
                if (!source || source == startup || source == replaced.epoch || !departure ||
                        !matches(*departure, source, false) || departure->handle == replaced) { return false; }""",
            )

        self.check_mutations(
            EXERCISE, verify,
            ("character_authored_donor::make(workers)", "character_authored_donor::make(1)"),
            ("donor->startup.floor != 30", "donor->startup.floor < 30"),
            ("|| after->current().id(donor->startup.actor.key)", ""),
            ("*donor->origin, after", "*donor->origin, destination"),
            ("if (!trip || donor->applied)", "if (!trip)"),
            ("destination.reset();", ""),
            ("donor->origin.reset();", ""),
            ("|| source == replaced.epoch", ""),
        )

    def test_actor_and_root_keep_exact_role_keys(self):
        def actor(source):
            require_order(
                source,
                "const Key key{ Instance{ arrived ? 19u : 9u }, {}, Object{ arrived ? 12u : 4u } };",
                "const auto &role = actor.role;",
                """return f::same_record(actor.player) && actor.handle.epoch == ticket &&
                    actor.id == (arrived ? 140u : 40u) && !(role.key < key) && !(key < role.key) &&
                    role.role == SceneNodeRole::behavior_player &&
                    role.identity == (arrived ? "arrival_actor" : "new_actor") && role.behavior_tree &&
                    role.behavior_tree->value == (arrived ? "arrival" : "departure") &&
                    actor.task.value == (arrived ? "enter" : "leave");""",
            )

        def root(source):
            require_order(
                source,
                "const auto &draft = history.current();",
                "const auto &roles = draft.scene().roles;",
                """if (!roles || roles->nodes.size() != 2 || roles->trees.size() != 1 ||
                       roles->sequences.size() != 1) { return false; }""",
                "const auto &node = roles->nodes.front();",
                """return node.role == documents::SceneNodeRole::scene_root && !node.behavior_tree &&
                    node.identity == (arrived ? "destination_root" : "player_root") &&
                    !(node.key < root.key) && !(root.key < node.key) && draft.id(node.key) == root.id &&
                    root.id == (arrived ? 110u : 10u);""",
            )

        self.check_mutations(
            "inline bool matches(", actor,
            ("Instance{ arrived ? 19u : 9u }", "Instance{ 9u }"),
            ("Object{ arrived ? 12u : 4u }", "Object{ 12u }"),
            ("&& !(key < role.key)", ""),
            ("f::same_record(actor.player)", "true"),
            ('arrived ? "enter" : "leave"', '"leave"'),
        )
        self.check_mutations(
            "inline bool root_role(", root,
            ("&& draft.id(node.key) == root.id", ""),
            ('arrived ? "destination_root" : "player_root"', '"player_root"'),
        )

    def test_cancel_preserves_exact_source_and_retry_requires_new_ticket(self):
        def verify(source):
            require_order(
                source,
                """const auto lineage = [&] {
                    const auto origin = trip->origin_checkpoint();
                    return trip->tick() == 50 && trip->duration() == 100 && f::same_record(origin.record) &&
                           origin.player == f::player && origin.character == f::replacement &&
                           origin.timed.world() == saved.timed.world() && origin.timed.timers() == saved.timed.timers() &&
                           origin.timed.timers() == TimerSnapshot{ 50, 100, 1, {} };
                };""",
                """const auto retained = [&] {
                    const auto actor = trip->resolve(source);
                    return lineage() && trip->ticket() == source && actor && matches(*actor, source, false) &&
                           actor->handle == departure->handle && trip->capture() == saved.timed.world();
                };
                if (!retained()) { return false; }""",
                """const auto first = trip->prepare(authored.selection, authored.arrival);
                if (!first || first == source || trip->resolve(first) || !retained() ||
                        trip->publish(source) || trip->cancel(source) || !retained() ||
                        !trip->cancel(first) || trip->resolve(first) || trip->publish(first) || !retained()) {
                    return false;
                }""",
                """const auto retry = trip->prepare(authored.selection, authored.arrival);
                if (!retry || retry == first || retry == source || retry == startup || retry == replaced.epoch ||
                        trip->resolve(retry) || trip->cancel(first) || trip->publish(first) || !retained() ||
                        !trip->publish(retry)) { return false; }""",
            )

        self.check_mutations(
            EXERCISE, verify,
            ("trip->duration() == 100", "trip->duration() == 50"),
            ("origin.record", "saved.record"),
            ("TimerSnapshot{ 50, 100, 1, {} }", "TimerSnapshot{ 50, 100, 0, {} }"),
            ("trip->capture() == saved.timed.world()", "lineage()"),
            ("|| trip->cancel(source)", ""),
            ("!trip->cancel(first)", "!trip->cancel(source)"),
            ("trip->publish(first) || !retained())", "trip->publish(first))"),
            ("|| retry == first", ""),
            ("trip->resolve(retry) || trip->cancel(first)", "trip->resolve(retry) || trip->cancel(retry)"),
            ("!trip->publish(retry)", "!trip->publish(first)"),
        )

    def test_arrival_checks_full_world_and_refuses_old_identities(self):
        def verify(source):
            require_order(
                source,
                """const WorldCheckpoint expected{ 50,
                    { { 110, 0, { 12, 0, 0 } }, { 130, 110, { 0, 0, 9 } }, { 140, 110, { 0, 5, 0 } } },
                    { { f::schema.link, { { 110, StableId{ 140 } } } },
                      { f::schema.vector, { { 140, f::motion } } },
                      { f::schema.opaque, { { 130, f::original }, { 140, f::original, f::disabled } } } },
                    {} };""",
                """const auto arrival = trip->resolve(retry);
                if (!arrival || !matches(*arrival, retry, true) || arrival->handle == departure->handle ||
                        trip->ticket() != retry || trip->resolve(source) || trip->resolve(first) ||
                        trip->capture() != expected || !lineage()) { return false; }""",
                """if (trip->publish(retry) || trip->cancel(retry) ||
                        trip->prepare(authored.selection, authored.arrival)) { return false; }""",
                """const auto final_actor = trip->resolve(retry);
                return final_actor && matches(*final_actor, retry, true) && final_actor->handle == arrival->handle &&
                        trip->ticket() == retry && !trip->resolve(source) && !trip->resolve(first) &&
                        trip->capture() == expected && lineage();""",
            )

        self.check_mutations(
            EXERCISE, verify,
            ("{ 140, 110, { 0, 5, 0 } }", "{ 140, 10, { 0, 5, 0 } }"),
            ("{ 130, 110, { 0, 0, 9 } }", "{ 130, 110, { 0, 0, 0 } }"),
            ("StableId{ 140 }", "StableId{ 40 }"),
            ("{ 140, f::motion }", "{ 140, {} }"),
            ("{ 130, f::original }", "{ 130, f::original, f::disabled }"),
            ("{ 140, f::original, f::disabled }", "{ 140, f::replacement, f::disabled }"),
            ("|| trip->resolve(source) || trip->resolve(first)", "|| trip->resolve(first)"),
            ("|| trip->cancel(retry) ||", "||"),
            ("!trip->resolve(source) && !trip->resolve(first)", "!trip->resolve(source)"),
            ("trip->capture() == expected && lineage();", "lineage();"),
        )

    def test_both_worker_paths_are_independent_and_mandatory(self):
        def verify(source):
            self.assertEqual(source, compact("""
                namespace cases = egp::native_world_test::character_trip_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.check_mutations(
            "inline bool run_character_trip_cases()", verify,
            ("cases::exercise(1)", "cases::exercise(2)"),
            ("cases::exercise(2)", "serial && cases::exercise(2)"),
            ("serial && parallel", "serial || parallel"),
        )


if __name__ == "__main__":
    unittest.main()
