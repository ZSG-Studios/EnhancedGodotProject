"""Portable source controls for the trusted cell-link value fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
CASES = NATIVE / "cell_link_value_cases.h"
INPUTS = NATIVE / "cell_link_inputs.h"


class CellLinkValueCasesTests(unittest.TestCase):
    def check(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(file=path.name, mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                mutated = source.replace(needle, compact(after), 1)
                self.assertNotEqual(source, mutated)
                with self.assertRaises(AssertionError):
                    verify(mutated)

    def test_equal_payloads_use_distinct_types_and_a_real_sibling_path(self):
        def verify(source):
            require_order(source,
                          'TypeDescriptor reference_id{ 41, "deferred.target", 1, ValueKind::StableId };',
                          'TypeDescriptor opaque{ 42, "deferred.number", 1, ValueKind::StableId };')
            require_order(body(source, "bool register_types("),
                          "types.register_type(opaque) != RegistrationResult::Added",
                          "types.register_type(reference_id) != RegistrationResult::Added || !types.freeze()",
                          "return link && *link == reference_id && number && *number == opaque;")
            require_order(body(source, "std::optional<Endpoints> endpoints("), """
                const auto source = capture_authoring_reference(draft, Key{ f::instance, { Placement{ 1 } }, Object{ 2 } });
                const auto target = capture_authoring_reference(draft, Key{ f::instance, { Placement{ 2 } }, Object{ 2 } });
            """, """
                source->level != entry.doc || source->id != f::west_child || source->cell != f::west ||
                target->level != entry.doc || target->id != f::east_child || target->cell != f::east ||
                !west || west->placed_root != f::west_root || !east || east->placed_root != f::east_root
            """, """
                auto substituted = *target;
                substituted.key.path = source->key.path;
                if (draft.id(substituted.key) != f::west_child) { return std::nullopt; }
                return Endpoints{ entry, *source, *target, substituted };
            """)
            self.assertEqual(body(source, "ComponentSnapshot seeds(ComponentSwitch number = ComponentSwitch{ false })"),
                             compact("""
                return {
                    { reference_id, { { f::west_child, StableId{ 13 } } } },
                    { opaque, { { f::west_child, StableId{ 13 }, number } } },
                };
            """))
            require_order(body(source, "bool source_intact(LevelTransition &level, Handle source, "
                              "ComponentSwitch number = ComponentSwitch{ false })"), """
                store->find(source, reference_id.id) == ComponentValue{ StableId{ 13 } } &&
                store->activation(source, reference_id.id) == ComponentSwitch{ true } &&
                store->find(source, opaque.id) == ComponentValue{ StableId{ 13 } } &&
                store->activation(source, opaque.id) == number;
            """)

        self.check(INPUTS, verify,
                   ('opaque{ 42, "deferred.number"', 'opaque{ 41, "deferred.number"'),
                   ("{ Placement{ 2 } }, Object{ 2 }", "{ Placement{ 1 } }, Object{ 2 }"),
                   ("substituted.key.path = source->key.path;", "substituted.id = source->id;"),
                   ("draft.id(substituted.key) != f::west_child", "false"),
                   ("{ opaque, { { f::west_child, StableId{ 13 }, number } } }",
                    "{ opaque, { { f::west_child, StableId{ 11 }, number } } }"),
                   ("StableId{ 13 }, number", "StableId{ 13 }, ComponentSwitch{ false }"),
                   ("store->activation(source, opaque.id) == number", "true"))

    def test_publication_and_typed_lookup_require_each_negative_control(self):
        def verify(source):
            self.assertIn(compact("documents::Field target_field{ 73 };"), source)
            require_order(body(source, "bool exercise("),
                          "if (!input::register_types(types)) { return false; }",
                          "const CellLinkField schema{ input::reference_id, target_field, policy };",
                          """return CellLinkColumn::bind(publisher, host, levels, ticket, refs->entry, schema,
                              { { refs->source, target } });""", """
                const auto rows = input::seeds(number);
                const auto west_only = publisher.prepare({ f::west }, rows);
                if (!west_only || !publisher.publish(west_only) || !input::absent(levels, {}) ||
                    !input::source_intact(levels, levels.world()->find(f::west_child), number) ||
                    bind(west_only, refs->target)) { return false; }
                const auto issued = publisher.prepare({ f::west, f::east }, rows);
                if (!issued || !publisher.publish(issued) || !levels.world() || !levels.cells() || !levels.components() ||
                    bind(issued, refs->substituted)) { return false; }
                const auto column = bind(issued, refs->target);
                if (!column || column->declaration().requirement != policy || column->rows().size() != 1) { return false; }
            """, "return active.resolve(publisher, host, levels, owner, input::reference_id.id, target_field);", """
                const auto initial = resolve(*column, source);
                const auto *original = std::get_if<Handle>(&initial);
                if (!original || !input::target_matches(levels, *original) || !input::source_intact(levels, source, number) ||
                    column->resolve(publisher, host, levels, source, input::opaque.id, target_field) != CellLinkResult{ Failure::BindingMismatch } ||
                    column->resolve(publisher, host, levels, source, input::reference_id.id, documents::Field{ 74 }) != CellLinkResult{ Failure::BindingMismatch } ||
                    levels.components()->set_enabled(source, input::reference_id.id, false) != SwitchResult::Changed ||
                    resolve(*column, source) != CellLinkResult{ Failure::Disabled } ||
                    levels.components()->set_enabled(source, input::reference_id.id, true) != SwitchResult::Changed) {
                    return false;
                }
            """)

        self.check(CASES, verify,
                   ("target_field{ 73 }", "target_field{ 74 }"),
                   ("bind(west_only, refs->target)", "false"),
                   ("bind(issued, refs->substituted)", "false"),
                   ("column->declaration().requirement != policy", "false"),
                   ("!input::target_matches(levels, *original)", "false"),
                   ("input::opaque.id, target_field) != CellLinkResult{ Failure::BindingMismatch }",
                    "input::opaque.id, target_field) != CellLinkResult{ Failure::Disabled }"),
                   ("documents::Field{ 74 })", "target_field)"),
                   ("resolve(*column, source) != CellLinkResult{ Failure::Disabled }", "false"))

    def test_old_column_refuses_unpublished_receiver_with_valid_current_handle(self):
        def verify(source):
            require_order(body(source, "bool exercise("),
                          "const auto column = bind(issued, refs->target);", """
                {
                    const CellLinkPlan plan{ refs->entry, column->declaration(), column->rows() };
                    LevelTransition donor(types, clock);
                    const auto prepared = donor.prepare_linked(host.current(), { f::west, f::east }, rows, plan);
                    if (!prepared || !donor.publish(prepared)) { return false; }
                    const auto proof = donor.capture_resume();
                    LevelTransition receiver(types, clock);
                    documents::AuthoringPublisher receiver_publisher(host, receiver);
                    const auto restored = proof ? receiver.prepare_resume_linked(*proof, plan) : 0;
                    if (!restored || restored == prepared || restored == issued || !receiver.publish(restored) || !receiver.world()) {
                        return false;
                    }
                    const auto live = receiver.world()->find(f::west_child);
                    const auto destination = receiver.world()->find(f::east_child);
                    if (!input::source_intact(receiver, live, number) || !input::target_matches(receiver, destination) ||
                        receiver.resolve_link(live, input::reference_id.id, target_field) != CellLinkResult{ destination } ||
                        column->resolve(receiver_publisher, host, receiver, live, input::reference_id.id, target_field) !=
                            CellLinkResult{ Failure::BindingMismatch }) {
                        return false;
                    }
                }
                const auto missing =
            """)

        self.check(CASES, verify,
                   ("donor.prepare_linked(host.current(), { f::west, f::east }, rows, plan)",
                    "donor.prepare_linked(host.current(), { f::west }, rows, plan)"),
                   ("donor.capture_resume()", "levels.capture_resume()"),
                   ("receiver_publisher(host, receiver);", "receiver_publisher(host, levels);"),
                   ("receiver.prepare_resume_linked(*proof, plan)", "receiver.prepare_resume(*proof)"),
                   ("restored == prepared ||", ""),
                   ("restored == issued ||", ""),
                   ("!receiver.publish(restored)", "!receiver_publisher.publish(restored)"),
                   ("const auto live = receiver.world()->find(f::west_child);",
                    "const auto live = source;"),
                   ("!input::source_intact(receiver, live, number) ||", ""),
                   ("!input::target_matches(receiver, destination) ||", ""),
                   ("receiver.resolve_link(live, input::reference_id.id, target_field) != CellLinkResult{ destination } ||", ""),
                   ("receiver.resolve_link(live, input::reference_id.id, target_field) != CellLinkResult{ destination }",
                    "receiver.resolve_link(live, input::reference_id.id, target_field) != CellLinkResult{ live }"),
                   ("column->resolve(receiver_publisher, host, receiver, live, input::reference_id.id, target_field)",
                    "column->resolve(publisher, host, receiver, live, input::reference_id.id, target_field)"),
                   ("column->resolve(receiver_publisher, host, receiver, live, input::reference_id.id, target_field) !=",
                    "column->resolve(receiver_publisher, host, receiver, source, input::reference_id.id, target_field) !="),
                   ("""column->resolve(receiver_publisher, host, receiver, live, input::reference_id.id, target_field) !=
                       CellLinkResult{ Failure::BindingMismatch }""",
                    "false"),
                   ("""column->resolve(receiver_publisher, host, receiver, live, input::reference_id.id, target_field) !=
                       CellLinkResult{ Failure::BindingMismatch }""",
                    """column->resolve(receiver_publisher, host, receiver, live, input::reference_id.id, target_field) !=
                       CellLinkResult{ Failure::InvalidSource }"""))

    def test_unload_proof_and_cancellation_keep_required_and_deferred_distinct(self):
        def verify(source):
            require_order(body(source, "bool exercise("), """
                const auto missing = [&](Failure deferred) {
                    const auto expected = policy == LinkRequirement::Required ? Failure::RequiredMissing : deferred;
                    return input::absent(levels, { f::east_root, f::east_child }) && !levels.world()->alive(*original) &&
                        input::source_intact(levels, source, number) && resolve(*column, source) == CellLinkResult{ expected };
                };
                if (!levels.deactivate_for_resume(f::east) || !levels.capture_resume() || !missing(Failure::Unloaded)) {
                    return false;
                }
                const auto cancelled = levels.cells()->prepare(f::east);
                if (!cancelled || levels.capture_resume() || !missing(Failure::Missing) ||
                    !levels.cells()->cancel(cancelled) || !levels.capture_resume() || !missing(Failure::Unloaded)) {
                    return false;
                }
                const auto retry = levels.cells()->prepare(f::east);
                if (!retry || retry == cancelled || levels.cells()->activate(cancelled) || !levels.cells()->activate(retry)) {
                    return false;
                }
                const auto recovered = resolve(*column, source);
                const auto *current = std::get_if<Handle>(&recovered);
                if (!current || !input::fresh_target(levels, *original, *current, issued) ||
                    !input::source_intact(levels, source, number) || !levels.cells()->deactivate(f::east) ||
                    levels.capture_resume() || levels.world()->alive(*current) || !missing(Failure::Missing)) {
                    return false;
                }
            """)
            self.assertEqual(body(source, "bool run_cell_link_value_cases()"), compact("""
                using namespace egp;
                namespace cases = egp::native_world_test::cell_link_value_cases;
                const bool required = cases::exercise(LinkRequirement::Required, ComponentSwitch{ false });
                const bool deferred = cases::exercise(LinkRequirement::Deferred, ComponentSwitch{ false });
                const bool equal_enabled = cases::exercise(LinkRequirement::Deferred, ComponentSwitch{ true });
                return required && deferred && equal_enabled;
            """))

        self.check(CASES, verify,
                   ("? Failure::RequiredMissing : deferred", "? deferred : Failure::RequiredMissing"),
                   ("input::absent(levels, { f::east_root, f::east_child })", "input::absent(levels, {})"),
                   ("!levels.deactivate_for_resume(f::east)", "!levels.cells()->deactivate(f::east)"),
                   ("!cancelled || levels.capture_resume() || !missing(Failure::Missing)",
                    "!cancelled || !missing(Failure::Unloaded)"),
                   ("!levels.cells()->cancel(cancelled) || !levels.capture_resume() || !missing(Failure::Unloaded)",
                    "!levels.cells()->cancel(cancelled)"),
                   ("levels.cells()->activate(cancelled) || ", ""),
                   (" || !levels.cells()->activate(retry)", ""),
                   ("levels.world()->alive(*current) || !missing(Failure::Missing)",
                    "levels.world()->alive(*current) || !missing(Failure::Unloaded)"),
                   ("equal_enabled = cases::exercise(LinkRequirement::Deferred, ComponentSwitch{ true })",
                    "equal_enabled = cases::exercise(LinkRequirement::Deferred, ComponentSwitch{ false })"),
                   ("return required && deferred && equal_enabled;", "return required && deferred;"))

    def test_fresh_epoch_rebind_and_leaf_retirement_are_required(self):
        def verify(source):
            exercise = body(source, "bool exercise(")
            self.assertTrue(exercise.endswith(compact("""
                const auto next = publisher.prepare({ f::west, f::east }, rows);
                if (!next || next == issued || !publisher.publish(next) || !levels.world() || levels.world()->alive(source)) {
                    return false;
                }
                const auto owner = levels.world()->find(f::west_child);
                const auto rebound = bind(next, refs->target);
                if (!rebound || !input::source_intact(levels, owner, number) ||
                    resolve(*column, owner) != CellLinkResult{ Failure::BindingMismatch } ||
                    resolve(*rebound, source) != CellLinkResult{ Failure::InvalidSource }) { return false; }
                const auto fresh = resolve(*rebound, owner);
                const auto *target = std::get_if<Handle>(&fresh);
                if (!target || !input::fresh_target(levels, *current, *target, next) || levels.world()->alive(*original) ||
                    !levels.world()->destroy(*target) || !levels.cells()->active(f::east) ||
                    levels.world()->retired_ids() != std::vector<StableId>{ f::east_child } || levels.capture_resume()) {
                    return false;
                }
                const auto deleted = policy == LinkRequirement::Required ? Failure::RequiredMissing : Failure::Missing;
                return input::source_intact(levels, owner, number) && resolve(*rebound, owner) == CellLinkResult{ deleted };
            """)))
            self.assertEqual(exercise.count("returntrue;"), 0)

        self.check(CASES, verify,
                   ("next == issued || ", ""),
                   ("resolve(*column, owner)", "resolve(*column, source)"),
                   ("resolve(*rebound, source)", "resolve(*rebound, owner)"),
                   ("*current, *target, next", "*current, *target, issued"),
                   ("!levels.world()->destroy(*target) || ", ""),
                   ("!levels.cells()->active(f::east) || ", ""),
                   ("std::vector<StableId>{ f::east_child }", "std::vector<StableId>{ f::east_root }"),
                   ("? Failure::RequiredMissing : Failure::Missing", "? Failure::RequiredMissing : Failure::Unloaded"))

        def handles(source):
            require_order(body(source, "bool absent("),
                          "world->find(f::east_root) == Handle{} && world->find(f::east_child) == Handle{}",
                          "world->retired_ids() == expected_retired")
            require_order(body(source, "bool target_matches("),
                          """world->alive(resolved) && world->find(f::east_child) == resolved &&
                          world->id(world->parent(resolved)) == f::east_root && world->retired_ids().empty()""")
            self.assertEqual(body(source, "bool fresh_target("), compact("""
                return previous != Handle{} && previous != resolved && resolved.epoch == expected_epoch &&
                    target_matches(level, resolved) && !level.world()->alive(previous);
            """))

        self.check(INPUTS, handles,
                   ("world->retired_ids() == expected_retired", "true"),
                   ("world->find(f::east_child) == resolved", "world->find(f::west_child) == resolved"),
                   ("resolved.epoch == expected_epoch", "true"),
                   ("!level.world()->alive(previous)", "true"))


if __name__ == "__main__":
    unittest.main()
