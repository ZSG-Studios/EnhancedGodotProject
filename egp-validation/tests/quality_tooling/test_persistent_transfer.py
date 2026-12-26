"""Portable source controls for explicit authored persistent transfer."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
PRODUCER = WORLD / "persistent_transfer.cpp"
HEADER = WORLD / "persistent_transfer.h"


class PersistentTransferTests(unittest.TestCase):
    def assert_mutations(self, path, check, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        check(source)
        for original, replacement in mutations:
            with self.subTest(path=path.name, original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_explicit_binding_is_a_complete_bijection_with_mapped_parents(self):
        def check_header(source):
            self.assertEqual(body(source, "struct PersistentBinding"), compact("""
                AuthoringReference source;
                AuthoringReference destination;
            """))
            require_order(body(source, "struct PersistentSelection"),
                          "PersistentBinding root;", "std::vector<PersistentBinding> members;",
                          "std::vector<TypeId> scalar_types{};")

        self.assert_mutations(
            HEADER, check_header,
            ("AuthoringReference destination;", "StableId destination;"),
            ("std::vector<PersistentBinding> members;", "std::vector<StableId> members;"),
        )

        def check(source):
            self.assertEqual(body(source, "bool matches("), compact("""
                const auto bound = capture_authoring_reference(draft, reference.key);
                return bound && bound->level == reference.level &&
                       bound->id == reference.id && bound->cell == reference.cell;
            """))
            require_order(
                body(source, "PersistentTransfer::Ticket PersistentTransfer::prepare("),
                """const auto bind = [&](const PersistentBinding &pair) {
                    return matches(from, pair.source) && matches(to, pair.destination) &&
                           before.contains(pair.source.id) && after.contains(pair.destination.id) &&
                           ids.emplace(pair.source.id, pair.destination.id).second &&
                           targets.insert(pair.destination.id).second;
                };""",
                """if (!hierarchy(from, root.source, before) || !hierarchy(to, root.destination, after) ||
                       before.size() != after.size() || !bind(root) ||
                       !std::all_of(selection.members.begin(), selection.members.end(), bind) ||
                       ids.size() != before.size()) { return 0; }""",
                """for (const auto &[id, parent] : before) {
                    if (parent && (!ids.contains(parent) || after.at(ids.at(id)) != ids.at(parent))) {
                        return 0;
                    }
                }""",
                "auto image = levels.capture();",
            )

        self.assert_mutations(
            PRODUCER, check,
            ("capture_authoring_reference(draft, reference.key)", "draft.member(reference.id)"),
            ("bound && bound->level == reference.level", "bound"),
            ("bound->id == reference.id && bound->cell == reference.cell", "bound->id == reference.id"),
            ("matches(from, pair.source) && matches(to, pair.destination)", "pair.source.id == pair.destination.id"),
            ("&& after.contains(pair.destination.id)", ""),
            ("ids.emplace(pair.source.id, pair.destination.id).second", "true"),
            ("&& targets.insert(pair.destination.id).second", ""),
            ("before.size() != after.size() ||", ""),
            ("!bind(root) ||", ""),
            ("!std::all_of(selection.members.begin(), selection.members.end(), bind) ||", ""),
            ("ids.size() != before.size()", "ids.empty()"),
            ("after.at(ids.at(id)) != ids.at(parent)", "after.at(ids.at(id)) != parent"),
        )

    def test_authored_and_live_trees_reject_missing_or_unrelated_members(self):
        def check(source):
            require_order(
                body(source, "bool hierarchy("),
                "const auto rows = draft.activation_snapshot();",
                "if (!rows) { return false; }",
                """for (const auto &row : *rows) {
                    const auto member = draft.member(row.id);
                    if (member && member->placed_root == root.id) {
                        if (member->cell != root.cell || member->owner != root.key.scene ||
                            !parents.emplace(row.id, row.parent).second) { return false; }
                    }
                }""",
                "return parents.contains(root.id) && !parents.at(root.id);",
            )
            require_order(
                body(source, "bool live_tree("),
                "const auto expected = parents.find(row.id);",
                """if (expected == parents.end()) {
                    if (parents.contains(row.parent)) { return false; }
                    continue;
                }""",
                """const auto member = cells.member(row.id);
                if (!member || member->owner != root.key.scene || member->placed_root != root.id ||
                    member->cell != root.cell || row.parent != expected->second) { return false; }
                ++count;""",
                "return count == parents.size();",
            )

        self.assert_mutations(
            PRODUCER, check,
            ("member && member->placed_root == root.id", "member && row.id == root.id"),
            ("member->cell != root.cell || member->owner != root.key.scene ||", ""),
            ("&& !parents.at(root.id)", ""),
            ("if (parents.contains(row.parent)) { return false; }", ""),
            ("|| member->placed_root != root.id", ""),
            ("|| row.parent != expected->second", ""),
            ("return count == parents.size();", "return count <= parents.size();"),
        )

    def test_carry_remaps_selected_owners_and_links_only(self):
        def check(source):
            require_order(
                body(source, "bool carry("),
                "std::set<TypeId> markers(scalars.begin(), scalars.end());",
                "if (markers.size() != scalars.size()) { return false; }",
                "ComponentColumn mapped{ column.type, {} };",
                "const bool scalar = markers.contains(column.type.id);",
                """for (auto row : column.rows) {
                    const auto owner = ids.find(row.owner);
                    if (owner == ids.end()) { continue; }
                    row.owner = owner->second;
                    if (auto *link = std::get_if<StableId>(&row.value); link && !scalar) {
                        const auto target = ids.find(*link);
                        if (target == ids.end()) { return false; }
                        *link = target->second;
                    }
                    mapped.rows.push_back(std::move(row));
                }""",
                """if (!mapped.rows.empty()) {
                    if (column.type.kind == ValueKind::StableId) { markers.erase(column.type.id); }
                    seeds.push_back(std::move(mapped));
                }""",
                "return markers.empty();",
            )

        self.assert_mutations(
            PRODUCER, check,
            ("ComponentColumn mapped{ column.type, {} };", "ComponentColumn mapped = column;"),
            ("if (owner == ids.end()) { continue; }",
             "if (owner == ids.end()) { mapped.rows.push_back(row); continue; }"),
            ("row.owner = owner->second;", "row.owner = owner->first;"),
            ("markers.contains(column.type.id)", "true"),
            ("if (target == ids.end()) { return false; }", "if (target == ids.end()) { continue; }"),
            ("*link = target->second;", "*link = target->first;"),
            ("if (column.type.kind == ValueKind::StableId)", "if (true)"),
            ("return markers.empty();", "return true;"),
        )

    def test_stage_and_publish_use_current_donor_and_destination_publisher(self):
        def check_target_storage(source):
            require_order(
                body(source, "class PersistentTransfer"),
                "private:", "const AuthoringPublisher &publisher;",
                "std::shared_ptr<AuthoringPublisher> target;", "std::optional<Pending> pending;",
            )

        self.assert_mutations(
            HEADER, check_target_storage,
            ("std::shared_ptr<AuthoringPublisher> target;", "AuthoringPublisher target;"),
            ("const AuthoringPublisher &publisher;", "AuthoringPublisher publisher;"),
        )

        def check(source):
            allocation = compact("std::make_shared<AuthoringPublisher>(to, coordinator)")
            self.assertEqual(source.count(allocation), 1)
            self.assertIn(compact("""
                publisher(owner), source(from), destination(to), levels(coordinator),
                target(std::make_shared<AuthoringPublisher>(to, coordinator)) {}
            """), source)
            require_order(
                body(source, "PersistentTransfer::Ticket PersistentTransfer::prepare("),
                "if (pending || !publisher.resolve(source, levels, donor)) { return 0; }",
                "const auto &from = source.current();", "const auto &to = destination.current();",
                """if (from.scene().instance == to.scene().instance ||
                       std::find(cells.begin(), cells.end(), root.destination.cell) == cells.end()) { return 0; }""",
                "auto image = levels.capture();", "ComponentSnapshot seeds;",
                """if (!image || image->tags || !live_tree(*levels.cells(), image->records, before, root.source) ||
                       !carry(image->components, ids, selection.scalar_types, seeds)) { return 0; }""",
                "const Ticket ticket = target->prepare(std::move(cells), seeds);",
                "if (ticket) { pending.emplace(Pending{ ticket, donor, levels.world()->events().size(), std::move(*image) }); }",
                "return ticket;",
            )
            self.assertEqual(body(source, "bool PersistentTransfer::publish("), compact("""
                if (!pending || pending->ticket != ticket) { return false; }
                if (!publisher.resolve(source, levels, pending->donor) ||
                    levels.world()->events().size() != pending->events ||
                    levels.capture() != pending->checkpoint) {
                    (void)cancel(ticket);
                    return false;
                }
                pending.reset();
                return target->publish(ticket);
            """))
            self.assertEqual(body(source, "bool PersistentTransfer::cancel("), compact("""
                if (!pending || pending->ticket != ticket) { return false; }
                pending.reset();
                return target->cancel(ticket);
            """))
            self.assertEqual(body(source, "PersistentTransfer::resolve("),
                             compact("return target->resolve(destination, levels, ticket);"))

        self.assert_mutations(
            PRODUCER, check,
            ("std::make_shared<AuthoringPublisher>(to, coordinator)", "std::make_shared<AuthoringPublisher>(from, coordinator)"),
            ("target(std::make_shared<AuthoringPublisher>(to, coordinator))", "target(to, coordinator)"),
            ("!publisher.resolve(source, levels, donor)", "!donor"),
            ("const auto &to = destination.current();", "const auto &to = source.current();"),
            ("cells.end(), root.destination.cell)", "cells.end(), root.source.cell)"),
            ("|| image->tags", ""),
            ("|| !live_tree(*levels.cells(), image->records, before, root.source)", ""),
            ("target->prepare(std::move(cells), seeds)", "target->prepare(std::move(cells), image->components)"),
            ("target->prepare(std::move(cells), seeds)", "target.prepare(std::move(cells), seeds)"),
            ("!publisher.resolve(source, levels, pending->donor) ||", ""),
            ("levels.world()->events().size() != pending->events ||", ""),
            ("levels.capture() != pending->checkpoint", "false"),
            ("(void)cancel(ticket);", "pending.reset();"),
            ("return target->publish(ticket);", "return target->publish(pending->donor);"),
            ("return target->publish(ticket);", "return target.publish(ticket);"),
            ("return target->cancel(ticket);", "return target.cancel(ticket);"),
            ("return target->cancel(ticket);", "return true;"),
            ("return target->resolve(destination, levels, ticket);", "return target->resolve(source, levels, ticket);"),
            ("return target->resolve(destination, levels, ticket);", "return target.resolve(destination, levels, ticket);"),
        )


if __name__ == "__main__":
    unittest.main()
