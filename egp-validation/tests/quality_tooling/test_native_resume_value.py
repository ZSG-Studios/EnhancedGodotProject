"""Structural checks for typed level recovery. No native World is executed."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class ResumeValueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.value, cls.header, cls.transition, cls.publisher = (
            compact((WORLD / name).read_text(encoding="utf-8"))
            for name in ("cell_resume.h", "level_transition.h", "level_transition.cpp", "authoring_publication.cpp")
        )
        cls.lifecycle_header = compact((WORLD / "cell_lifecycle.h").read_text(encoding="utf-8"))
        cls.lifecycle = compact((WORLD / "cell_lifecycle.cpp").read_text(encoding="utf-8"))

    def challenge(self, source, verify, *changes):
        verify(source)
        for old, new in changes:
            with self.subTest(replaced=old, replacement=new):
                self.assertEqual(source.count(compact(old)), 1)
                changed = source.replace(compact(old), compact(new), 1)
                self.assertNotEqual(source, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_only_transition_constructs_owned_partition(self):
        def check(value):
            private, public = body(value, "class LevelResume final").split("public:", 1)
            require_order(private, "friend class LevelTransition;",
                          "struct Unload { Snapshot rows; Members members; "
                          "std::shared_ptr<const Snapshot> resume_rows; std::optional<ComponentColumn> scalar;",
                          "using Groups = std::map<Cell, std::variant<NeverActivated, Resident, Unload>>;",
                          "const documents::Checkpoint document; const WorldCheckpoint world; const Groups groups;",
                          "document(source), world(saved), groups(states) {}")
            self.assertEqual(public.count("LevelResume("), 1)
            require_order(public, "LevelResume(const LevelResume &) = default;",
                          "LevelResume &operator=(const LevelResume &) = delete;",
                          "std::uint64_t tick() const noexcept { return world.tick; }")

        self.challenge(self.value, check,
                       ("const WorldCheckpoint world;", "const WorldCheckpoint &world;"),
                       ("std::shared_ptr<const Snapshot> resume_rows;", "const Snapshot *resume_rows;"),
                       ("std::optional<ComponentColumn> scalar;", "const ComponentColumn *scalar;"),
                       ("groups(states)", "groups()"),
                       ("public:", "public: LevelResume(const WorldCheckpoint &);"),
                       ("return world.tick;", "return 0;"))

    def test_unload_separates_authored_rows_from_opt_in_root_pose(self):
        def check(stage):
            require_order(stage, "const auto authored = pinned.activation_snapshot();",
                          "if (!authored || cell == Cell{}) { return std::nullopt; }",
                          "const auto member = pinned.member(row.id);",
                          "if (!member || member->owner != pinned.scene().instance) { return std::nullopt; }",
                          "if (member->cell == cell && !expected.emplace(row.id, row).second)",
                          "if (member->cell == cell) { result.members.emplace(row.id, *member); }",
                          "if (expected.empty()) { return std::nullopt; }",
                          "Snapshot live;", "for (const auto &row : before.records)",
                          "const auto it = expected.find(row.id);",
                          "if (it == expected.end()) { "
                          "if (result.members.count(row.id) || result.members.count(row.parent)) "
                          "{ return std::nullopt; } continue; }",
                          "const auto &original = it->second;",
                          "if (row.parent != original.parent || (row.parent && !result.members.count(row.parent))) "
                          "{ return std::nullopt; }",
                          "if (row != original && (!preserve_pose || row.parent || "
                          "result.members.at(row.id).placed_root != row.id)) { return std::nullopt; }",
                          "result.rows.push_back(original); if (preserve_pose) { live.push_back(row); } expected.erase(it);",
                          "if (!expected.empty()) { return std::nullopt; }",
                          "for (StableId id : before.retired_ids) { if (result.members.count(id)) { return std::nullopt; } }",
                          "if (scalar) { result.scalar = ComponentColumn{ *scalar, {} }; }",
                          "for (const auto &column : before.components) { for (const auto &row : column.rows) {",
                          "if (!result.members.count(row.owner)) { continue; }",
                          "if (!scalar || column.type != *scalar) { return std::nullopt; }",
                          "result.scalar->rows.push_back(row);",
                          "if (before.tags)", "for (StableId id : column.members)",
                          "if (result.members.count(id)) { return std::nullopt; }",
                          "if (preserve_pose) { result.resume_rows = std::make_shared<const Snapshot>(std::move(live)); }",
                          "return result;")

        self.challenge(body(self.value, "static std::optional<Unload> stage_unload("), check,
                       ("member->owner != pinned.scene().instance", "false"),
                       ("row != original", "row.id != original.id"),
                       ("row.parent != original.parent ||", ""),
                       ("result.members.count(row.id) || result.members.count(row.parent)", "true"),
                       ("result.members.count(row.parent)) { return std::nullopt; } continue;",
                        "result.members.count(row.parent)) { return std::nullopt; } return std::nullopt;"),
                       ("!preserve_pose || row.parent ||", "row.parent ||"),
                       ("|| row.parent ||", "||"),
                       ("result.members.at(row.id).placed_root != row.id", "false"),
                       ("result.rows.push_back(original)", "result.rows.push_back(row)"),
                       ("live.push_back(row)", "live.push_back(original)"),
                       ("std::make_shared<const Snapshot>(std::move(live))", "std::make_shared<const Snapshot>(result.rows)"),
                       ("!result.members.count(row.parent)", "false"),
                       ("if (!expected.empty())", "if (false)"),
                       ("before.retired_ids", "std::vector<StableId>{}"),
                       ("!result.members.count(row.owner)", "false"),
                       ("!result.members.count(row.owner)", "true"),
                       ("!scalar || column.type != *scalar", "!scalar"),
                       ("result.scalar->rows.push_back(row);", ""),
                       ("ComponentColumn{ *scalar, {} }", "ComponentColumn{}"),
                       ("if (before.tags)", "if (false)"))

    def test_capture_precedes_removal_and_never_uses_pending(self):
        def check(source):
            for name, allowed in (("deactivate_for_resume", "false"), ("deactivate_for_resume_with_pose", "true")):
                self.assertEqual(body(source, f"bool LevelTransition::{name}("),
                                 compact(f"return unload_for_resume(cell, {allowed});"))
            self.assertEqual(body(source, "bool LevelTransition::deactivate_for_resume_with_scalar("),
                             compact("return unload_for_resume(cell, true, &scalar);"))
            remove = body(source, "bool LevelTransition::unload_for_resume(")
            require_order(remove, "if (pending || !active || !active->cells->active(cell)) { return false; }",
                          "const auto before = capture(); if (!before || !resume_groups(*active, *before))"
                          "{ return false; } auto proof = LevelResume::stage_unload(active->pinned, cell, *before, preserve_pose, scalar);"
                          "if (!proof || (scalar && !proof->valid_scalar(registry, active->scene.components()))) { return false; }",
                          "auto staged = active->evidence;",
                          "const auto entry = staged.insert_or_assign(cell, std::move(*proof)).first;",
                          "if (!controller.deactivate(cell)) { return false; } "
                          "if (scalar) { active->scene.components().prune_stale(); group.requires_scalar = true; } "
                          "group.resume_rows = entry->second.resume_rows;",
                          "active->evidence.swap(staged); group.resume_qualified = true; return true;")
            self.assertEqual(remove.count("deactivate("), 1)
            self.assertEqual(body(source, "LevelTransition::capture_resume()"), compact("""
                if (pending) { return std::nullopt; }
                const auto image = capture();
                if (!image) { return std::nullopt; }
                const auto states = resume_groups(*active, *image);
                const auto document = active->pinned.save();
                if (!states || !document) { return std::nullopt; }
                return LevelResume(*document, *image, *states);
            """))
            self.assertEqual(body(source, "LevelTransition::capture()"), compact("""
                if (!active || !at_boundary() || !active->cells->valid()) { return std::nullopt; }
                return active->scene.capture(clock.completed());
            """))

        self.challenge(self.transition, check,
                       ("unload_for_resume(cell, false)", "unload_for_resume(cell, true)"),
                       ("unload_for_resume(cell, true)", "unload_for_resume(cell, false)"),
                       ("*before, preserve_pose", "*before, true"),
                       ("unload_for_resume(cell, true, &scalar)", "unload_for_resume(cell, true)"),
                       ("scalar && !proof->valid_scalar(registry, active->scene.components())", "false"),
                       ("active->scene.components().prune_stale();", ""),
                       ("group.resume_rows = entry->second.resume_rows;", ""),
                       ("if (!controller.deactivate(cell)) { return false; } if (scalar)",
                        "if (scalar)"),
                       ("const auto before = capture(); if (!before || !resume_groups(*active, *before))",
                        "active->cells->deactivate(cell); const auto before = capture(); "
                        "if (!before || !resume_groups(*active, *before))"),
                       ("!resume_groups(*active, *before)", "false"),
                       ("if (pending) { return std::nullopt; }", ""),
                       ("active->scene.capture(clock.completed())", "active->scene.capture(clock.begun())"))

    def test_every_pinned_row_and_only_proven_reservations(self):
        def check(groups):
            require_order(groups, "if (!controller.valid() || !controller.resume_origin || image.tags)",
                          "const auto authored = level.pinned.activation_snapshot();",
                          "if (!authored || authored->size() != controller.membership.size())",
                          "return a.owner == b.owner && a.placed_root == b.placed_root && a.cell == b.cell && a.order == b.order;",
                          "if (!expected.emplace(row.id, row).second)",
                          "if ((group.pending && &group != completing) || group.records.empty() || (group.live && group.unloaded) ||"
                          "group.unloaded != group.resume_qualified) { return std::nullopt; }",
                          "if (group.unloaded && (proof == level.evidence.end() || proof->second.rows != group.records ||"
                          "proof->second.resume_rows != group.resume_rows || "
                          "proof->second.members.size() != group.records.size())) { return std::nullopt; }",
                          "if (group.requires_scalar != (group.unloaded && proof->second.scalar.has_value()) || "
                          "(group.requires_scalar && !proof->second.valid_scalar(level.scene.types(), level.scene.components()))) "
                          "{ return std::nullopt; }",
                          "const auto member = level.pinned.member(row.id);",
                          "if (original == expected.end() || original->second != row || !member || member->cell != cell ||"
                          "current == controller.membership.end() || !same_member(*member, current->second))"
                          "{ return std::nullopt; } expected.erase(original);",
                          "if (saved == proof->second.members.end() || !same_member(*member, saved->second))",
                          "const bool present = live != image.records.end() && live->id == row.id;",
                          "if (present != group.live || (present && live->parent != row.parent) ||"
                          "std::binary_search(image.retired_ids.begin(), image.retired_ids.end(), row.id) != group.unloaded)"
                          "{ return std::nullopt; }", """
                if (group.live) {
                    residents += group.records.size();
                    result.emplace(cell, LevelResume::Resident{});
                } else if (group.unloaded) {
                    result.emplace(cell, proof->second);
                } else {
                    result.emplace(cell, LevelResume::NeverActivated{});
                }
            """, "if (!expected.empty() || residents != image.records.size()) { return std::nullopt; } return result;")

        self.challenge(body(self.transition, "LevelTransition::resume_groups("), check,
                       ("a.placed_root == b.placed_root", "true"),
                       ("a.order == b.order", "true"),
                       ("proof->second.rows != group.records", "false"),
                       ("proof->second.resume_rows != group.resume_rows", "false"),
                       ("group.pending && &group != completing", "false"),
                       ("group.requires_scalar != (group.unloaded && proof->second.scalar.has_value())", "false"),
                       ("!proof->second.valid_scalar(level.scene.types(), level.scene.components())", "false"),
                       ("!same_member(*member, saved->second)", "false"),
                       ("member->cell != cell", "false"),
                       ("live->parent != row.parent", "false"),
                       ("!= group.unloaded)", "&& !group.unloaded)"),
                       ("LevelResume::NeverActivated{}", "LevelResume::Unload{}"),
                       ("!expected.empty()", "false"),
                       ("residents != image.records.size()", "false"))

    def test_fresh_candidate_restores_before_binding_and_stays_private(self):
        def check(prepare):
            self.assertEqual(prepare, compact("""
                if (active || pending || !registry.frozen() || !at_boundary() || saved.tick() != clock.completed()) {
                    return 0;
                }
                auto candidate = std::make_unique<Level>(registry, documents::Draft(saved.document));
                if (!candidate->scene.restore(saved.world, clock.completed())) { return 0; }
                auto &controller = candidate->cells.emplace(candidate->scene.world(), candidate->pinned);
                if (!controller.valid() || controller.groups.size() != saved.groups.size()) { return 0; }
                for (auto &[cell, group] : controller.groups) {
                    const auto state = saved.groups.find(cell);
                    if (state == saved.groups.end() || state->second.valueless_by_exception()) { return 0; }
                    group.live = std::holds_alternative<LevelResume::Resident>(state->second);
                    if (const auto *proof = std::get_if<LevelResume::Unload>(&state->second)) {
                        candidate->evidence.emplace(cell, *proof);
                        group.requires_scalar = proof->scalar.has_value();
                        group.resume_rows = proof->resume_rows;
                        group.unloaded = true;
                        group.resume_qualified = true;
                    }
                }
                const auto restored = candidate->scene.capture(clock.completed());
                if (!restored || *restored != saved.world || !resume_groups(*candidate, *restored)) { return 0; }
                prepared_tick = clock.completed();
                source_epoch = 0;
                pending = std::move(candidate);
                pending_owner = nullptr;
                return pending->scene.world().epoch();
            """))

        self.challenge(body(self.transition, "LevelTransition::prepare_resume("), check,
                       ("active || pending", "pending"),
                       ("saved.tick() != clock.completed()", "false"),
                       ("controller.groups.size() != saved.groups.size()", "false"),
                       ("std::get_if<LevelResume::Unload>", "std::get_if<LevelResume::Resident>"),
                       ("group.resume_rows = proof->resume_rows;", ""),
                       ("group.requires_scalar = proof->scalar.has_value();", ""),
                       ("candidate->evidence.emplace(cell, *proof);", ""),
                       ("!resume_groups(*candidate, *restored)", "false"),
                       ("*restored != saved.world", "false"),
                       ("pending = std::move(candidate)", "active = std::move(candidate)"),
                       ("pending_owner = nullptr;", ""))

    def test_pose_is_consumed_only_by_successful_qualified_reload(self):
        self.challenge(
            self.lifecycle_header,
            lambda source: require_order(body(source, "struct Group"), "Snapshot records;",
                                         "std::shared_ptr<const Snapshot> resume_rows;", "Ticket pending = 0;"),
            ("std::shared_ptr<const Snapshot> resume_rows;", "Snapshot *resume_rows;"),
        )

        def check(activate):
            require_order(
                activate,
                "if (!group || group->requires_scalar || !available(*group)) { return false; }",
                "if (group->resume_rows && (!group->unloaded || !group->resume_qualified)) { return false; }",
                "const auto &rows = group->resume_rows ? *group->resume_rows : group->records;",
                "group->unloaded ? world.reload_cell(rows) : world.spawn_batch(group->records)",
                "if (!published) { return false; }",
                "group->unloaded = false; group->live = true; group->resume_qualified = false; "
                "group->resume_rows.reset(); return true;",
            )

        self.challenge(body(self.lifecycle, "bool CellLifecycle::activate("), check,
                       ("group->requires_scalar ||", ""),
                       ("|| !group->resume_qualified", ""),
                       ("world.reload_cell(rows)", "world.reload_cell(group->records)"),
                       ("world.spawn_batch(group->records)", "world.spawn_batch(rows)"),
                       ("group->resume_rows.reset();", ""),
                       ("if (!published) { return false; }",
                        "if (!published) { group->resume_rows.reset(); return false; }"))
        def check_cancel(cancel):
            self.assertNotIn("resume_rows", cancel)
            self.assertEqual(cancel, compact("""
                Group *group = request(ticket);
                if (!group) { return false; }
                group->pending = 0;
                return true;
            """))

        self.challenge(body(self.lifecycle, "bool CellLifecycle::cancel("), check_cancel,
                       ("group->pending = 0;", "group->pending = 0; group->resume_rows.reset();"))

    def test_dormant_scalar_requires_the_owned_exact_frozen_schema_and_rows(self):
        def check(validate):
            self.assertEqual(validate, compact("""
                if (!scalar || !resume_rows || scalar->rows.empty() || !types.frozen()) { return false; }
                const auto *type = types.find(scalar->type.id);
                if (!type || *type != scalar->type || type->kind != ValueKind::StableId) { return false; }
                StableId previous = 0;
                for (const auto &row : scalar->rows) {
                    if (row.owner <= previous || !members.count(row.owner) || !store.accepts(type->id, row.value)) {
                        return false;
                    }
                    previous = row.owner;
                }
                return true;
            """))

        self.challenge(body(self.value, "bool valid_scalar("), check,
                       ("scalar->rows.empty() ||", ""),
                       ("|| !types.frozen()", ""),
                       ("*type != scalar->type", "type->id != scalar->type.id"),
                       ("|| type->kind != ValueKind::StableId", ""),
                       ("row.owner <= previous ||", ""),
                       ("!members.count(row.owner) ||", ""),
                       ("store.accepts(type->id, row.value)", "true"))

    def test_scalar_commit_checks_exact_group_and_preserves_disabled_payload(self):
        require_order(self.header, "bool deactivate_for_resume_with_scalar(documents::Cell cell, const TypeDescriptor &scalar);",
                      "bool activate_for_resume_with_scalar(std::uint64_t expected_epoch, documents::Cell cell, "
                      "CellLifecycle::Ticket ticket, const TypeDescriptor &scalar);",
                      "private:", "const TypeDescriptor *scalar = nullptr", "const CellLifecycle::Group *completing = nullptr")
        store = compact((WORLD / "component_store.h").read_text(encoding="utf-8"))
        require_order(body(store, "class ComponentStore"), "private:", "friend class LevelTransition;")

        def check(activate):
            self.assertEqual(activate, compact("""
                if (pending || !active || active_epoch() != expected_epoch) { return false; }
                auto &controller = *active->cells;
                const auto it = controller.groups.find(cell);
                if (it == controller.groups.end() || controller.request(ticket) != &it->second ||
                        !it->second.requires_scalar) { return false; }
                auto &group = it->second;
                if (const auto before = capture(); !before || !resume_groups(*active, *before, &group)) {
                    return false;
                }
                const auto proof = active->evidence.find(cell);
                const auto &column = *proof->second.scalar;
                if (column.type != scalar) { return false; }
                auto &store = active->scene.components();
                if (column.rows.size() > store.entries.max_size() - store.entries.size()) { return false; }
                decltype(store.entries) staged(store.entries.key_comp(), store.entries.get_allocator());
                for (const auto &row : column.rows) {
                    const auto key = std::make_pair(column.type.id, row.owner);
                    const auto existing = store.entries.find(key);
                    if (existing != store.entries.end() && store.world.alive(existing->second.owner)) {
                        return false;
                    }
                    if (!staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }).second) {
                        return false;
                    }
                }
                if (!controller.reload_scalar_group(group)) { return false; }
                for (auto &[key, entry] : staged) {
                    entry.owner = store.world.find(key.second);
                }
                store.prune_stale();
                store.entries.merge(staged);
                group.pending = 0;
                group.unloaded = false;
                group.live = true;
                group.resume_qualified = false;
                group.requires_scalar = false;
                group.resume_rows.reset();
                active->evidence.erase(proof);
                return true;
            """))

        self.challenge(body(self.transition, "bool LevelTransition::activate_for_resume_with_scalar("), check,
                       ("active_epoch() != expected_epoch", "false"),
                       ("controller.request(ticket) != &it->second", "!controller.request(ticket)"),
                       (" || !it->second.requires_scalar", ""),
                       ("if (const auto before = capture(); !before || !resume_groups(*active, *before, &group))",
                        "const auto before = capture(); if (!before || !resume_groups(*active, *before, &group))"),
                       ("resume_groups(*active, *before, &group)", "resume_groups(*active, *before)"),
                       ("active->evidence.find(cell)", "active->evidence.begin()"),
                       ("column.type != scalar", "column.type.id != scalar.id"),
                       ("store.entries.max_size() - store.entries.size()", "store.entries.max_size()"),
                       ("decltype(store.entries) staged(store.entries.key_comp(), store.entries.get_allocator());",
                        "auto staged = store.entries;"),
                       ("store.entries.key_comp(), store.entries.get_allocator()", "store.entries.key_comp()"),
                       ("store.entries.key_comp(), store.entries.get_allocator()", "store.entries.get_allocator()"),
                       ("std::make_pair(column.type.id, row.owner)", "std::make_pair(column.type.id, row.value)"),
                       ("store.entries.find(key)", "staged.find(key)"),
                       (" && store.world.alive(existing->second.owner)", ""),
                       ("if (existing != store.entries.end() && store.world.alive(existing->second.owner)) "
                        "{ return false; }", ""),
                       ("if (!staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }).second) "
                        "{ return false; }", "staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation });"),
                       ("staged.try_emplace(", "store.entries.try_emplace("),
                       ("{}, row.value, row.activation", "{}, row.value, ComponentSwitch{ true }"),
                       ("{}, row.value, row.activation", "{}, StableId{}, row.activation"),
                       ("!controller.reload_scalar_group(group)", "!controller.activate(ticket)"),
                       ("entry.owner = store.world.find(key.second);", ""),
                       ("store.world.find(key.second)", "store.world.find(entry.value)"),
                       ("store.prune_stale();", ""),
                       ("store.entries.merge(staged);", ""),
                       ("store.prune_stale(); store.entries.merge(staged);",
                        "store.entries.merge(staged); store.prune_stale();"),
                       ("if (!controller.reload_scalar_group(group))",
                        "store.prune_stale(); if (!controller.reload_scalar_group(group))"),
                       ("group.pending = 0;", ""),
                       ("group.requires_scalar = false;", ""),
                       ("active->evidence.erase(proof);", ""))

        def private_reload(source):
            require_order(body(source, "class CellLifecycle"), "private:",
                          "bool requires_scalar = false;", "bool reload_scalar_group(const Group &group);")
            self.assertNotIn(compact("public: bool reload_scalar_group"), source)

        self.challenge(self.lifecycle_header, private_reload,
                       ("bool reload_scalar_group(const Group &group);",
                        "public: bool reload_scalar_group(const Group &group); private:"))
        self.assertEqual(body(self.lifecycle, "bool CellLifecycle::reload_scalar_group("), compact("""
            return group.requires_scalar && group.unloaded && group.resume_qualified && group.resume_rows &&
                available(group) && world.reload_cell(*group.resume_rows);
        """))

    def test_only_current_ticket_can_cancel_or_publish(self):
        require_order(self.header, "Ticket prepare_resume(const LevelResume &saved);",
                      "bool cancel(Ticket ticket);", "bool publish(Ticket ticket);",
                      "std::unique_ptr<Level> active; std::unique_ptr<Level> pending;")

        def check(source):
            self.assertEqual(body(source, "LevelTransition::at_boundary()"),
                             compact("return clock.valid() && clock.begun() == clock.completed();"))
            self.assertEqual(body(source, "LevelTransition::prepare("),
                             compact("return prepare_for(nullptr, draft, std::move(requested), seeds);"))
            require_order(body(source, "LevelTransition::prepare_for("),
                          "if (pending || !registry.frozen() || !at_boundary() || requested.empty()) { return 0; }",
                          "prepared_tick = clock.completed(); source_epoch = active_epoch();",
                          "pending = std::move(candidate); pending_owner = owner;",
                          "return pending->scene.world().epoch();")
            self.assertEqual(body(source, "LevelTransition::cancel("),
                             compact("return cancel_for(nullptr, ticket);"))
            self.assertEqual(body(source, "LevelTransition::publish("),
                             compact("return publish_for(nullptr, ticket);"))
            self.assertEqual(body(source, "LevelTransition::cancel_for("), compact("""
                if (!pending || pending_owner != owner || pending->scene.world().epoch() != ticket) { return false; }
                pending_owner = nullptr; pending.reset(); return true;
            """))
            self.assertEqual(body(source, "LevelTransition::publish_for("), compact("""
                if (!pending || pending_owner != owner || pending->scene.world().epoch() != ticket || !at_boundary() ||
                    clock.completed() != prepared_tick || active_epoch() != source_epoch) { return false; }
                pending_owner = nullptr; active.swap(pending); pending.reset(); return true;
            """))
            for name in ("world", "components", "cells", "instance", "active_epoch"):
                accessor = body(source, f"LevelTransition::{name}()")
                self.assertTrue(accessor.startswith(compact("return active ?")))
                self.assertNotIn("pending", accessor)

        self.challenge(self.transition, check,
                       ("clock.begun() == clock.completed()", "true"),
                       ("epoch() != ticket)", "epoch() == ticket)"),
                       ("epoch() != ticket ||", "epoch() == ticket ||"),
                       ("clock.completed() != prepared_tick", "false"),
                       ("active_epoch() != source_epoch", "false"),
                       ("active ? &active->scene.world()", "pending ? &pending->scene.world()"),
                       ("prepare_for(nullptr, draft, std::move(requested), seeds)",
                        "prepare_for(pending_owner, draft, std::move(requested), seeds)"),
                       ("pending_owner = owner;", ""),
                       ("cancel_for(nullptr, ticket)", "cancel_for(pending_owner, ticket)"),
                       ("publish_for(nullptr, ticket)", "publish_for(pending_owner, ticket)"),
                       ("pending_owner != owner || pending->scene.world().epoch() != ticket)",
                        "pending->scene.world().epoch() != ticket)"),
                       ("pending_owner != owner || pending->scene.world().epoch() != ticket ||",
                        "pending->scene.world().epoch() != ticket ||"),
                       ("epoch() != ticket) { return false; }", "epoch() != ticket) { pending.reset(); return false; }"),
                       ("active_epoch() != source_epoch) { return false; }",
                        "active_epoch() != source_epoch) { pending.reset(); return false; }"),
                       ("pending_owner = nullptr; pending.reset();", "pending.reset(); pending_owner = nullptr;"),
                       ("pending_owner = nullptr; active.swap(pending);", "active.swap(pending); pending_owner = nullptr;"))

    def test_authoring_publisher_uses_its_private_owner_route(self):
        def check(source):
            require_order(body(source, "AuthoringPublisher::~AuthoringPublisher()"),
                          "if (pending.ticket) { (void)destination.cancel_for(this, pending.ticket); }")
            require_order(body(source, "AuthoringPublisher::prepare("),
                          "candidate.ticket = destination.prepare_for(this, draft, std::move(cells), seeds);",
                          "if (candidate.ticket) { pending = candidate; }")
            require_order(body(source, "AuthoringPublisher::cancel("),
                          "if (!ticket || pending.ticket != ticket) { return false; }",
                          "pending = {}; return destination.cancel_for(this, ticket);")
            require_order(body(source, "AuthoringPublisher::publish("),
                          "if (!ticket || pending.ticket != ticket) { return false; }",
                          "if (!current(pending) || !destination.publish_for(this, ticket)) { "
                          "(void)cancel(ticket); return false; }",
                          "active = pending; pending = {}; return true;")

        self.challenge(self.publisher, check,
                       ("destination.cancel_for(this, pending.ticket)", "destination.cancel(pending.ticket)"),
                       ("destination.prepare_for(this, draft, std::move(cells), seeds)",
                        "destination.prepare(draft, std::move(cells), seeds)"),
                       ("destination.cancel_for(this, ticket)", "destination.cancel(ticket)"),
                       ("destination.publish_for(this, ticket)", "destination.publish(ticket)"),
                       ("!current(pending) || ", ""),
                       ("(void)cancel(ticket);", ""))


if __name__ == "__main__":
    unittest.main()
