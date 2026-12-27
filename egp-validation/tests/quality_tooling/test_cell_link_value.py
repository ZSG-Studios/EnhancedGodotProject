"""Source controls for the opt-in published cell link value resolver."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
BIND = "std::optional<CellLinkColumn> CellLinkColumn::bind("
RESOLVE = "CellLinkResult CellLinkColumn::resolve("


class CellLinkValueSourceTests(unittest.TestCase):
    def check_mutations(self, files, verify, *mutations):
        source = compact("\n".join((WORLD / file).read_text(encoding="utf-8") for file in files))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                mutant = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_carrier_owns_typed_declarations_independently_of_the_observer(self):
        def verify(source):
            self.assertTrue(source.startswith(compact("""
                #pragma once
                #include "authoring_reference.h"
                #include "type_registry.h"
                #include <variant>
                #include <vector>
                namespace egp {
            """)))
            self.assertEqual(body(source, "struct CellLinkField"),
                             compact("TypeDescriptor type; documents::Field field; LinkRequirement requirement;"))
            self.assertEqual(body(source, "struct CellLinkBinding"),
                             compact("documents::AuthoringReference source; documents::AuthoringReference target;"))
            self.assertTrue(body(source, "struct CellLinkPlan").startswith(compact("""
                const documents::Pin entry;
                const CellLinkField schema;
                const std::vector<CellLinkBinding> bindings;
                [[nodiscard]] bool canonical() const {
            """)))

        self.check_mutations(
            ("cell_link_values.h",), verify,
            ("documents::Field field; LinkRequirement requirement;", "TypeId field; LinkRequirement requirement;"),
            ('#include "authoring_reference.h"', '#include "authoring_publication.h"'),
            ("const documents::Pin entry;", "documents::Pin entry;"),
            ("const CellLinkField schema;", "CellLinkField schema;"),
            ("const std::vector<CellLinkBinding> bindings;", "const std::vector<CellLinkBinding> &bindings;"),
        )

    def test_plan_canonicality_refuses_malformed_or_unordered_claims(self):
        def verify(source):
            self.assertEqual(body(source, "bool canonical() const"), compact("""
                if (entry.doc == documents::Doc{} || !entry.revision || schema.field == documents::Field{} ||
                        !schema.type.id || schema.type.id == parent_type_id || schema.type.id == local_position_type_id ||
                        schema.type.kind != ValueKind::StableId || schema.type.name.empty() || !schema.type.version ||
                        (schema.requirement != LinkRequirement::Required && schema.requirement != LinkRequirement::Deferred) ||
                        bindings.empty()) {
                    return false;
                }
                StableId previous = 0;
                for (const auto &[source, target] : bindings) {
                    if (source.id <= previous || !target.id || source.id == target.id || source.cell == target.cell ||
                            source.level != entry.doc || target.level != entry.doc || source.key.scene != target.key.scene) {
                        return false;
                    }
                    previous = source.id;
                }
                return true;
            """))

        self.check_mutations(
            ("cell_link_values.h",), verify,
            ("!entry.revision ||", ""),
            ("schema.field == documents::Field{} ||", ""),
            ("!schema.type.version ||", ""),
            ("schema.requirement != LinkRequirement::Required && schema.requirement != LinkRequirement::Deferred", "false"),
            ("|| bindings.empty()", ""),
            ("source.id <= previous", "source.id < previous"),
            ("source.id <= previous", "source.id == previous"),
            ("if (source.id <= previous || !target.id",
             "for (const auto &other : bindings) { "
             "if (&target != &other.target && target.id == other.target.id) { return false; } } "
             "if (source.id <= previous || !target.id"),
            ("source.id <= previous ||", ""),
            ("source.id == target.id ||", ""),
            ("source.cell == target.cell ||", ""),
            ("target.level != entry.doc ||", ""),
            ("source.key.scene != target.key.scene", "false"),
            ("previous = source.id;", "previous = target.id;"),
        )

    def test_plan_equality_checks_exact_metadata_and_both_endpoint_keys(self):
        def verify(source):
            self.assertEqual(body(source, "bool operator==(const CellLinkPlan &other) const"), compact("""
                if (entry.doc != other.entry.doc || entry.revision != other.entry.revision ||
                        schema.type != other.schema.type || schema.field != other.schema.field ||
                        schema.requirement != other.schema.requirement || bindings.size() != other.bindings.size()) {
                    return false;
                }
                const auto same = [](const documents::AuthoringReference &a, const documents::AuthoringReference &b) {
                    return a.level == b.level && a.id == b.id && a.cell == b.cell && !(a.key < b.key) && !(b.key < a.key);
                };
                for (std::size_t i = 0; i < bindings.size(); ++i) {
                    if (!same(bindings[i].source, other.bindings[i].source) || !same(bindings[i].target, other.bindings[i].target)) {
                        return false;
                    }
                }
                return true;
            """))
            self.assertEqual(body(source, "bool operator<(const Key &other) const"), compact("""
                return std::tie(scene, path, object) < std::tie(other.scene, other.path, other.object);
            """))

        self.check_mutations(
            ("cell_link_values.h", "documents.h"), verify,
            ("entry.doc != other.entry.doc ||", ""),
            ("entry.revision != other.entry.revision ||", ""),
            ("schema.type != other.schema.type", "schema.type.id != other.schema.type.id"),
            ("schema.field != other.schema.field ||", ""),
            ("schema.requirement != other.schema.requirement ||", ""),
            ("|| bindings.size() != other.bindings.size()", ""),
            ("&& a.cell == b.cell", ""),
            ("&& !(a.key < b.key)", ""),
            ("&& !(b.key < a.key)", ""),
            ("|| !same(bindings[i].target, other.bindings[i].target)", ""),
            ("std::tie(scene, path, object) < std::tie(other.scene, other.path, other.object)",
             "std::tie(scene, object) < std::tie(other.scene, other.object)"),
        )

    def test_binding_requires_an_explicit_field_exact_definition_and_entire_column(self):
        def verify(source):
            self.assertIn('#include"cell_link_values.h"', source)
            require_order(body(source, "class CellLinkColumn final"),
                          "documents::Pin entry, CellLinkField schema, std::vector<CellLinkBinding> bindings);",
                          "const CellLinkField &declaration() const { return schema; }",
                          "const std::vector<CellLinkBinding> &rows() const { return bindings; }",
                          "private:",
                          "const LevelTransition::Ticket ticket; const documents::Pin entry;",
                          "const CellLinkField schema; const std::vector<CellLinkBinding> bindings;")
            require_order(body(source, "struct TypeDescriptor"),
                          "TypeId id; std::string name; std::uint32_t version; ValueKind kind;",
                          "bool operator==(const TypeDescriptor &) const = default;")
            self.assertEqual(body(source, "bool matches_entry("), compact("""
                const auto &actual = host.current().scene().entry;
                return pin.doc != documents::Doc{} && pin.revision && pin.doc == actual.doc &&
                       pin.revision == actual.revision;
            """))
            require_order(
                body(source, BIND),
                "const auto publication = publisher.resolve(host, levels, ticket);",
                """if (!publication || !levels.action_clock() || !matches_entry(host, entry) || bindings.empty() ||
                    schema.field == documents::Field{} || schema.type.kind != ValueKind::StableId ||
                    schema.type.id == parent_type_id || schema.type.id == local_position_type_id ||
                    (schema.requirement != LinkRequirement::Required && schema.requirement != LinkRequirement::Deferred)) {
                    return std::nullopt;
                }""",
                "const auto image = levels.capture(); if (!image) { return std::nullopt; }",
                "const auto &columns = image->components;",
                "return candidate.type == schema.type;",
                "if (column == columns.end() || column->rows.size() != bindings.size()) { return std::nullopt; }",
                "return a.source.id < b.source.id;",
                "const auto &link = bindings[i]; const auto &row = column->rows[i];",
                """if (link.source.cell == link.target.cell || row.owner != link.source.id ||
                    row.value != ComponentValue{ link.target.id } ||
                    !resident(*publication, link.source) || !resident(*publication, link.target)) {
                    return std::nullopt;
                }""",
                "return CellLinkColumn(ticket, entry, std::move(schema), std::move(bindings));",
            )

        self.check_mutations(
            ("cell_link.h", "cell_link.cpp", "type_registry.h"), verify,
            ("const CellLinkField schema;", "CellLinkField schema;"),
            ("bool operator==(const TypeDescriptor &) const = default;",
             "bool operator==(const TypeDescriptor &other) const { return id == other.id; }"),
            ("pin.revision == actual.revision", "true"),
            ("schema.field == documents::Field{} ||", ""),
            ("schema.type.kind != ValueKind::StableId ||", ""),
            ("schema.type.id == local_position_type_id ||", ""),
            ("schema.requirement != LinkRequirement::Required && schema.requirement != LinkRequirement::Deferred", "false"),
            ("candidate.type == schema.type", "candidate.type.kind == schema.type.kind"),
            ("candidate.type == schema.type", "candidate.type.id == schema.type.id"),
            ("column->rows.size() != bindings.size()", "column->rows.size() < bindings.size()"),
            ("return a.source.id < b.source.id;", "return a.target.id < b.target.id;"),
            ("row.owner != link.source.id", "row.owner != link.target.id"),
            ("row.value != ComponentValue{ link.target.id } ||", ""),
            ("!resident(*publication, link.source) || !resident(*publication, link.target)", "false"),
        )

    def test_placement_key_and_live_owner_identity_are_rechecked(self):
        def verify(source):
            require_order(body(source, "bool resident("),
                          "const auto observed = documents::observe_authoring_availability(publication, ref);",
                          "if (!observed || observed->state != documents::ReferenceAvailability::Loaded) { return false; }",
                          "const auto authored = publication.host.current().member(ref.id);",
                          "const auto live = publication.levels.cells()->member(ref.id);",
                          "return authored && live && authored->order == live->order;")
            require_order(body(source, "ReferenceDecision resolve_authoring_reference("),
                          "key.scene != scene.instance || target.key.scene != key.scene",
                          "reference.id != target.id || key.object == Object{} || key.object != target.key.object || "
                          "key.path != target.key.path",
                          "const auto bound = draft.id(key);",
                          "if (!bound || *bound != reference.id || !member || member->owner != key.scene) "
                          "{ return Result::BindingMismatch; }")
            require_order(body(source, "std::optional<ReferenceAvailabilityView> observe_authoring_availability("),
                          "if (resolve_authoring_reference(host, reference, view) != ReferenceDecision::Resolved) { return {}; }",
                          "if (!live || live->owner != authored->owner || live->cell != authored->cell || "
                          "live->placed_root != authored->placed_root) { return {}; }",
                          "if (!row->parent || world->id(cursor) != row->parent) { return {}; }")
            self.assertEqual(body(source, "StableId World::id(Handle h)"),
                             compact("return alive(h) ? state.slots[h.slot].id : 0;"))
            require_order(body(source, "bool World::alive(Handle h)"),
                          "h.epoch != current_epoch || h.slot >= state.slots.size()",
                          "return slot.id != 0 && slot.generation == h.generation;")
            require_order(body(source, "auto live_entry("),
                          "const StableId id = world.id(owner);", "entries.find({ type, id })",
                          "it->second.owner == owner ? it : entries.end()")

        self.check_mutations(
            ("cell_link.cpp", "authoring_reference.cpp", "authoring_availability.cpp", "world.cpp",
             "component_store.cpp"), verify,
            ("authored->order == live->order", "true"),
            ("key.path != target.key.path ||", ""),
            ("*bound != reference.id ||", ""),
            ("member->owner != key.scene) { return Result::BindingMismatch;", "false) { return Result::BindingMismatch;"),
            ("live->owner != authored->owner ||", ""),
            ("live->placed_root != authored->placed_root", "false"),
            ("world->id(cursor) != row->parent", "false"),
            ("h.epoch != current_epoch ||", ""),
            ("slot.generation == h.generation", "true"),
            ("it->second.owner == owner ? it : entries.end()", "true ? it : entries.end()"),
        )

    def test_resolution_separates_opaque_disabled_live_and_dormant_values(self):
        def verify(source):
            self.assertEqual(body(source, RESOLVE), compact("""
                using Failure = CellLinkFailure;
                const auto publication = publisher.resolve(host, levels, ticket);
                if (!publication || !levels.action_clock() || !matches_entry(host, entry) ||
                        type != schema.type.id || field != schema.field) {
                    return Failure::BindingMismatch;
                }
                const auto &world = *levels.world();
                const auto id = world.id(source);
                const auto link = std::lower_bound(bindings.begin(), bindings.end(), id,
                        [](const CellLinkBinding &binding, StableId owner) { return binding.source.id < owner; });
                if (!id || link == bindings.end() || link->source.id != id || !resident(*publication, link->source)) {
                    return Failure::InvalidSource;
                }
                const auto &target = link->target;
                const auto &store = *levels.components();
                const auto activation = store.activation(source, type);
                if (!activation || store.find(source, type) != ComponentValue{ target.id }) {
                    return Failure::BindingMismatch;
                }
                if (!activation->enabled()) { return Failure::Disabled; }
                const auto handle = world.find(target.id);
                if (world.alive(handle)) {
                    if (!resident(*publication, target)) { return Failure::BindingMismatch; }
                    return handle;
                }
                if (schema.requirement == LinkRequirement::Required) { return Failure::RequiredMissing; }
                if (!levels.capture_resume()) { return Failure::Missing; }
                const documents::ReferenceAvailabilityView absence{
                    host, publication->revision, target, documents::ReferenceAvailability::Unloaded
                };
                const auto observed = documents::observe_authoring_availability(*publication, target, &absence);
                return observed && observed->state == documents::ReferenceAvailability::Unloaded ?
                        Failure::Unloaded : Failure::Missing;
            """))
            require_order(body(source, "std::optional<ReferenceAvailabilityView> observe_authoring_availability("),
                          "if (decision != ReferenceDecision::Unloaded || cells->active(reference.cell)) { return {}; }",
                          "if (!member || !std::binary_search(retired.begin(), retired.end(), reference.id) || "
                          "!std::binary_search(retired.begin(), retired.end(), member->placed_root)) { return {}; }",
                          "view.state = ReferenceAvailability::Unloaded; return view;")

        self.check_mutations(
            ("cell_link.cpp", "authoring_availability.cpp"), verify,
            ("type != schema.type.id || field != schema.field", "field != schema.field"),
            ("type != schema.type.id || field != schema.field", "type != schema.type.id"),
            ("const auto id = world.id(source);", "const auto id = source.slot;"),
            ("store.activation(source, type)", "store.activation(world.find(target.id), type)"),
            ("store.find(source, type) != ComponentValue{ target.id }", "false"),
            ("return Failure::Disabled;", "return Failure::Missing;"),
            ("const auto handle = world.find(target.id);", "const auto handle = source;"),
            ("if (!resident(*publication, target)) { return Failure::BindingMismatch; }", ""),
            ("return Failure::RequiredMissing;", "return Failure::Unloaded;"),
            ("if (!levels.capture_resume()) { return Failure::Missing; }", ""),
            ("observe_authoring_availability(*publication, target, &absence)", "observe_authoring_availability(*publication, target)"),
            ("observed && observed->state == documents::ReferenceAvailability::Unloaded ?", "observed ?"),
            (" || cells->active(reference.cell)", ""),
            ("!std::binary_search(retired.begin(), retired.end(), member->placed_root)", "false"),
        )


if __name__ == "__main__":
    unittest.main()
