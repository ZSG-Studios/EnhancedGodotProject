"""Portable source controls for the required-link recovery fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
FIXTURE = NATIVE / "cell_link_recovery_cases.h"


class CellLinkRecoveryCasesTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(path=path.name, mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_six_independent_routes_cover_both_switches_and_three_tag_modes(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_cell_link_recovery_cases()"), compact("""
                namespace cases = egp::native_world_test::cell_link_recovery_cases;
                namespace f = egp::native_world_test::cell_cases;
                const egp::RuntimeTags empty{};
                const egp::RuntimeTags populated{ { { cases::a, cases::b }, 3 },
                    { { cases::a, f::west_child }, { cases::b, f::west_child }, { cases::b, f::east_child } } };
                bool passed = true;
                for (bool enabled : { true, false }) {
                    passed &= cases::recover(enabled, nullptr);
                    passed &= cases::recover(enabled, &empty);
                    passed &= cases::recover(enabled, &populated);
                }
                return passed;
            """))

        self.check_mutations(
            FIXTURE, verify,
            ("{ true, false }", "{ true, true }"),
            ("passed &= cases::recover(enabled, nullptr);", ""),
            ("passed &= cases::recover(enabled, &empty);", "passed = passed && cases::recover(enabled, &empty);"),
            ("cases::recover(enabled, &populated)", "cases::recover(enabled, &empty)"),
            ("{ cases::b, f::west_child }, { cases::b, f::east_child }", "{ cases::b, f::east_child }"),
            ("{ { cases::a, cases::b }, 3 }", "{ { cases::a, cases::b }, 2 }"),
        )

    def test_donor_uses_opposite_switches_and_owns_the_ordered_unload_proof(self):
        def verify(source):
            require_order(
                body(source, "inline std::optional<Saved> unload("),
                """const CellLinkPlan plan{ refs->entry, { input::reference_id, field, LinkRequirement::Required },
                    { { refs->source, refs->target } } };
                auto rows = input::seeds(ComponentSwitch{ !enabled });
                rows.front().rows.front().activation = ComponentSwitch{ enabled };
                const auto epoch = level.prepare_linked(draft, { f::west, f::east }, rows, plan, initial);
                if (!epoch || !level.publish(epoch) || !level.world()) { return std::nullopt; }""",
                """const auto source = level.world()->find(f::west_child), target = level.world()->find(f::east_child);
                const auto resident = level.capture();
                if (!resident || resident->components != rows || !level.world()->alive(source) ||
                    !input::target_matches(level, target) || !level.deactivate_for_resume_with_links(f::west, &input::opaque)) {
                    return std::nullopt;
                }""",
                """const auto east_only = level.capture();
                if (!east_only || !east_only->components.empty() || level.world()->alive(source) ||
                    !level.world()->alive(target) || !level.deactivate_for_resume_with_links(f::east)) { return std::nullopt; }
                const auto dormant = level.capture();
                const auto proof = level.capture_resume();
                if (!proof || proof->tick() != 7 || !dormant || !dormant->records.empty() || !dormant->components.empty() ||
                    dormant->retired_ids != std::vector<StableId>{ f::west_root, f::west_child, f::east_root, f::east_child } ||
                    level.world()->alive(target)) { return std::nullopt; }
                return Saved{ *proof, *resident, *east_only, *dormant, source, target };""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("input::seeds(ComponentSwitch{ !enabled })", "input::seeds(ComponentSwitch{ enabled })"),
            ("rows.front().rows.front().activation = ComponentSwitch{ enabled };", ""),
            ("level.prepare_linked(draft, { f::west, f::east }, rows, plan, initial)",
             "level.prepare_linked(draft, { f::west, f::east }, rows, plan, nullptr)"),
            ("deactivate_for_resume_with_links(f::west, &input::opaque)",
             "deactivate_for_resume_with_links(f::west, &input::reference_id)"),
            ("!level.deactivate_for_resume_with_links(f::east)", "!level.deactivate_for_resume_with_links(f::west)"),
            ("dormant->retired_ids != std::vector<StableId>{ f::west_root, f::west_child, f::east_root, f::east_child }",
             "dormant->retired_ids.size() != 4"),
            ("Saved{ *proof, *resident, *east_only, *dormant, source, target }",
             "Saved{ *proof, *resident, *dormant, *east_only, source, target }"),
        )

        def verify_inputs(source):
            require_order(
                source,
                'TypeDescriptor reference_id{ 41, "deferred.target", 1, ValueKind::StableId };',
                'TypeDescriptor opaque{ 42, "deferred.number", 1, ValueKind::StableId };',
            )
            self.assertEqual(body(source, "inline ComponentSnapshot seeds(ComponentSwitch number = ComponentSwitch{ false })"), compact("""
                return {
                    { reference_id, { { f::west_child, StableId{ 13 } } } },
                    { opaque, { { f::west_child, StableId{ 13 }, number } } },
                };
            """))

        self.check_mutations(
            NATIVE / "cell_link_inputs.h", verify_inputs,
            ('opaque{ 42, "deferred.number"', 'opaque{ 41, "deferred.number"'),
            ("{ opaque, { { f::west_child, StableId{ 13 }, number } } }",
             "{ opaque, { { f::west_child, StableId{ 11 }, number } } }"),
        )

    def test_early_west_refusal_preserves_dormant_state_and_cancels_exact_request(self):
        def verify(source):
            require_order(
                body(source, "inline bool recover("),
                """const auto saved = unload(enabled, initial);
                TypeRegistry types;
                auto clock = FixedStep::from_completed(10, 2, 7);
                const auto refs = input::endpoints(documents::Draft(f::fixture_scene(), f::west_root));""",
                """const CellLinkPlan expected{ refs->entry, { input::reference_id, field, LinkRequirement::Required },
                    { { refs->source, refs->target } } };
                const auto *policy = initial ? &initial->policy : nullptr;
                const bool populated = initial && !initial->seeds.empty();
                if (populated) {
                    const TagPolicy short_budget{ { a, b }, 2 };
                    if (level.prepare_resume_linked(saved->proof, expected, &short_budget)) { return false; }
                }
                const auto epoch = level.prepare_resume_linked(saved->proof, expected, policy);
                if (!epoch || epoch == saved->source.epoch || !level.publish(epoch) || !level.world() || !level.cells() ||
                    level.world()->epoch() != epoch || level.capture() != saved->dormant || !level.capture_resume() ||
                    (level.tags() != nullptr) != (policy != nullptr)) { return false; }""",
                """auto counts = revisions();
                const f::Observation before(world);
                const auto unchanged = [&]() {
                    return before.matches(world) && level.capture() == saved->dormant && revisions() == counts &&
                        !cells.active(f::west) && !cells.active(f::east) && clock->begun() == 7 && clock->completed() == 7;
                };
                const auto early = cells.prepare(f::west);
                if (!early || level.capture_resume() ||
                    level.activate_for_resume_with_links(epoch, f::west, early, &input::opaque) ||
                    !unchanged() || !cells.cancel(early) || !unchanged() || !level.capture_resume()) { return false; }""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("short_budget{ { a, b }, 2 }", "short_budget{ { a, b }, 3 }"),
            ("if (level.prepare_resume_linked(saved->proof, expected, &short_budget))", "if (false)"),
            ("epoch == saved->source.epoch", "epoch != saved->source.epoch"),
            ("before.matches(world) && level.capture() == saved->dormant", "level.capture() == saved->dormant"),
            ("level.capture() == saved->dormant && revisions() == counts", "level.capture() == saved->dormant"),
            ("if (!early || level.capture_resume() || level.activate_for_resume_with_links(epoch, f::west, early, &input::opaque) ||",
             "if (!early || level.capture_resume() || level.activate_for_resume_with_links(epoch, f::west, early, &input::reference_id) ||"),
            ("!unchanged() || !cells.cancel(early) || !unchanged()", "!cells.cancel(early) || !unchanged()"),
            ("!cells.cancel(early) || !unchanged()", "!cells.cancel(early)"),
            ("!cells.cancel(early)", "!cells.cancel(cells.prepare(f::east))"),
        )

    def test_east_then_west_recovery_keeps_capacity_and_rejects_wrong_descriptor(self):
        def verify(source):
            require_order(
                body(source, "inline bool recover("),
                """const auto east = cells.prepare(f::east);
                if (!east || !level.activate_for_resume_with_links(epoch, f::east, east) || level.capture() != saved->east_only ||
                    !level.capture_resume() || cells.active(f::west) || !f::owns(cells, f::east_child, f::east_root, f::east)) {
                    return false;
                }""",
                """const auto target = world.find(f::east_child);
                if (populated) {
                    ++counts[0];
                    ++counts[2];
                    if (!tags || tags->size() != 1 || !tags->contains(target, b) || level.set_tag(target, a, true)) {
                        return false;
                    }
                }
                if (revisions() != counts || level.capture() != saved->east_only || !world.alive(target)) { return false; }
                const auto west = cells.prepare(f::west);
                if (!west || west == early || level.activate_for_resume_with_links(epoch, f::west, early, &input::opaque) ||
                    level.activate_for_resume_with_links(epoch, f::west, west, &input::reference_id) ||
                    level.capture() != saved->east_only || revisions() != counts ||
                    !level.activate_for_resume_with_links(epoch, f::west, west, &input::opaque)) { return false; }""",
                """const auto source = world.find(f::west_child);
                if (populated) {
                    counts[0] += 2;
                    ++counts[1];
                    ++counts[2];
                    if (!tags || tags->size() != 3 || !tags->contains(source, a) ||
                        !tags->contains(source, b) || !tags->contains(target, b)) { return false; }
                }""",
                """const auto selected = enabled ? CellLinkResult{ target } : CellLinkResult{ CellLinkFailure::Disabled };
                return store && world.alive(source) && !world.alive(saved->source) &&
                    input::fresh_target(level, saved->target, target, epoch) &&
                    f::owns(cells, f::west_child, f::west_root, f::west) && world.id(world.parent(source)) == f::west_root &&
                    store->activation(source, input::reference_id.id) == ComponentSwitch{ enabled } &&
                    store->activation(source, input::opaque.id) == ComponentSwitch{ !enabled } &&
                    level.resolve_link(source, input::reference_id.id, field) == selected &&
                    level.resolve_link(source, input::opaque.id, field) == CellLinkResult{ CellLinkFailure::BindingMismatch } &&
                    level.capture() == saved->resident && level.capture_resume() && revisions() == counts &&
                    clock->begun() == 7 && clock->completed() == 7;""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("const auto east = cells.prepare(f::east);", "const auto east = cells.prepare(f::west);"),
            ("|| level.set_tag(target, a, true)", ""),
            ("if (!west || west == early || level.activate_for_resume_with_links(epoch, f::west, early, &input::opaque) ||",
             "if (!west || west == early ||"),
            ("level.activate_for_resume_with_links(epoch, f::west, west, &input::reference_id)",
             "level.activate_for_resume_with_links(epoch, f::west, west, &input::opaque)"),
            ("!level.activate_for_resume_with_links(epoch, f::west, west, &input::opaque)",
             "!level.activate_for_resume_with_links(epoch, f::west, west, &input::reference_id)"),
            ("counts[0] += 2;", "++counts[0];"),
            ("input::fresh_target(level, saved->target, target, epoch)", "world.alive(target)"),
            ("store->activation(source, input::opaque.id) == ComponentSwitch{ !enabled }",
             "store->activation(source, input::opaque.id) == ComponentSwitch{ enabled }"),
            ("CellLinkResult{ CellLinkFailure::Disabled }", "CellLinkResult{ target }"),
            ("CellLinkFailure::BindingMismatch", "CellLinkFailure::Disabled"),
        )

    def test_reentered_source_refuses_donor_handle_and_resolves_fresh_handle(self):
        old_lookup = "level.resolve_link(saved->source, input::reference_id.id, field)"
        old_guard = f"if ({old_lookup} != CellLinkResult{{ CellLinkFailure::InvalidSource }}) {{ return false; }}"
        fresh_lookup = "level.resolve_link(source, input::reference_id.id, field) == selected"

        def verify(source):
            require_order(
                body(source, "inline std::optional<Saved> unload("),
                "const auto source = level.world()->find(f::west_child), target = level.world()->find(f::east_child);",
                "return Saved{ *proof, *resident, *east_only, *dormant, source, target };",
            )
            require_order(
                body(source, "inline bool recover("),
                "const auto saved = unload(enabled, initial);",
                "const auto epoch = level.prepare_resume_linked(saved->proof, expected, policy);",
                "if (!epoch || epoch == saved->source.epoch || !level.publish(epoch) || !level.world() || !level.cells() ||",
                "const auto &world = *level.world(); auto &cells = *level.cells();",
                """!level.activate_for_resume_with_links(epoch, f::west, west, &input::opaque)) {
                    return false;
                }
                const auto source = world.find(f::west_child);
                if (populated) {
                    counts[0] += 2;
                    ++counts[1];
                    ++counts[2];
                    if (!tags || tags->size() != 3 || !tags->contains(source, a) ||
                        !tags->contains(source, b) || !tags->contains(target, b)) { return false; }
                }""" + old_guard + "const f::Observation restored(world);",
                """const auto selected = enabled ? CellLinkResult{ target } : CellLinkResult{ CellLinkFailure::Disabled };
                return store && world.alive(source) && !world.alive(saved->source) &&""",
                fresh_lookup + " &&",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("const auto source = level.world()->find(f::west_child), target",
             "const auto source = level.world()->find(f::east_child), target"),
            ("return Saved{ *proof, *resident, *east_only, *dormant, source, target };",
             "return Saved{ *proof, *resident, *east_only, *dormant, target, source };"),
            (" || epoch == saved->source.epoch", ""),
            ("const auto source = world.find(f::west_child);", "const auto source = saved->source;"),
            (old_guard, ""),
            (old_guard, "if (enabled) { " + old_guard + " }"),
            (old_lookup, "level.resolve_link(source, input::reference_id.id, field)"),
            (old_lookup, "level.resolve_link(saved->source, input::opaque.id, field)"),
            (old_lookup, "level.resolve_link(saved->source, input::reference_id.id, documents::Field{})"),
            ("!= CellLinkResult{ CellLinkFailure::InvalidSource }",
             "!= CellLinkResult{ CellLinkFailure::BindingMismatch }"),
            (fresh_lookup, "level.resolve_link(saved->source, input::reference_id.id, field) == selected"),
            (fresh_lookup + " &&", ""),
        )

    def test_reentered_required_source_protects_east_with_either_switch(self):
        def verify(source):
            route = body(source, "inline bool recover(")
            self.assertNotIn("returntrue;", route)
            require_order(
                route,
                """const auto early = cells.prepare(f::west);
                if (!early || level.capture_resume() ||
                    level.activate_for_resume_with_links(epoch, f::west, early, &input::opaque) ||
                    !unchanged() || !cells.cancel(early) || !unchanged() || !level.capture_resume()) { return false; }""",
                """const auto west = cells.prepare(f::west);
                if (!west || west == early || level.activate_for_resume_with_links(epoch, f::west, early, &input::opaque) ||
                    level.activate_for_resume_with_links(epoch, f::west, west, &input::reference_id) ||
                    level.capture() != saved->east_only || revisions() != counts ||
                    !level.activate_for_resume_with_links(epoch, f::west, west, &input::opaque)) { return false; }
                const auto source = world.find(f::west_child);""",
                """const f::Observation restored(world);
                const auto restored_proof = level.capture_resume();
                if (!restored_proof || restored_proof->tick() != 7 || level.capture() != saved->resident || revisions() != counts ||
                    !cells.active(f::west) || !cells.active(f::east) || level.deactivate_for_resume_with_links(f::east) ||
                    level.world() != &world || level.cells() != &cells || level.tags() != tags || !restored.matches(world)) {
                    return false;
                }
                const auto *store = level.components();""",
                """const auto selected = enabled ? CellLinkResult{ target } : CellLinkResult{ CellLinkFailure::Disabled };
                return store && world.alive(source) && !world.alive(saved->source) &&
                    input::fresh_target(level, saved->target, target, epoch)""",
                """store->activation(source, input::reference_id.id) == ComponentSwitch{ enabled } &&
                    store->activation(source, input::opaque.id) == ComponentSwitch{ !enabled } &&
                    level.resolve_link(source, input::reference_id.id, field) == selected""",
                """level.capture() == saved->resident && level.capture_resume() && revisions() == counts &&
                    clock->begun() == 7 && clock->completed() == 7;""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("|| !cells.active(f::east) || level.deactivate_for_resume_with_links(f::east)",
             "|| !cells.active(f::east) || level.deactivate_for_resume_with_links(f::west)"),
            ("|| level.deactivate_for_resume_with_links(f::east) || level.world() != &world",
             "|| (enabled && level.deactivate_for_resume_with_links(f::east)) || level.world() != &world"),
            ("|| level.deactivate_for_resume_with_links(f::east) || level.world() != &world",
             "|| level.world() != &world"),
            ("|| !cells.active(f::west) || !cells.active(f::east)", "|| !cells.active(f::east)"),
            ("!cells.cancel(early)", "!cells.cancel(cells.prepare(f::east))"),
            ("!west || west == early || level.activate_for_resume_with_links(epoch, f::west, early, &input::opaque)",
             "!west || west == early"),
            ("const f::Observation restored(world);", "const f::Observation restored = before;"),
            ("|| level.tags() != tags || !restored.matches(world)", "|| level.tags() != tags"),
            ("|| level.cells() != &cells", ""),
            ("!restored_proof || restored_proof->tick() != 7", "!restored_proof"),
            ("level.capture() != saved->resident || revisions() != counts", "revisions() != counts"),
            ("level.capture() == saved->resident && level.capture_resume() && revisions() == counts",
             "level.capture() == saved->resident && revisions() == counts"),
            ("world.alive(source) && !world.alive(saved->source)", "world.alive(source)"),
            ("input::fresh_target(level, saved->target, target, epoch)", "world.alive(target)"),
        )

        def verify_observation(source):
            require_order(
                body(source, "struct Observation"),
                """records(world.snapshot()), events(world.events()), epoch(world.epoch()), hash(world.state_hash()) {
                    for (const Record &record : records) { handles.push_back(world.find(record.id)); }
                }""",
                """if (records != world.snapshot() || events != world.events() || epoch != world.epoch() ||
                    hash != world.state_hash()) { return false; }
                for (std::size_t index = 0; index < records.size(); ++index) {
                    if (world.find(records[index].id) != handles[index] || !world.alive(handles[index])) { return false; }
                }""",
            )

        self.check_mutations(
            NATIVE / "cell_cases.h", verify_observation,
            ("|| events != world.events()", ""),
            ("|| epoch != world.epoch()", ""),
            ("world.find(records[index].id) != handles[index]", "world.find(records[index].id).slot != handles[index].slot"),
            ("|| !world.alive(handles[index])", ""),
        )


if __name__ == "__main__":
    unittest.main()
