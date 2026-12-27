"""Portable source controls for the forward cell-link barrier fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
CASES = NATIVE / "cell_link_barrier_cases.h"
INPUTS = NATIVE / "cell_link_inputs.h"
CELL = NATIVE / "cell_cases.h"


class CellLinkBarrierCasesTests(unittest.TestCase):
    def check(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(file=path.name, mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_six_independent_runs_use_a_payload_free_east_target(self):
        def verify(source):
            require_order(source, "documents::Cell north{ 3 };", "documents::Field field{ 73 };")
            require_order(body(source, "bool exercise("),
                          "FixedStep clock(10, 1);",
                          """auto scene = f::fixture_scene();
                scene.definitions.front().placements.push_back({ documents::Placement{ 3 },
                    scene.definitions.back().pin, {}, north });
                const documents::Draft draft(scene, f::west_root);
                const auto refs = input::endpoints(draft);
                if (!refs) { return false; }
                const CellLinkPlan plan{ refs->entry, { input::reference_id, field, policy },
                    { { refs->source, refs->target } } };
                auto rows = input::seeds();
                rows.front().rows.front().activation = ComponentSwitch{ !disabled };
                const RuntimeTags empty{};
                const auto epoch = level.prepare_linked(draft, { f::west, f::east }, rows, plan,
                    configured ? &empty : nullptr);""",
                          "(level.tags() != nullptr) != configured || !level.capture_resume()",
                          """const auto original = world.find(f::east_child);
                const auto select = [&]() { return level.resolve_link(source, input::reference_id.id, field); };
                const auto expected = disabled ? CellLinkResult{ CellLinkFailure::Disabled } : CellLinkResult{ original };
                const auto initial = level.capture();""",
                          """if (!initial || initial->components != rows || !input::target_matches(level, original) ||
                    !world.alive(source) || select() != expected || cells.active(north) || world.find(14) != Handle{}) {
                    return false;
                }""")
            self.assertEqual(body(source, "bool run_cell_link_barrier_cases()"), compact("""
                namespace cases = egp::native_world_test::cell_link_barrier_cases;
                using egp::LinkRequirement;
                bool passed = true;
                for (bool configured : { false, true }) {
                    passed &= cases::exercise(LinkRequirement::Required, false, configured);
                    passed &= cases::exercise(LinkRequirement::Required, true, configured);
                    passed &= cases::exercise(LinkRequirement::Deferred, false, configured);
                }
                return passed;
            """))

        self.check(CASES, verify,
                   ("{ { refs->source, refs->target } }", "{ { refs->target, refs->source } }"),
                   ("auto rows = input::seeds();", "auto rows = input::seeds(); add_east_payload(rows);"),
                   ("const RuntimeTags empty{};", "const RuntimeTags empty = populated_tags();"),
                   ("{ f::west, f::east }, rows, plan", "{ f::west, f::east, north }, rows, plan"),
                   ("ComponentSwitch{ !disabled }", "ComponentSwitch{ true }"),
                   ("disabled ? CellLinkResult{ CellLinkFailure::Disabled } : CellLinkResult{ original }",
                    "CellLinkResult{ original }"),
                   ("return level.resolve_link(source, input::reference_id.id, field);",
                    "return level.resolve_link(source, input::opaque.id, field);"),
                   ("{ false, true }", "{ true }"),
                   ("passed &= cases::exercise(LinkRequirement::Required, true, configured);", ""),
                   ("passed &= cases::exercise(LinkRequirement::Deferred, false, configured);",
                    "passed = passed && cases::exercise(LinkRequirement::Deferred, false, configured);"))

        def seeds(source):
            self.assertEqual(body(source, "ComponentSnapshot seeds(ComponentSwitch number = ComponentSwitch{ false })"),
                             compact("""
                return {
                    { reference_id, { { f::west_child, StableId{ 13 } } } },
                    { opaque, { { f::west_child, StableId{ 13 }, number } } },
                };
            """))
        self.check(INPUTS, seeds, ("{ opaque, { { f::west_child", "{ opaque, { { f::east_child"))

    def test_linked_refusal_preserves_plain_first_activation_ticket(self):
        def verify(source):
            require_order(body(source, "bool exercise("), """
                const f::Observation before_first(world);
                const auto first = cells.prepare(north);
                if (!first || level.activate_for_resume_with_links(epoch, north, first) || cells.active(north) ||
                    !before_first.matches(world) || level.capture() != initial || !cells.activate(first) ||
                    !f::owns(cells, 14, 14, north) || !f::owns(cells, 15, 14, north) ||
                    world.parent(world.find(15)) != world.find(14) || cells.activate(first) || !level.capture_resume()) {
                    return false;
                }
                const auto survivor = world.find(15);
            """)

        self.check(CASES, verify,
                   ("activate_for_resume_with_links(epoch, north, first)",
                    "activate_for_resume_with_links(epoch, north, 0)"),
                   (" || cells.active(north) ||\n !before_first.matches(world)", " || !before_first.matches(world)"),
                   ("!before_first.matches(world) || ", ""),
                   ("level.capture() != initial || ", ""),
                   ("!cells.activate(first)", "!cells.activate(cells.prepare(north))"),
                   ("!f::owns(cells, 15, 14, north) || ", ""),
                   ("world.parent(world.find(15)) != world.find(14) || ", ""),
                   (" || cells.activate(first) || !level.capture_resume()", " || !level.capture_resume()"))

    def test_required_departure_refusal_keeps_full_observation_and_checkpoint(self):
        def verify(source):
            require_order(body(source, "bool exercise("), """
                const auto survivor = world.find(15);
                const auto resident = level.capture();
                const f::Observation before_departure(world);
                const auto tag_revision = level.tags() ? level.tags()->revision() : 0;
                const auto stable = [&]() {
                    return world.epoch() == epoch && world.find(f::west_child) == source && world.find(15) == survivor &&
                        world.alive(survivor) && clock.begun() == 0 && clock.completed() == 0 &&
                        (configured ? level.tags() && level.tags()->revision() == tag_revision : !level.tags());
                };
                const auto unchanged = [&]() {
                    return stable() && before_departure.matches(world) && level.capture() == resident && level.capture_resume() &&
                        input::target_matches(level, original) && select() == expected;
                };
            """, """
                if (!resident || resident->components != rows || cells.deactivate(f::east) || !unchanged() ||
                    level.deactivate_for_resume(f::east) || !unchanged() || level.deactivate_for_resume_with_pose(f::east) ||
                    !unchanged() || level.deactivate_for_resume_with_tags(f::east) || !unchanged()) {
                    return false;
                }
                if (policy == LinkRequirement::Required) {
                    return !level.deactivate_for_resume_with_links(f::east) && unchanged();
                }
            """)

        self.check(CASES, verify,
                   ("before_departure.matches(world) && ", ""),
                   ("level.capture() == resident && level.capture_resume() &&\n input::target_matches",
                    "level.capture_resume() && input::target_matches"),
                   ("clock.begun() == 0 && ", ""),
                   ("level.tags()->revision() == tag_revision", "true"),
                   ("cells.deactivate(f::east) || !unchanged()", "false"),
                   ("if (policy == LinkRequirement::Required)", "if (policy == LinkRequirement::Required && !disabled)"),
                   ("return !level.deactivate_for_resume_with_links(f::east) && unchanged();",
                    "return !level.deactivate_for_resume_with_links(f::east);"))

        def observation(source):
            require_order(body(source, "struct Observation"), """
                records(world.snapshot()), events(world.events()), epoch(world.epoch()), hash(world.state_hash()) {
                    for (const Record &record : records) { handles.push_back(world.find(record.id)); }
                }
            """, """
                if (records != world.snapshot() || events != world.events() ||
                    epoch != world.epoch() || hash != world.state_hash()) { return false; }
                for (std::size_t index = 0; index < records.size(); ++index) {
                    if (world.find(records[index].id) != handles[index] || !world.alive(handles[index])) {
                        return false;
                    }
                }
            """)
        self.check(CELL, observation, (" || events != world.events()", ""),
                   (" || !world.alive(handles[index])", ""))

    def test_deferred_cancellation_replay_and_recovery_preserve_live_owners(self):
        def verify(source):
            exercise = body(source, "bool exercise(")
            tail = """
                if (!level.deactivate_for_resume_with_links(f::east) || !level.capture_resume() ||
                    !input::absent(level, { f::east_root, f::east_child }) || world.alive(original) ||
                    !input::source_intact(level, source) || !stable() || select() != CellLinkResult{ CellLinkFailure::Unloaded } ||
                    level.resolve_link(source, input::opaque.id, field) != CellLinkResult{ CellLinkFailure::BindingMismatch }) {
                    return false;
                }
                const f::Observation dormant(world);
                const auto reduced = level.capture();
                const auto cancelled = cells.prepare(f::east);
                if (!reduced || reduced->components != rows || !cancelled || cells.activate(cancelled) ||
                    level.activate_for_resume_with_tags(epoch, f::east, cancelled) || !dormant.matches(world) ||
                    level.capture() != reduced || !cells.cancel(cancelled) || !level.capture_resume() ||
                    !stable() || select() != CellLinkResult{ CellLinkFailure::Unloaded }) { return false; }
                const auto retry = cells.prepare(f::east);
                if (!retry || retry == cancelled || level.activate_for_resume_with_links(epoch, f::east, cancelled) ||
                    !dormant.matches(world) || level.capture() != reduced ||
                    !level.activate_for_resume_with_links(epoch, f::east, retry) ||
                    level.activate_for_resume_with_links(epoch, f::east, retry)) { return false; }
                const auto result = select();
                const auto *target = std::get_if<Handle>(&result);
                return target && input::fresh_target(level, original, *target, epoch) && input::source_intact(level, source) &&
                    stable() && level.capture() == resident && level.capture_resume();
            """
            self.assertTrue(exercise.endswith(compact(tail)))
            self.assertNotIn("returntrue;", exercise)

        self.check(CASES, verify,
                   ("!input::absent(level, { f::east_root, f::east_child })", "!input::absent(level, {})"),
                   ("|| !cancelled || cells.activate(cancelled)", "|| !cancelled"),
                   ("level.activate_for_resume_with_tags(epoch, f::east, cancelled) || ", ""),
                   ("!cells.cancel(cancelled) || ", ""),
                   ("retry == cancelled || level.activate_for_resume_with_links(epoch, f::east, cancelled) ||",
                    "retry == cancelled ||"),
                   ("|| level.capture() != reduced || !level.activate_for_resume_with_links(epoch, f::east, retry)",
                    "|| !level.activate_for_resume_with_links(epoch, f::east, retry)"),
                   (" || level.activate_for_resume_with_links(epoch, f::east, retry))", ")"),
                   ("input::fresh_target(level, original, *target, epoch)", "*target == original"),
                   ("stable() && level.capture() == resident && level.capture_resume();", "level.capture() == resident;"))

        def lifetime(source):
            self.assertEqual(body(source, "bool fresh_target("), compact("""
                return previous != Handle{} && previous != resolved && resolved.epoch == expected_epoch &&
                    target_matches(level, resolved) && !level.world()->alive(previous);
            """))
        self.check(INPUTS, lifetime, ("previous != resolved && ", ""),
                   ("resolved.epoch == expected_epoch && ", ""), (" && !level.world()->alive(previous)", ""))


if __name__ == "__main__":
    unittest.main()
