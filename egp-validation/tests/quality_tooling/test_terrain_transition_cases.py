"""Portable source controls for fresh bound and plain terrain transitions."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/terrain_transition_cases.h"


class TerrainTransitionCasesTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_bound_plain_bound_are_all_required_with_distinct_payloads(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_terrain_transition_cases()"),
                             compact("return egp::native_world_test::terrain_transition_cases::exercise();"))
            self.assertEqual(body(source, "bool exercise()"), compact("""
                TypeRegistry types;
                auto clock = FixedStep::from_completed(10, 2, 7);
                const documents::Draft draft(fixture_scene(), west_root);
                auto wrong = terrain::current_identity();
                ++wrong.algorithm_revision;
                const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
                if (!clock || !binding || terrain::GeneratorBinding::make(wrong) ||
                    types.register_type(marker) != RegistrationResult::Added || !types.freeze()) { return false; }
                LevelTransition level(types, *clock);
                return handoff(level, *clock, draft, &*binding, 91) &&
                    handoff(level, *clock, draft, nullptr, 92) &&
                    handoff(level, *clock, draft, &*binding, 93) &&
                    missed_barrier(level, *clock, draft);
            """))

        self.check(verify,
                   ("return egp::native_world_test::terrain_transition_cases::exercise();", "return true;"),
                   ("TypeRegistry types;", "return true; TypeRegistry types;"),
                   ("++wrong.algorithm_revision;", ""),
                   ("|| terrain::GeneratorBinding::make(wrong)", ""),
                   ("make(terrain::current_identity())", "make(wrong)"),
                   ("handoff(level, *clock, draft, &*binding, 91) &&", ""),
                   ("handoff(level, *clock, draft, nullptr, 92) &&", ""),
                   ("handoff(level, *clock, draft, &*binding, 93) &&", ""),
                   ("&& missed_barrier(level, *clock, draft)", ""),
                   ("draft, nullptr, 92", "draft, &*binding, 92"),
                   ("draft, &*binding, 93", "draft, nullptr, 93"),
                   ("draft, nullptr, 92", "draft, nullptr, 91"))

    def test_handoff_keeps_donor_until_publish_and_exposes_only_selected_world(self):
        def verify(source):
            self.assertEqual(body(source, "bool handoff("), compact("""
                const ComponentSnapshot seeds{ { marker, { { west_child, value } } } };
                const auto prepare = [&] {
                    return destination ? level.prepare_bound(*destination, draft, { east, west }, seeds) :
                                         level.prepare(draft, { east, west }, seeds);
                };
                const auto before = level.capture();
                auto *source = level.world();
                auto *cells = level.cells();
                auto *components = level.components();
                std::optional<Observation> observed;
                if (source) {
                    if (!before || !cells || !components || !level.capture_resume()) { return false; }
                    observed.emplace(*source);
                }
                const auto intact = [&] {
                    if (clock.begun() != 7 || clock.completed() != 7 || level.world() != source || level.cells() != cells ||
                        level.components() != components || level.capture() != before) { return false; }
                    if (!source) { return !before && !cells && !components && level.instance() == documents::Instance{}; }
                    return observed->matches(*source) && source->generator() == before->generator &&
                        level.instance() == instance && cells->active(west) && cells->active(east);
                };
                const auto pending = [&] { return !level.action_clock() && !level.capture_resume() && intact(); };
                const auto cancelled = prepare();
                if (!cancelled || !pending() || prepare() || !level.cancel(cancelled) || level.publish(cancelled) ||
                    level.action_clock() != &clock || !intact() || level.capture_resume().has_value() != before.has_value()) {
                    return false;
                }
                const auto ticket = prepare();
                if (!ticket || ticket == cancelled || !pending() || level.cancel(cancelled) || level.publish(cancelled) ||
                    !pending() || !level.publish(ticket) || level.publish(ticket) || level.cancel(ticket)) { return false; }
                auto *world = level.world();
                if (!world || !level.cells() || !level.components() || world->epoch() != ticket ||
                    level.action_clock() != &clock || clock.begun() != 7 || clock.completed() != 7 ||
                    level.instance() != instance || !level.capture_resume()) { return false; }
                if (observed) {
                    for (const Handle old : observed->handles) {
                        if (world->alive(old) || level.components()->find(old, marker.id)) { return false; }
                    }
                }
                const auto rows = draft.activation_snapshot();
                if (!rows) { return false; }
                WorldCheckpoint expected{ 7, *rows, seeds };
                if (destination) { expected.generator = terrain::current_identity(); }
                const Handle child = world->find(west_child);
                return level.capture() == expected && world->generator() == expected.generator &&
                    level.cells()->active(west) && level.cells()->active(east) &&
                    owns(*level.cells(), west_child, west_root, west) && owns(*level.cells(), east_child, east_root, east) &&
                    world->alive(child) && world->parent(child) == world->find(west_root) &&
                    level.components()->find(child, marker.id) == ComponentValue{ value };
            """))

        self.check(verify,
                   ("level.prepare_bound(*destination, draft, { east, west }, seeds)",
                    "level.prepare(draft, { east, west }, seeds)"),
                   ("level.prepare(draft, { east, west }, seeds)",
                    "level.prepare_bound(*destination, draft, { east, west }, seeds)"),
                   ("const auto before = level.capture();", "return true; const auto before = level.capture();"),
                   ("observed.emplace(*source);", ""),
                   ("|| level.capture() != before", ""),
                   ("observed->matches(*source) && ", ""),
                   ("source->generator() == before->generator && ", ""),
                   ("!level.action_clock() && !level.capture_resume() && intact()", "intact()"),
                   ("!level.cancel(cancelled) || ", ""),
                   ("|| !intact() || level.capture_resume().has_value()", "|| level.capture_resume().has_value()"),
                   ("|| ticket == cancelled", ""),
                   ("!pending() || level.cancel(cancelled) || level.publish(cancelled) || ",
                    "!pending() || "),
                   ("!pending() || !level.publish(ticket) || level.publish(ticket) || level.cancel(ticket)",
                    "!pending() || !level.publish(ticket)"),
                   ("!pending() || !level.publish(ticket)", "!level.publish(ticket) || !pending()"),
                   ("|| world->epoch() != ticket", ""),
                   ("world->alive(old) || level.components()->find(old, marker.id)", "world->alive(old)"),
                   ("world->alive(old) || level.components()->find(old, marker.id)",
                    "level.components()->find(old, marker.id)"),
                   ("expected.generator = terrain::current_identity();", "expected.generator = world->generator();"),
                   ("if (destination) { expected.generator", "if (!destination) { expected.generator"),
                   ("world->generator() == expected.generator && ", ""),
                   ("owns(*level.cells(), east_child, east_root, east) && ", ""),
                   ("== ComponentValue{ value };", "== ComponentValue{ 91 };"))


    def test_missed_barrier_keeps_donor_running_and_candidate_cancellable(self):
        def verify(source):
            self.assertEqual(body(source, "bool missed_barrier("), compact("""
                auto expected = level.capture();
                if (!expected || !level.world()) { return false; }
                const auto old = level.world()->find(west_child);
                const auto ticket = level.prepare(draft, { west });
                if (!ticket || !clock.advance(10) || clock.begin_tick() != 8 || level.publish(ticket) ||
                    !level.world() || !level.world()->alive(old)) { return false; }
                Scheduler pool(1);
                bool saw_source = false;
                const std::vector<Job> jobs{
                    { Phase::Simulate, 1, [&](const Snapshot &rows) {
                        saw_source = rows == expected->records;
                        return Commands{};
                    } },
                };
                if (!pool.run(*level.world(), jobs) || !saw_source || !clock.complete_tick(8)) { return false; }
                expected->tick = 8;
                return !level.publish(ticket) && !level.action_clock() && level.capture() == expected &&
                    level.cancel(ticket) && level.action_clock() == &clock && level.capture() == expected &&
                    level.world()->alive(old) && level.capture_resume().has_value();
            """))

        self.check(verify,
                   ("clock.begin_tick() != 8 || level.publish(ticket) || ", "clock.begin_tick() != 8 || "),
                   ("!pool.run(*level.world(), jobs) || ", ""),
                   ("saw_source = rows == expected->records;", "saw_source = true;"),
                   ("|| !clock.complete_tick(8)", ""),
                   ("return !level.publish(ticket) && !level.action_clock()", "return !level.action_clock()"),
                   ("level.cancel(ticket) && level.action_clock() == &clock", "level.action_clock() == &clock"),
                   ("level.world()->alive(old) && level.capture_resume().has_value()", "level.capture_resume().has_value()"))


if __name__ == "__main__":
    unittest.main()
