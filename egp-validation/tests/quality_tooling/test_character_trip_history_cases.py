"""Source controls for the two pending Character trip History edits."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "character_trip_history_cases.h"
EXERCISE = "inline bool exercise(std::size_t workers, EditSide edit)"


class CharacterTripHistoryCasesTests(unittest.TestCase):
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

    def test_pending_trip_and_revision_edit_leave_physical_capture_intact(self):
        self.assertIn('#include"character_trip_cases.h"', self.source)

        def verify(source):
            require_order(
                source,
                """auto donor = character_authored_donor::make(workers);
                if (!donor || !donor->origin || !donor->applied || !donor->settled) { return false; }
                auto &authored = donor->authored;
                const std::shared_ptr<History> source(std::move(authored.after));
                const std::shared_ptr<History> destination(std::move(authored.destination));
                const auto &selection = authored.selection;
                if (!source || !destination || selection.members.size() != 2) { return false; }
                auto trip = CharacterTrip::begin(donor->applied, donor->types, *donor->origin, source,
                        source->revision(), authored.selected, destination);
                if (!trip || donor->applied) { return false; }""",
                """const auto active = trip->ticket();
                const auto actor = trip->resolve(active);
                const auto &saved = *donor->settled;
                const auto lineage = [&] {
                    const auto pair = trip->origin_checkpoint();
                    return trip->tick() == 50 && trip->duration() == 100 && f::same_record(pair.record) &&
                            pair.player == saved.player && pair.character == saved.character &&
                            pair.timed.world() == saved.timed.world() && pair.timed.timers() == saved.timed.timers();
                };
                const auto physical = [&] {
                    return trip->ticket() == active && trip->capture() == saved.timed.world() && lineage();
                };
                if (!active || !actor || !matches(*actor, active, false) || !physical()) { return false; }
                const auto staged = trip->prepare(selection, authored.arrival);
                if (!staged || staged == active || trip->resolve(staged) || !physical()) { return false; }""",
                """auto &history = edit == EditSide::Source ? *source : *destination;
                const auto &peer = edit == EditSide::Source ? selection.members[1].source : selection.members[1].destination;
                const auto revision = history.revision();
                auto rows = history.current().activation_snapshot();
                if (!rows || rows->size() != 3 || rows->at(1).id != peer.id ||
                        peer.id != (edit == EditSide::Source ? 30u : 130u)) { return false; }
                const Target pose{ peer.key, Component::transform, Field::local, std::nullopt };
                const Vec3 moved{ 0, 0, 17 };
                if (rows->at(1).local == moved || !history.commit(revision, { Property{ pose, std::nullopt, moved } }) ||
                        history.revision() == revision) { return false; }
                rows->at(1).local = moved;
                if (history.current().activation_snapshot() != rows || !physical() || trip->resolve(staged)) {
                    return false;
                }""",
            )

        self.check_mutations(
            EXERCISE, verify,
            ("character_authored_donor::make(workers)", "character_authored_donor::make(1)"),
            ("const auto &saved = *donor->settled;", "const auto saved = trip->origin_checkpoint();"),
            ("trip->duration() == 100", "trip->duration() == 50"),
            ("&& pair.timed.timers() == saved.timed.timers()", ""),
            ("trip->capture() == saved.timed.world() && lineage()", "lineage()"),
            ("!staged || staged == active || trip->resolve(staged)", "!staged || staged == active"),
            ("edit == EditSide::Source ? *source : *destination", "*destination"),
            ("selection.members[1].source : selection.members[1].destination",
             "selection.members[0].source : selection.members[0].destination"),
            ("history.commit(revision,", "history.commit(source->revision(),"),
            ("|| history.revision() == revision", ""),
            ("const Vec3 moved{ 0, 0, 17 };", "const Vec3 moved{ 0, 17, 0 };"),
            ("history.current().activation_snapshot() != rows || !physical()", "!physical()"),
        )

    def test_source_edit_invalidates_authored_receipt_even_after_undo(self):
        def verify(source):
            self.assertEqual(body(source, "if (edit == EditSide::Source)"), compact("""
                if (trip->resolve(active) || trip->publish(staged) || trip->cancel(staged) || trip->publish(staged) ||
                        trip->resolve(staged) || trip->resolve(active) || !physical() ||
                        source->current().activation_snapshot() == saved.timed.world().records) { return false; }
                return source->undo(source->revision()) && source->revision() != revision &&
                        source->current().activation_snapshot() == saved.timed.world().records &&
                        !trip->resolve(active) && !trip->prepare(selection, authored.arrival) && physical();
            """))

        self.check_mutations(
            EXERCISE, verify,
            ("if (trip->resolve(active) || trip->publish(staged)", "if (trip->publish(staged)"),
            ("|| trip->resolve(active) || !physical()", "|| !physical()"),
            ("source->current().activation_snapshot() == saved.timed.world().records) { return false; }",
             "!source->current().activation_snapshot()) { return false; }"),
            ("source->undo(source->revision())", "source->undo(revision)"),
            ("source->revision() != revision", "source->revision() == revision"),
            ("&& !trip->prepare(selection, authored.arrival)", ""),
            ("!trip->resolve(active) && !trip->prepare", "trip->resolve(active) && !trip->prepare"),
            ("&& physical();", ";"),
        )

    def test_destination_edit_consumes_matching_failure_and_commits_fresh_refs(self):
        def verify(source):
            require_order(
                source,
                """const auto retained = [&] {
                    const auto current = trip->resolve(active);
                    return physical() && current && matches(*current, active, false) && current->handle == actor->handle;
                };
                if (!retained() || trip->publish(staged) || trip->cancel(staged) || trip->publish(staged) ||
                        trip->resolve(staged) || !retained()) { return false; }""",
                """auto fresh = selection;
                const auto refresh = [&](PersistentBinding &binding) {
                    const auto ref = capture_authoring_reference(destination->current(), binding.destination.key);
                    if (!ref) { return false; }
                    binding.destination = *ref;
                    return true;
                };
                if (!refresh(fresh.root) || !refresh(fresh.members[0]) || !refresh(fresh.members[1])) { return false; }
                const auto retry = trip->prepare(fresh, authored.arrival);
                if (!retry || retry == staged || retry == active || trip->resolve(retry) ||
                        trip->cancel(staged) || trip->publish(staged) || !retained() || !trip->publish(retry)) {
                    return false;
                }""",
                """const WorldCheckpoint expected{ 50, *rows,
                    { { f::schema.link, { { 110, StableId{ 140 } } } },
                      { f::schema.vector, { { 140, f::motion } } },
                      { f::schema.opaque, { { 130, f::original }, { 140, f::original, f::disabled } } } },
                    {} };
                const auto arrival = trip->resolve(retry);
                return trip->ticket() == retry && arrival && matches(*arrival, retry, true) &&
                        arrival->handle != actor->handle && !trip->resolve(active) && !trip->resolve(staged) &&
                        trip->capture() == expected && destination->current().activation_snapshot() == rows && lineage();""",
            )

        self.check_mutations(
            EXERCISE, verify,
            ("current->handle == actor->handle", "current->handle != actor->handle"),
            ("if (!retained() || trip->publish(staged) || trip->cancel(staged) || trip->publish(staged) ||",
             "if (!retained() || trip->publish(staged) || trip->publish(staged) ||"),
            ("trip->resolve(staged) || !retained())", "trip->resolve(staged))"),
            ("capture_authoring_reference(destination->current(), binding.destination.key)",
             "capture_authoring_reference(source->current(), binding.source.key)"),
            ("binding.destination = *ref;", "binding.source = *ref;"),
            ("|| !refresh(fresh.members[1])", ""),
            ("trip->prepare(fresh, authored.arrival)", "trip->prepare(selection, authored.arrival)"),
            ("|| retry == staged", ""),
            ("|| !trip->publish(retry)", "|| !trip->publish(staged)"),
            ("WorldCheckpoint expected{ 50, *rows", "WorldCheckpoint expected{ 50, saved.timed.world().records"),
            ("StableId{ 140 }", "StableId{ 40 }"),
            ("&& !trip->resolve(staged) &&", "&&"),
            ("&& destination->current().activation_snapshot() == rows && lineage()", "&& lineage()"),
        )

    def test_both_edits_are_mandatory_at_both_worker_counts(self):
        def verify(source):
            self.assertEqual(source, compact("""
                namespace cases = egp::native_world_test::character_trip_history_cases;
                const bool destination_serial = cases::exercise(1, cases::EditSide::Destination);
                const bool destination_parallel = cases::exercise(2, cases::EditSide::Destination);
                const bool source_serial = cases::exercise(1, cases::EditSide::Source);
                const bool source_parallel = cases::exercise(2, cases::EditSide::Source);
                return destination_serial && destination_parallel && source_serial && source_parallel;
            """))

        self.check_mutations(
            "inline bool run_character_trip_history_cases()", verify,
            ("cases::exercise(1, cases::EditSide::Destination)", "cases::exercise(1, cases::EditSide::Source)"),
            ("cases::exercise(2, cases::EditSide::Destination)", "cases::exercise(1, cases::EditSide::Destination)"),
            ("cases::exercise(1, cases::EditSide::Source)", "true"),
            ("cases::exercise(2, cases::EditSide::Source)", "source_serial && cases::exercise(2, cases::EditSide::Source)"),
            ("&& source_serial && source_parallel;", "&& source_parallel;"),
        )


if __name__ == "__main__":
    unittest.main()
