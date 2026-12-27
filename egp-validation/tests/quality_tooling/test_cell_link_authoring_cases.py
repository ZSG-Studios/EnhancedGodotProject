"""Portable source controls for deferred cell authoring selection."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
FIXTURE = NATIVE / "cell_link_authoring_cases.h"


class CellLinkAuthoringCasesTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(path=path.name, mutation=original):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_public_key_distinguishes_live_sibling_and_refreshes_panel(self):
        def verify(source):
            self.assertIn('#include"authoring_selection_cases.h"', source)
            self.assertEqual(body(source, "inline bool run_cell_link_authoring_cases()"), compact("""
                return egp::native_world_test::cell_link_authoring_cases::deferred_selection();
            """))
            route = body(source, "inline bool deferred_selection()")
            require_order(
                route,
                """History host{ Draft(f::fixture_scene(), f::west_root) };
                LevelTransition levels(types, clock);
                AuthoringPublisher publisher(host, levels);
                AuthoringSelection panel(host);
                const Key key{ f::instance, { Placement{ 2 } }, Object{ 2 } };
                const auto target = capture_authoring_reference(host.current(), key);
                if (!target || target->id != f::east_child || target->cell != f::east) { return false; }""",
                """const auto issued = publisher.prepare({ f::west, f::east }, seeds);
                if (!issued || !publisher.publish(issued) || !levels.world() || !levels.cells() || !levels.components() ||
                    !select_read_only(panel, publisher, host, levels, issued, *target, {}, Decision::Resolved)) {
                    return false;
                }""",
                """const auto current = world.find(target->id);
                auto sibling_key = *target;
                sibling_key.key.path = { Placement{ 1 } };
                if (!survives() || levels.capture() != resident || world.alive(original) || !world.alive(current) ||
                    current == original || !f::owns(cells, target->id, f::east_root, f::east) ||
                    store.find(current, marker.id) != ComponentValue{ StableId{ 92 } } ||
                    store.activation(current, marker.id) != ComponentSwitch{ false } ||
                    !select_read_only(panel, publisher, host, levels, issued, sibling_key, prior, Decision::Unavailable) ||
                    !select_read_only(panel, publisher, host, levels, issued, *target, prior, Decision::Resolved)) {
                    return false;
                }""",
            )
            self.assertTrue(route.endswith(compact("""
                const auto fresh = panel.current();
                return fresh && fresh != prior && fresh->row.id == target->id && fresh->row.membership.cell == f::east &&
                    !(fresh->target.key < key) && !(key < fresh->target.key);
            """)))

        self.check_mutations(
            FIXTURE, verify,
            ("return egp::native_world_test::cell_link_authoring_cases::deferred_selection();", "return true;"),
            ("Placement{ 2 }", "Placement{ 1 }"),
            ("target->id != f::east_child", "target->id != f::west_child"),
            ("sibling_key.key.path = { Placement{ 1 } };", "sibling_key.key.path = { Placement{ 2 } };"),
            ("sibling_key.key.path = { Placement{ 1 } };",
             "sibling_key.key.path = { Placement{ 1 } }; sibling_key.id = f::west_child;"),
            ("sibling_key, prior, Decision::Unavailable", "sibling_key, prior, Decision::Resolved"),
            ("|| world.alive(original) || !world.alive(current)", "|| !world.alive(current)"),
            ("|| store.activation(current, marker.id) != ComponentSwitch{ false }", ""),
            ("|| store.find(current, marker.id) != ComponentValue{ StableId{ 92 } }",
             "|| !store.find(current, marker.id)"),
            ("const auto fresh = panel.current();", "const auto fresh = prior;"),
            ("fresh && fresh != prior", "fresh && fresh == prior"),
            ("&& !(key < fresh->target.key)", ""),
        )

    def test_absence_is_fresh_and_cancelled_or_wrong_descriptor_requests_refuse(self):
        def verify(source):
            require_order(
                body(source, "inline bool deferred_selection()"),
                """const TypeDescriptor marker{ 10, "deferred.marker", 1, ValueKind::StableId };
                const TypeDescriptor reference_id{ 41, "deferred.target", 1, ValueKind::StableId };
                const TypeDescriptor opaque{ 42, "deferred.number", 1, ValueKind::StableId };""",
                """const ComponentSnapshot seeds{
                    { marker, { { f::east_child, StableId{ 92 }, ComponentSwitch{ false } } } },
                    { reference_id, { { f::west_child, target->id } } },
                    { opaque, { { f::west_child, target->id } } },
                };""",
                """const auto survives = [&]() {
                    return world.epoch() == issued && world.alive(west) && world.find(f::west_child) == west &&
                        f::owns(cells, f::west_child, f::west_root, f::west) &&
                        store.find(west, reference_id.id) == ComponentValue{ target->id } &&
                        store.find(west, opaque.id) == ComponentValue{ target->id };
                };""",
                """!world.alive(original) || !survives() || !levels.deactivate_for_resume_with_scalar(f::east, marker)""",
                """const auto dormant = levels.capture();
                const f::Observation unloaded(world);
                const auto deferred = [&]() {
                    const ReferenceAvailabilityView absence{ host, host.revision(), *target, ReferenceAvailability::Unloaded };
                    return dormant && unloaded.matches(world) && levels.capture() == dormant && survives() &&
                        !cells.active(f::east) && !world.alive(original) && world.find(target->id) == Handle{} &&
                        !cells.member(target->id) && panel.current() == prior &&
                        select_read_only(panel, publisher, host, levels, issued, *target, prior, Decision::Unavailable) &&
                        select_read_only(panel, publisher, host, levels, issued, *target, prior, Decision::Unloaded, &absence);
                };
                if (!deferred()) { return false; }""",
                """const auto cancelled = cells.prepare(f::east);
                if (!cancelled || !deferred() || !cells.cancel(cancelled) || !deferred()) { return false; }
                const auto retry = cells.prepare(f::east);
                if (!retry || retry == cancelled ||
                    levels.activate_for_resume_with_scalar(issued, f::east, cancelled, marker) || !deferred() ||
                    levels.activate_for_resume_with_scalar(issued, f::east, retry, opaque) || !deferred() ||
                    !levels.activate_for_resume_with_scalar(issued, f::east, retry, marker)) { return false; }""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("world.find(f::west_child) == west", "world.find(f::west_child).slot == west.slot"),
            ("store.find(west, opaque.id) == ComponentValue{ target->id }",
             "store.find(west, opaque.id).has_value()"),
            ("absence{ host, host.revision(), *target, ReferenceAvailability::Unloaded }",
             "absence{ host, host.revision() - 1, *target, ReferenceAvailability::Unloaded }"),
            ("&& panel.current() == prior", ""),
            ("select_read_only(panel, publisher, host, levels, issued, *target, prior, Decision::Unavailable) &&", ""),
            ("prior, Decision::Unloaded, &absence", "prior, Decision::Unloaded"),
            ("!cells.cancel(cancelled) || !deferred()", "!cells.cancel(cancelled)"),
            ("retry == cancelled ||", ""),
            ("levels.activate_for_resume_with_scalar(issued, f::east, cancelled, marker) || !deferred() ||", ""),
            ("f::east, retry, opaque) || !deferred()", "f::east, retry, marker) || !deferred()"),
            ("f::east, retry, opaque) || !deferred()", "f::east, retry, opaque)"),
            ("!levels.activate_for_resume_with_scalar(issued, f::east, retry, marker)",
             "!levels.activate_for_resume_with_scalar(issued, f::east, cancelled, marker)"),
        )

    def test_read_only_selection_witness_checks_panel_and_live_publication(self):
        def verify(source):
            require_order(
                body(source, "inline bool select_read_only("),
                """const auto prior = selection.current();
                const fixture::Observation before(*world);
                const auto checkpoint = levels.capture();""",
                """const auto result = selection.select_loaded(publisher, levels, ticket, reference, expected_prior, absence);
                const auto current = selection.current();
                const bool resolved = expected == AuthoringSelectionResult{ Decision::Resolved };
                return result == expected && (resolved ? current && current != prior : current == prior) &&
                    levels.world() == world && levels.cells() == cells && before.matches(*world) &&
                    checkpoint && levels.capture() == checkpoint && world->retired_ids() == retired""",
                """history.current().activation_snapshot() == records && history.current().revision() == draft_revision &&
                history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo;""",
            )

        self.check_mutations(
            NATIVE / "authoring_selection_cases.h", verify,
            ("ticket, reference, expected_prior, absence);", "ticket, reference, prior, nullptr);"),
            ("current != prior : current == prior", "current == prior : current == prior"),
            ("&& before.matches(*world)", ""),
            ("&& history.undo_count() == undo && history.redo_count() == redo", ""),
        )


if __name__ == "__main__":
    unittest.main()
