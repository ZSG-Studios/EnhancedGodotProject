"""Portable source controls for the typed CharacterTrip refusal fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


CASES = Path(__file__).resolve().parents[1] / "native_world/character_trip_rejection_cases.h"


class CharacterTripRejectionCasesTests(unittest.TestCase):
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

    def test_refusals_observe_the_same_owner_checkpoint_and_active_role(self):
        def verify(source):
            require_order(body(source, "bool exercise("), """
                auto donor = character_authored_donor::make(workers);
                if (!donor || !donor->applied || !donor->settled || !donor->origin) { return false; }
                auto &authored = donor->authored;
                const std::shared_ptr<History> source(std::move(authored.after));
                const std::shared_ptr<const History> destination(std::move(authored.destination));
                const auto &selection = authored.selection;
                if (!source || !destination || selection.members.size() != 2) { return false; }
                const auto &selected = authored.selected;
                const auto &arrival = authored.arrival;
                const auto &saved = *donor->settled;
                const auto same_pair = [&](const CharacterCheckpoint &pair) {
                    return f::same_record(pair.record) && pair.player == saved.player && pair.character == saved.character &&
                        pair.timed.world() == saved.timed.world() && pair.timed.timers() == saved.timed.timers();
                };
                auto &receiver = donor->applied;
                const auto *original = receiver.get();
                const auto player = receiver->find(f::player), actor = receiver->find(f::replacement), peer = receiver->find(f::peer);
                const auto journal = receiver->events();
                const auto intact = [&] {
                    if (!receiver || receiver.get() != original) { return false; }
                    const auto pair = receiver->capture();
                    return pair && same_pair(*pair) && receiver->tick() == 50 && !receiver->held() &&
                        receiver->events() == journal && receiver->find(f::player) == player &&
                        receiver->find(f::replacement) == actor && receiver->find(f::peer) == peer &&
                        receiver->find(f::original) == Handle{} && f::same_record(receiver->record());
                };
                const auto refuses = [&](const SceneNodeBinding &role, std::uint64_t revision) {
                    return !CharacterTrip::begin(receiver, donor->types, *donor->origin, source, revision, role, destination) && intact();
                };
            """, """
                const auto retained = [&] {
                    const auto current = trip->resolve(ticket);
                    return trip->ticket() == ticket && trip->tick() == 50 && trip->duration() == 100 &&
                        trip->capture() == saved.timed.world() && same_pair(trip->origin_checkpoint()) &&
                        current && current->id == f::replacement && current->handle == bound->handle &&
                        f::same_record(current->player) && current->task == SceneSequenceId{ "leave" } &&
                        !(current->role.key < selected.key) && !(selected.key < current->role.key) &&
                        current->role.identity == selected.identity && current->role.role == selected.role &&
                        current->role.behavior_tree == selected.behavior_tree;
                };
                const auto rejects = [&](auto edit) {
                    auto candidate = selection;
                    auto role = arrival;
                    edit(candidate, role);
                    return !trip->prepare(candidate, role) && retained();
                };
            """)

        self.check(verify,
                   ("receiver.get() != original", "false"),
                   ("const auto pair = receiver->capture();", "const auto pair = donor->settled;"),
                   ("pair.timed.world() == saved.timed.world() && ", ""),
                   ("&& pair.timed.timers() == saved.timed.timers()", ""),
                   ("receiver->events() == journal && ", ""),
                   ("receiver->find(f::original) == Handle{} && ", ""),
                   ("revision, role, destination) && intact()", "revision, role, destination)"),
                   ("same_pair(trip->origin_checkpoint())", "same_pair(saved)"),
                   ("current->handle == bound->handle && ", ""),
                   ('current->task == SceneSequenceId{ "leave" } && ', ""),
                   ("&& current->role.behavior_tree == selected.behavior_tree", ""),
                   ("!trip->prepare(candidate, role) && retained()", "retained() && !trip->prepare(candidate, role)"))

    def test_ten_begin_refusals_precede_successful_ownership_transfer(self):
        selections = (
            "[](auto &node) { node.role = SceneNodeRole::scene_root; }",
            "[&](auto &node) { node.key = authored.prior_actor.key; }",
            "[&](auto &node) { node.key = selection.members[1].source.key; }",
            "[&](auto &node) { node.key.scene = arrival.key.scene; }",
            "[&](auto &node) { node.identity = arrival.identity; }",
            "[&](auto &node) { node.behavior_tree = arrival.behavior_tree; }",
        )
        attempts = [f"!wrong_selection({edit})" for edit in selections]
        selection_guard = f"if ({' || '.join(attempts)}) {{ return false; }}"
        valid_begin = "auto trip = CharacterTrip::begin(receiver, donor->types, *donor->origin, source, revision, selected, destination);"

        def verify(source):
            exercise = body(source, "bool exercise(")
            self.assertEqual(exercise.count("CharacterTrip::begin("), 4)
            self.assertEqual(exercise.count("!wrong_selection("), 6)
            require_order(exercise, """
                const auto prior = donor->source_revision;
                auto changed = saved.timed.world().records;
                if (changed.size() != 3 || changed[1].id != f::peer) { return false; }
                changed[1].local = Vec3{ 0, 0, 8 };
                const Target pose{ selection.members[1].source.key, Component::transform, Field::local, std::nullopt };
                if (!source->commit(prior, { Property{ pose, std::nullopt, Vec3{ 0, 0, 8 } } }) ||
                    source->current().activation_snapshot() != changed || !refuses(selected, source->revision()) ||
                    !source->undo(source->revision()) || source->current().activation_snapshot() != saved.timed.world().records ||
                    source->revision() == prior || !refuses(selected, prior)) { return false; }
                const auto revision = source->revision();
                const auto wrong_selection = [&](auto edit) {
                    auto candidate = selected;
                    edit(candidate);
                    return refuses(candidate, revision);
                };
            """, selection_guard, f"""
                {{
                    auto sibling = character_authored_donor::make(workers);
                    if (!sibling || CharacterTrip::begin(receiver, donor->types, *sibling->origin, source, revision, selected, destination) ||
                        !intact() || CharacterTrip::begin(receiver, sibling->types, *donor->origin, source, revision, selected, destination) ||
                        !intact()) {{ return false; }}
                }}
                {valid_begin}
                if (!trip || receiver) {{ return false; }}
                const auto ticket = trip->ticket();
                const auto bound = trip->resolve(ticket);
                if (!ticket || ticket == actor.epoch || !bound || bound->handle.epoch != ticket) {{ return false; }}
            """)

        omitted = [
            (selection_guard, "if (" + " || ".join(item for item in attempts if item != attempt) + ") { return false; }")
            for attempt in attempts
        ]
        self.check(verify, *omitted,
                   (attempts[1], attempts[2]),
                   ("|| !refuses(selected, source->revision())", ""),
                   ("|| !refuses(selected, prior)", ""),
                   ("source->current().activation_snapshot() != saved.timed.world().records || ", ""),
                   ("CharacterTrip::begin(receiver, donor->types, *sibling->origin, source, revision, selected, destination) || !intact() || ", ""),
                   ("|| CharacterTrip::begin(receiver, sibling->types, *donor->origin, source, revision, selected, destination) || !intact()", ""),
                   ("if (!trip || receiver)", "if (!trip)"))

    def test_nine_prepare_refusals_precede_a_distinct_pending_retry(self):
        edits = (
            "[](auto &s, auto &) { s.members.pop_back(); }",
            "[](auto &s, auto &) { std::swap(s.members[0].destination, s.members[1].destination); }",
            "[](auto &s, auto &) { s.scalar_types.clear(); }",
            "[](auto &s, auto &) { s.scalar_types = { 41 }; }",
            "[](auto &s, auto &) { s.scalar_types.push_back(41); }",
            "[](auto &s, auto &) { s.members[1].source.key.scene = s.root.destination.key.scene; }",
            "[](auto &s, auto &) { s.members[1].destination.key.scene = s.root.source.key.scene; }",
            "[](auto &s, auto &role) { role.key = s.members[1].destination.key; }",
            "[&](auto &, auto &role) { role.behavior_tree = selected.behavior_tree; }",
        )
        attempts = [f"!rejects({edit})" for edit in edits]
        guard = "if (!retained() || " + " || ".join(attempts) + ") { return false; }"
        retry = "const auto retry = trip->prepare(selection, arrival);"
        outcome = "return retry && retry != ticket && !trip->resolve(retry) && retained();"

        def verify(source):
            exercise = body(source, "bool exercise(")
            self.assertEqual(exercise.count("trip->prepare("), 2)
            self.assertEqual(exercise.count("!rejects("), 9)
            self.assertTrue(exercise.endswith(compact(f"{guard} {retry} {outcome}")))

        self.check(verify,
                   *((f" || {attempt}", "") for attempt in attempts),
                   (attempts[4], attempts[3]),
                   (f"{guard} {retry}", f"{retry} {guard}"),
                   (retry, "const auto retry = ticket;"),
                   ("&& retry != ticket ", ""),
                   ("&& !trip->resolve(retry) ", ""),
                   ("!trip->resolve(retry) && retained()", "!trip->resolve(retry)"))

    def test_wrapper_requires_both_worker_counts(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_character_trip_rejection_cases()"), compact("""
                namespace cases = egp::native_world_test::character_trip_rejection_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.check(verify,
                   ("cases::exercise(2)", "cases::exercise(1)"),
                   ("const bool parallel = cases::exercise(2);", "const bool parallel = serial && cases::exercise(2);"),
                   ("return serial && parallel;", "return parallel;"))


if __name__ == "__main__":
    unittest.main()
