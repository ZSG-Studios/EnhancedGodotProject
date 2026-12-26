"""Check that the persistent transfer fixture retains its source discriminators."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"


class PersistentTransferCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = compact((FIXTURES / "persistent_transfer_cases.h").read_text(encoding="utf-8"))
        cls.helper = compact((FIXTURES / "persistent_transfer_fixture.h").read_text(encoding="utf-8"))
        cls.links = compact((FIXTURES / "persistent_link_cases.h").read_text(encoding="utf-8"))

    def check_mutations(self, source, verify, *mutations):
        verify(source)
        for old, new in mutations:
            with self.subTest(mutation=old):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, compact(new), 1))

    def test_complete_wrong_parent_partial_and_cancel_paths_preserve_donor(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_persistent_transfer_cases()"), compact(
                "return egp::native_world_test::persistent_transfer_cases::selected_root_replacement();"))
            require_order(body(source, "inline bool selected_root_replacement()"),
                          "auto wrong = f::make_history(f::Layout::WrongParent);",
                          "const auto mismatch = f::bindings(*wrong);",
                          "return PersistentSelection{ { from.root, to.root }, "
                          "{ { from.left, to.left }, { from.right, to.right } }, { f::marker.id } };",
                          "return f::unchanged(*donor, publisher, *source, levels) && levels.world()->events() == events;",
                          "PersistentTransfer invalid(publisher, *source, *wrong, levels);",
                          'if (!check(!invalid.prepare(donor->ticket, select_tree(*mismatch), { f::cell }) && unchanged(), '
                          '"the second child has the same ID but belongs to the excluded root")) { return false; }',
                          "auto partial = selection; partial.members.pop_back();",
                          'if (!check(!transfer.prepare(donor->ticket, partial, { f::cell }) && unchanged(), '
                          '"omitting the second child cannot authorize a partial transfer")) { return false; }',
                          "const auto cancelled = transfer.prepare(donor->ticket, selection, { f::cell });",
                          "if (!check(cancelled && !transfer.resolve(cancelled) && unchanged() && transfer.cancel(cancelled) && "
                          '!transfer.publish(cancelled) && !transfer.resolve(cancelled) && unchanged(), '
                          '"cancel a valid hidden destination without touching the donor")) { return false; }')

        self.check_mutations(
            self.cases, verify,
            ("return egp::native_world_test::persistent_transfer_cases::selected_root_replacement();", "return true;"),
            ("{ from.right, to.right }", "{ from.left, to.left }"),
            ("select_tree(*mismatch)", "select_tree(*target)"),
            ("partial.members.pop_back();", ""),
            ("unchanged() && transfer.cancel(cancelled)", "transfer.cancel(cancelled)"),
            ("!transfer.publish(cancelled) && !transfer.resolve(cancelled) && unchanged()",
             "!transfer.publish(cancelled)"),
        )

    def test_changed_live_payload_and_unselected_destination_defaults(self):
        def verify(source):
            require_order(body(source, "inline bool selected_root_replacement()"),
                          "const auto stale = transfer.prepare(donor->ticket, selection, { f::cell });",
                          "stale && levels.components()->set_enabled(left, f::marker.id, false) == SwitchResult::Changed",
                          "changed && *changed != donor->checkpoint && levels.world()->events() == events && "
                          "!transfer.publish(stale) && !transfer.resolve(stale) && levels.capture() == changed && "
                          "publisher.resolve(*source, levels, donor->ticket) && levels.world()->find(f::left_id) == left && "
                          "levels.components()->set_enabled(left, f::marker.id, true) == SwitchResult::Changed && unchanged()",
                          "ticket && ticket != cancelled && ticket != stale && unchanged() && transfer.publish(ticket) && "
                          "!transfer.publish(ticket) && !publisher.resolve(*source, levels, donor->ticket)",
                          "live && f::replaced(*donor, *live, *target, f::Payload::Carried)",
                          "const auto ordinary = f::publish_donor(publisher, *source, levels);",
                          "AuthoringPublisher plain(*destination, levels); const auto ticket = plain.prepare({ f::cell });",
                          "ordinary && ticket && plain.publish(ticket)",
                          "plain.resolve(*destination, levels, ticket);",
                          "live && f::replaced(*ordinary, *live, *target, f::Payload::Defaults)")

        self.check_mutations(
            self.cases, verify,
            ("*changed != donor->checkpoint", "*changed == donor->checkpoint"),
            ("levels.capture() == changed", "levels.capture().has_value()"),
            ("!transfer.publish(stale) && !transfer.resolve(stale)", "!transfer.publish(stale)"),
            ("!transfer.publish(ticket) && !publisher.resolve(*source, levels, donor->ticket)",
             "!transfer.publish(ticket)"),
            ("plain.prepare({ f::cell });", "plain.prepare({ f::cell }, donor_seeds);"),
            ("*ordinary, *live, *target, f::Payload::Defaults", "*ordinary, *live, *target, f::Payload::Carried"),
        )

    def test_explicit_remap_preserves_scalars_and_maps_link_targets(self):
        def verify(source):
            require_order(body(source, "inline bool selected_root_replacement()"),
                          "{ { f::root(f::destination), 140 }, { f::left(f::destination), 170 }, "
                          "{ f::right(f::destination), 120 }, { f::excluded(f::destination), 90 } }",
                          "const PersistentSelection mapping{ { fresh->refs.root, *root }, "
                          "{ { fresh->refs.left, *left }, { fresh->refs.right, *right } }, { f::marker.id } };",
                          "const auto stale_target = transfer.prepare(fresh->ticket, mapping, { f::cell });",
                          "ticket && f::unchanged(*fresh, publisher, *source, levels) && transfer.publish(ticket)",
                          "const Snapshot rows{ { 90, 0, { -6, 0, 0 } }, { 120, 140, { 0, 0, 5 } }, "
                          "{ 140, 0, { 12, 0, 0 } }, { 170, 140, { 0, 3, 0 } } };",
                          "const ComponentSnapshot carried{ "
                          "{ f::marker, { { 120, StableId{ 303 }, ComponentSwitch{ false } }, { 140, StableId{ 101 } }, "
                          "{ 170, StableId{ 212 } } } }, "
                          "{ f::link, { { 120, StableId{ 170 } }, { 140, StableId{ 120 } } } }, };",
                          "live && image && image->records == rows && image->components == carried && "
                          "levels.world() && levels.world()->epoch() == ticket && ticket != fresh->ticket",
                          "for (const auto old : fresh->handles)",
                          "!levels.world()->alive(old)",
                          "return check(resolves(*root) && resolves(*left) && resolves(*right),")

        self.check_mutations(
            self.cases, verify,
            ("{ f::left(f::destination), 170 }", "{ f::left(f::destination), 70 }"),
            ("{ { fresh->refs.left, *left }, { fresh->refs.right, *right } }, { f::marker.id }",
             "{ { fresh->refs.left, *left }, { fresh->refs.right, *right } }, { f::marker.id, f::link.id }"),
            ("{ 120, StableId{ 303 }, ComponentSwitch{ false } }",
             "{ 120, StableId{ 303 }, ComponentSwitch{ true } }"),
            ("{ 170, StableId{ 212 } }", "{ 170, StableId{ 170 } }"),
            ("{ f::link, { { 120, StableId{ 170 } }, { 140, StableId{ 120 } } } }",
             "{ f::link, { { 120, StableId{ 70 } }, { 140, StableId{ 20 } } } }"),
            (" && image->components == carried", ""),
            ("resolves(*root) && resolves(*left) && resolves(*right)", "resolves(*root) && resolves(*left)"),
        )

    def test_nested_wrong_parent_keeps_cardinality_and_donor(self):
        def verify(source):
            require_order(body(source, "inline bool selected_root_replacement()"),
                          "const Key nested_right{ f::destination, { Placement{ 10 }, Placement{ 20 } }, Object{ 3 } };",
                          "{ nested_right, 20 }, { f::excluded(f::destination), 90 }",
                          "rows.front().parent = 70;",
                          "draft && draft->activation_snapshot() == rows",
                          "const auto right_ref = capture_authoring_reference(tree, nested_right);",
                          "root_ref && left_ref && right_ref && excluded_ref",
                          "LevelTransition probe(types, clock); AuthoringPublisher ordinary(nested_host, probe);",
                          "admission && ordinary.publish(admission) && probe.world() && probe.cells() && "
                          "probe.world()->snapshot() == rows && "
                          "probe.world()->parent(probe.world()->find(20)) == probe.world()->find(70)",
                          "const auto receipt = ordinary.resolve(nested_host, probe, admission);",
                          "member->placed_root != placed",
                          "resolve_authoring_reference(nested_host, ref, *view) == ReferenceDecision::Resolved",
                          "owns(refs.root, 40, 40) && owns(refs.left, 70, 40) && owns(refs.right, 20, 40) && "
                          "owns(refs.excluded, 90, 90) && unchanged()",
                          "PersistentTransfer edge(publisher, *source, nested_host, levels);",
                          'if (!check(!edge.prepare(donor->ticket, select_tree(refs), { f::cell }) && unchanged(), '
                          '"reject a changed immediate parent despite complete one-to-one membership")) { return false; }')

        self.check_mutations(
            self.cases, verify,
            ("admission && ordinary.publish(admission) && probe.world()", "admission && probe.world()"),
            ("probe.world()->parent(probe.world()->find(20)) == probe.world()->find(70)",
             "probe.world()->parent(probe.world()->find(20)) == probe.world()->find(40)"),
            ("owns(refs.right, 20, 40) &&", ""),
            ("!edge.prepare(donor->ticket, select_tree(refs), { f::cell })",
             "!edge.prepare(donor->ticket, select_tree(*target), { f::cell })"),
            ("!edge.prepare(donor->ticket, select_tree(refs), { f::cell }) && unchanged()",
             "!edge.prepare(donor->ticket, select_tree(refs), { f::cell })"),
        )

    def test_stale_destination_undo_refuses_then_same_owner_retries(self):
        def verify(source):
            require_order(body(source, "inline bool selected_root_replacement()"),
                          "const auto revision = remapped.revision(); const auto pin = remapped.current().scene().entry;",
                          "const auto stale_target = transfer.prepare(fresh->ticket, mapping, { f::cell });",
                          "return f::unchanged(*fresh, publisher, *source, levels) && levels.world()->events() == donor_events && "
                          "!transfer.resolve(stale_target) && levels.world()->find(120) == Handle{} && "
                          "levels.world()->find(140) == Handle{} && levels.world()->find(170) == Handle{};",
                          'stale_target && hidden() && remapped.commit(revision, { Rename{ pin, Object{ 1 }, "Travel probe" } }) && '
                          "remapped.current().scene().entry.revision == pin.revision + 1 && "
                          'remapped.current().scene().definitions.front().nodes.front().label == "Travel probe" && hidden()',
                          "remapped.undo(remapped.revision()) && remapped.revision() == revision + 2 && "
                          "remapped.current().scene().entry.doc == pin.doc && "
                          "remapped.current().scene().entry.revision == pin.revision && "
                          'remapped.current().scene().definitions.front().nodes.front().label == "Traveller" && hidden() && '
                          "!transfer.publish(stale_target) && !transfer.cancel(stale_target) && hidden()",
                          "const auto ticket = transfer.prepare(fresh->ticket, mapping, { f::cell });",
                          "ticket != stale_target && !transfer.resolve(ticket) && "
                          "ticket && f::unchanged(*fresh, publisher, *source, levels) && transfer.publish(ticket)",
                          "live->revision == revision + 2 && !transfer.resolve(stale_target)")

        self.check_mutations(
            self.cases, verify,
            ('remapped.commit(revision, { Rename{ pin, Object{ 1 }, "Travel probe" } }) &&', ""),
            (" && remapped.revision() == revision + 2", ""),
            ("!transfer.publish(stale_target) &&", ""),
            ("!transfer.cancel(stale_target) &&", ""),
            ("ticket != stale_target &&", ""),
            ("live->revision == revision + 2 &&", ""),
        )

    def test_nested_link_result_is_required_before_primary_setup(self):
        def verify(source):
            self.assertIn(compact('#include "persistent_link_cases.h"'), source)
            selected = body(source, "inline bool selected_root_replacement()")
            self.assertEqual(selected.count("::run_persistent_link_cases()"), 1)
            require_order(selected,
                          'if (!check(::run_persistent_link_cases(), "required link boundary")) { return false; }',
                          "TypeRegistry types;", "auto source = f::make_history(f::Layout::Donor);")

        self.check_mutations(
            self.cases, verify,
            ('#include "persistent_link_cases.h"', ""),
            ('if (!check(::run_persistent_link_cases(), "required link boundary")) { return false; }', ""),
            ('if (!check(::run_persistent_link_cases(), "required link boundary")) { return false; }',
             'check(::run_persistent_link_cases(), "required link boundary");'),
            ('"required link boundary")) { return false; }', '"required link boundary")) { return true; }'),
        )

    def test_nested_abandonment_result_is_required_after_link(self):
        include = '#include "transfer_abandon_cases.h"'
        link_gate = 'if (!check(::run_persistent_link_cases(), "required link boundary")) { return false; }'
        abandon_gate = 'if (!check(::run_transfer_abandon_cases(), "transfer abandonment")) { return false; }'
        logging_helper = r"""
            const auto check = [](bool ok, const char *detail) {
                if (!ok) {
                    std::cerr << "native_world persistent transfer: " << detail << '\n';
                }
                return ok;
            };
        """
        setup = """
            TypeRegistry types;
            FixedStep clock(10, 1);
            LevelTransition levels(types, clock);
            auto source = f::make_history(f::Layout::Donor);
            auto destination = f::make_history(f::Layout::Destination);
            auto wrong = f::make_history(f::Layout::WrongParent);
            if (!check(f::register_types(types) && source && destination && wrong, "build three authored histories")) {
                return false;
            }
        """

        def verify(source):
            self.assertEqual(source.count(compact(include)), 1)
            selected = body(source, "inline bool selected_root_replacement()")
            self.assertEqual(selected.count("::run_transfer_abandon_cases()"), 1)
            prefix = compact(logging_helper + link_gate + abandon_gate + setup)
            self.assertTrue(selected.startswith(prefix), "transfer prefix must reach both gates and setup")

        self.check_mutations(
            self.cases, verify,
            (include, ""),
            (abandon_gate, ""),
            (abandon_gate, 'check(::run_transfer_abandon_cases(), "transfer abandonment");'),
            (abandon_gate, abandon_gate.replace("return false;", "return true;")),
            (link_gate + abandon_gate, abandon_gate + link_gate),
            (abandon_gate, abandon_gate + abandon_gate),
            (logging_helper + link_gate, logging_helper + "return true;" + link_gate),
            ("TypeRegistry types; FixedStep clock(10, 1);",
             "TypeRegistry types; return true; FixedStep clock(10, 1);"),
        )

    def test_required_link_refusal_repair_and_scalar_classification(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_persistent_link_cases()"), compact(
                "return egp::native_world_test::persistent_link_cases::required_link_boundary();"))
            require_order(body(source, "inline bool required_link_boundary()"),
                          "return store.remove(root, f::link.id) && store.insert(root, f::link.id, id) && "
                          "store.find(root, f::link.id) == ComponentValue{ id };",
                          "if (!levels.world()->alive(levels.world()->find(from.excluded.id)) || "
                          "!set_link(from.excluded.id)) { return false; }",
                          "edited && *edited != donor->checkpoint && !transfer.prepare(donor->ticket, selection, { f::cell }) && "
                          "publisher.resolve(*source, levels, donor->ticket) && levels.capture() == edited && "
                          "levels.world()->events() == events",
                          "for (const auto handle : donor->handles) { if (!levels.world()->alive(handle)) { return false; } }",
                          "if (!set_link(from.right.id) || !unchanged()) { return false; }",
                          "const auto repaired = transfer.prepare(donor->ticket, selection, { f::cell });",
                          "if (!repaired || !transfer.cancel(repaired) || transfer.resolve(repaired) || !unchanged()) "
                          "{ return false; }",
                          "auto unclassified = selection; unclassified.scalar_types.clear();",
                          "!transfer.prepare(donor->ticket, unclassified, { f::cell }) && unchanged()",
                          "const auto ticket = transfer.prepare(donor->ticket, selection, { f::cell });",
                          "if (!ticket || ticket == repaired || !unchanged() || !transfer.publish(ticket)) { return false; }",
                          "return live && f::replaced(*donor, *live, *target, f::Payload::Carried);")

        self.check_mutations(
            self.links, verify,
            ("!levels.world()->alive(levels.world()->find(from.excluded.id)) ||", ""),
            ("!set_link(from.excluded.id)", "!set_link(from.right.id)"),
            (" && levels.capture() == edited", ""),
            ("!set_link(from.right.id) ||", ""),
            ("unclassified.scalar_types.clear();", ""),
            ("!transfer.prepare(donor->ticket, unclassified, { f::cell })",
             "!transfer.prepare(donor->ticket, selection, { f::cell })"),
        )

    def test_donor_helper_checks_identity_live_edit_and_absent_defaults(self):
        def verify(source):
            require_order(body(source, "inline std::unique_ptr<History> make_history("),
                          "const Object other_parent = layout == Layout::WrongParent ? Object{ 2 } : Object{ 1 };",
                          "{ Placement{ 20 }, prefab, other_parent, cell }",
                          "{ right(host), right_id }",
                          "draft->activation_snapshot() != expected_rows(layout)")
            require_order(body(source, "inline ComponentSnapshot expected_components("),
                          "if (payload == Payload::Defaults) { return {}; }",
                          "payload == Payload::Seed ? StableId{ 202 } : StableId{ 212 }",
                          "{ link, { { 20, StableId{ 70 } }, { 40, StableId{ 20 } } } }",
                          "if (payload != Payload::Carried) { result.front().rows.push_back({ 90, StableId{ 909 } }); }")
            require_order(body(source, "inline bool matches("),
                          "image->records != expected_rows(layout) || image->components != expected_components(payload)",
                          "owns(refs.right, 20, wrong ? 90 : 40, wrong ? 0 : 1)",
                          "!store->find(world->find(excluded_id), marker.id)")
            require_order(body(source, "inline std::optional<Donor> publish_donor("),
                          "publisher.prepare({ cell }, seeds)", "!publisher.publish(ticket)",
                          "!matches(*live, *refs, Layout::Donor, Payload::Seed)",
                          "!store.remove(child, marker.id) || !store.insert(child, marker.id, StableId{ 212 }) || "
                          "store.set_enabled(world.find(right_id), marker.id, false) != SwitchResult::Changed || "
                          "!matches(*live, *refs, Layout::Donor, Payload::Live)",
                          "const auto image = levels.capture();",
                          "return Donor{ ticket, *refs, { world.find(root_id), child, world.find(right_id), "
                          "world.find(excluded_id) }, *image };")
            require_order(body(source, "inline bool unchanged("),
                          "publisher.resolve(history, levels, donor.ticket)",
                          "levels.capture() != donor.checkpoint || !matches(*live, donor.refs, Layout::Donor, Payload::Live)",
                          "if (!levels.world()->alive(handle)) { return false; }")
            require_order(body(source, "inline bool replaced("),
                          "live.ticket == donor.ticket || !matches(live, refs, Layout::Destination, payload)",
                          "if (live.levels.world()->alive(handle)) { return false; }")

        self.check_mutations(
            self.helper, verify,
            ("layout == Layout::WrongParent ? Object{ 2 } : Object{ 1 }", "Object{ 1 }"),
            ("if (payload == Payload::Defaults) { return {}; }", ""),
            ("if (payload != Payload::Carried)", "if (true)"),
            ("!store.insert(child, marker.id, StableId{ 212 })", "!store.insert(child, marker.id, StableId{ 202 })"),
            ("store.set_enabled(world.find(right_id), marker.id, false)",
             "store.set_enabled(world.find(right_id), marker.id, true)"),
            (" || image->components != expected_components(payload)", ""),
            ("levels.capture() != donor.checkpoint ||", ""),
            ("live.ticket == donor.ticket ||", ""),
            ("if (live.levels.world()->alive(handle)) { return false; }", ""),
        )
