"""Source controls for resume provenance in the actual cell controllers."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class ResumeControllerSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lifecycle = compact((ENGINE / "cell_lifecycle.cpp").read_text(encoding="utf-8"))
        cls.header = compact((ENGINE / "cell_lifecycle.h").read_text(encoding="utf-8"))
        cls.transition = compact((ENGINE / "level_transition.cpp").read_text(encoding="utf-8"))
        cls.transition_header = compact((ENGINE / "level_transition.h").read_text(encoding="utf-8"))
        cls.store = compact((ENGINE / "component_store.cpp").read_text(encoding="utf-8"))
        cls.resume = compact((ENGINE / "cell_resume.h").read_text(encoding="utf-8"))
        cls.world = compact((ENGINE / "world.h").read_text(encoding="utf-8"))
        cls.world_source = compact((ENGINE / "world.cpp").read_text(encoding="utf-8"))
        cls.move = compact((ENGINE / "cell_move.cpp").read_text(encoding="utf-8"))

    def check_mutants(self, source, verify, *mutants):
        verify(source)
        for old, new in mutants:
            with self.subTest(mutation=old):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, compact(new), 1))

    def test_direct_success_clears_qualification_only_after_world_accepts(self):
        def verify(source):
            self.assertEqual(body(source, "bool CellLifecycle::activate("), compact("""
                Group *group = request(ticket);
                if (!group || (linked_controller && group->unloaded) || group->requires_scalar || group->requires_tags || !available(*group)) {
                    return false;
                }
                if (group->resume_rows && (!group->unloaded || !group->resume_qualified)) {
                    return false;
                }
                const auto &rows = group->resume_rows ? *group->resume_rows : group->records;
                const bool published = group->records.empty() || (group->unloaded ? world.reload_cell(rows) : world.spawn_batch(group->records));
                if (!published) {
                    return false;
                }
                group->pending = 0;
                group->unloaded = false;
                group->live = true;
                group->resume_qualified = false;
                group->resume_rows.reset();
                return true;
            """))
            self.assertEqual(body(source, "bool CellLifecycle::deactivate("),
                             compact("return !linked_controller && !tagged_controller && deactivate_group(cell);"))
            self.assertEqual(body(source, "bool CellLifecycle::deactivate_group("), compact("""
                if (!active(cell)) { return false; }
                auto &group = groups.at(cell);
                if (!group.records.empty() && !world.unload_cell(group.records)) { return false; }
                group.live = false;
                group.unloaded = true;
                group.resume_qualified = false;
                return true;
            """))
            self.assertEqual(body(source, "bool CellLifecycle::cancel("), compact("""
                Group *group = request(ticket);
                if (!group) { return false; }
                group->pending = 0;
                return true;
            """))
            for entry in ("CellLifecycle::prepare(", "bool CellLifecycle::cancel("):
                operation = body(source, entry)
                self.assertNotIn("resume_qualified", operation)
                self.assertNotIn("resume_rows", operation)
                self.assertNotIn("requires_scalar", operation)
                self.assertNotIn("requires_tags", operation)

        self.check_mutants(
            self.lifecycle, verify,
            ("return !linked_controller && !tagged_controller && deactivate_group(cell);", "return deactivate_group(cell);"),
            ("!linked_controller && !tagged_controller && deactivate_group(cell)",
             "!tagged_controller && deactivate_group(cell)"),
            ("!linked_controller && !tagged_controller && deactivate_group(cell)",
             "!linked_controller && deactivate_group(cell)"),
            ("(linked_controller && group->unloaded) ||", ""),
            ("(linked_controller && group->unloaded) ||", "linked_controller ||"),
            ("group->pending = 0; return true;", "group->pending = 0; group->unloaded = false; return true;"),
            ("group->requires_tags || !available(*group)", "!available(*group)"),
            ("group->resume_qualified = false;", ""),
            ("group.resume_qualified = false;", ""),
            ("if (!published) { return false; }", "if (!published) { group->resume_qualified = false; return false; }"),
            ("if (!group.records.empty() && !world.unload_cell(group.records)) { return false; }",
             "group.resume_qualified = false; if (!group.records.empty() && !world.unload_cell(group.records)) { return false; }"),
            ("it->second.pending = next++;", "it->second.resume_qualified = false; it->second.pending = next++;"),
            ("group->pending = 0; return true;", "group->pending = 0; group->resume_qualified = false; return true;"),
            ("group->resume_rows.reset();", ""),
            ("world.reload_cell(rows)", "world.reload_cell(group->records)"),
            ("if (!published) { return false; }", "group->resume_rows.reset(); if (!published) { return false; }"),
            ("group->pending = 0; return true;", "group->pending = 0; group->resume_rows.reset(); return true;"),
            ("if (group->resume_rows && (!group->unloaded || !group->resume_qualified)) { return false; }", ""),
            ("if (!group || (linked_controller && group->unloaded) || group->requires_scalar || group->requires_tags || !available(*group)) { return false; }",
             "if (!group || !available(*group)) { return false; }"),
        )

    def test_resume_checks_current_group_provenance_even_at_same_tick(self):
        def verify(source):
            groups = body(source, "LevelTransition::resume_groups(")
            require_order(groups,
                          "if (!controller.valid() || !controller.resume_origin || controller.tagged_controller != image.tags.has_value() || "
                          "controller.tagged_controller != (store != nullptr) || (store && store->stored != store->size())) "
                          "{ return std::nullopt; }",
                          "if ((group.pending && &group != completing) || group.records.empty() || (group.live && group.unloaded) || "
                          "group.unloaded != group.resume_qualified) { return std::nullopt; }",
                          "const auto proof = level.evidence.find(cell);",
                          "if (group.unloaded && (proof == level.evidence.end() || proof->second.rows != group.records || "
                          "proof->second.resume_rows != group.resume_rows || "
                          "proof->second.members.size() != group.records.size())) { return std::nullopt; }",
                          "if (group.requires_scalar != (group.unloaded && proof->second.scalar.has_value()) || "
                          "(group.requires_scalar && !proof->second.valid_scalar(level.scene.types(), "
                          "level.scene.components()))) { return std::nullopt; }",
                          "if (group.requires_tags != (group.unloaded && controller.tagged_controller)) { return std::nullopt; }",
                          "if (saved.tagged.has_value() != group.requires_tags) { return std::nullopt; }",
                          "if (!saved.valid_tags(image) || saved.tagged->size() > store->capacity() - dormant) "
                          "{ return std::nullopt; }",
                          "dormant += saved.tagged->size();")
            for entry, flag in (("deactivate_for_resume", "false"), ("deactivate_for_resume_with_pose", "true")):
                self.assertEqual(body(source, f"bool LevelTransition::{entry}("),
                                 compact(f"return unload_for_resume(cell, {flag});"))
            self.assertEqual(body(source, "bool LevelTransition::deactivate_for_resume_with_tags("),
                             compact("return unload_for_resume(cell, true, scalar, true);"))
            qualify = body(source, "bool LevelTransition::unload_for_resume(")
            self.assertEqual(qualify, compact("""
                          if (pending || !active || active->cells->tagged_controller != tagged ||
                                  active->cells->linked_controller != linked || !active->cells->active(cell)) {
                              return false;
                          }
                          const auto before = capture();
                          std::size_t dormant = 0;
                          if (!before || !resume_groups(*active, *before, nullptr, &dormant)) {
                              return false;
                          }
                          auto proof = LevelResume::stage_unload(active->pinned, cell, *before, preserve_pose, scalar, tagged, active->plan.get());
                          if (!proof || (scalar && !proof->valid_scalar(registry, active->scene.components()))) {
                              return false;
                          }
                          auto *membership = active->scene.tags();
                          if (membership) {
                              const auto departing = proof->tagged->size();
                              if (departing > membership->stored ||
                                      !fits_tags(*membership, membership->stored - departing, dormant + departing, departing)) {
                                  return false;
                              }
                          }
                          auto staged = active->evidence;
                          const auto entry = staged.insert_or_assign(cell, std::move(*proof)).first;
                          auto &controller = *active->cells;
                          auto &group = controller.groups.at(cell);
                          if (!required_targets(*active, &group) || !controller.deactivate_group(cell)) {
                              return false;
                          }
                          if (membership) {
                              membership->prune_stale();
                              group.requires_tags = true;
                          }
                          if (scalar || entry->second.links) {
                              active->scene.components().prune_stale();
                              group.requires_scalar = scalar != nullptr;
                          }
                          group.resume_rows = entry->second.resume_rows;
                          active->evidence.swap(staged);
                          group.resume_qualified = true;
                          return true;
            """))
            self.assertEqual(body(source, "bool LevelTransition::at_boundary()"),
                             compact("return clock.valid() && clock.begun() == clock.completed();"))
            require_order(body(source, "LevelTransition::capture()"),
                          "if (!active || !at_boundary() || !active->cells->valid()) { return std::nullopt; }",
                          "return active->scene.capture(clock.completed());")
            require_order(body(source, "LevelTransition::capture_resume("),
                          "if (pending) { return std::nullopt; }",
                          "const auto states = resume_groups(*active, *image);")
            self.assertEqual(body(source, "LevelTransition::prepare_resume("),
                             compact("return prepare_resume_impl(saved, nullptr);"))
            self.assertEqual(body(source, "LevelTransition::prepare_resume_tagged("),
                             compact("return prepare_resume_impl(saved, &policy);"))
            self.assertEqual(body(source, "LevelTransition::deactivate_for_resume_with_links("),
                             compact("return active && unload_for_resume(cell, true, scalar, "
                                     "active->cells->tagged_controller, true);"))
            self.assertEqual(body(source, "LevelTransition::prepare_resume_linked("),
                             compact("return prepare_resume_impl(saved, policy, &expected);"))
            require_order(groups,
                          "if (controller.linked_controller != bool(level.plan) || "
                          "(level.plan && !valid_links(level, image, result))) { return std::nullopt; }",
                          "return result;")
            self.assertEqual(body(source, "LevelTransition::prepare_resume_bound("),
                             compact("return prepare_resume_impl(saved, policy, expected, &destination);"))
            resume = body(source, "LevelTransition::prepare_resume_impl(")
            guard = """
                if (active || pending || !registry.frozen() || !at_boundary() || saved.tick() != clock.completed() ||
                        saved.world.generator.has_value() != (destination != nullptr) ||
                        (destination && *saved.world.generator != destination->identity()) ||
                        saved.world.tags.has_value() != (policy != nullptr) || bool(saved.plan) != (expected != nullptr) ||
                        (expected && *saved.plan != *expected)) { return 0; }
            """
            self.assertTrue(resume.startswith(compact(guard)), "resume ownership and identity must gate admission")
            require_order(resume,
                          guard,
                          "auto candidate = destination ? "
                          "std::make_unique<Level>(registry, documents::Draft(saved.document), *destination) : "
                          "std::make_unique<Level>(registry, documents::Draft(saved.document));",
                          "if ((policy && !candidate->scene.configure_tags(policy->declarations, policy->capacity)) || "
                          "!candidate->scene.restore(saved.world, clock.completed())) { return 0; }",
                          "controller.tagged_controller = policy != nullptr;",
                          "candidate->plan = saved.plan;",
                          "controller.linked_controller = expected != nullptr;",
                          "if (const auto *proof = std::get_if<LevelResume::Unload>(&state->second)) { "
                          "candidate->evidence.emplace(cell, *proof); "
                          "group.requires_scalar = proof->scalar.has_value(); group.requires_tags = proof->tagged.has_value(); "
                          "group.resume_rows = proof->resume_rows; "
                          "group.unloaded = true; group.resume_qualified = true; }",
                          "if (!restored || *restored != saved.world || !resume_groups(*candidate, *restored)) { return 0; }",
                          "pending = std::move(candidate);")

        self.check_mutants(
            self.transition, verify,
            ("active->cells->linked_controller != linked || !active->cells->active(cell)", "!active->cells->active(cell)"),
            ("!required_targets(*active, &group) || !controller.deactivate_group(cell)", "!controller.deactivate_group(cell)"),
            ("controller.linked_controller != bool(level.plan) ||", ""),
            ("(level.plan && !valid_links(level, image, result))", "false"),
            ("(expected && *saved.plan != *expected)", "false"),
            ("(destination && *saved.world.generator != destination->identity())", "false"),
            ("saved.world.generator.has_value() != (destination != nullptr)", "false"),
            ("*saved.world.generator != destination->identity()",
             "saved.world.generator->backend != destination->identity().backend"),
            ("prepare_resume_impl(saved, policy, expected, &destination)",
             "prepare_resume_impl(saved, nullptr, expected, &destination)"),
            ("prepare_resume_impl(saved, policy, expected, &destination)",
             "prepare_resume_impl(saved, policy, nullptr, &destination)"),
            ("prepare_resume_impl(saved, policy, expected, &destination)",
             "prepare_resume_impl(saved, policy, expected)"),
            ("std::make_unique<Level>(registry, documents::Draft(saved.document), *destination)",
             "std::make_unique<Level>(registry, documents::Draft(saved.document), "
             "*terrain::GeneratorBinding::make(*saved.world.generator))"),
            ("auto candidate = destination ? std::make_unique<Level>(registry, documents::Draft(saved.document), *destination)",
             "auto candidate = saved.world.generator ? std::make_unique<Level>(registry, documents::Draft(saved.document), *destination)"),
            ("return prepare_resume_impl(saved, policy, &expected);", "return prepare_resume_impl(saved, policy);"),
            (" || !controller.resume_origin", ""),
            (" || controller.tagged_controller != image.tags.has_value()", ""),
            ("controller.tagged_controller != (store != nullptr) ||", ""),
            ("group.requires_tags != (group.unloaded && controller.tagged_controller)", "false"),
            ("saved.tagged.has_value() != group.requires_tags", "false"),
            ("!saved.valid_tags(image) ||", ""),
            ("active->cells->tagged_controller != tagged || active->cells->linked_controller != linked || !active->cells->active(cell)", "!active->cells->active(cell)"),
            ("return unload_for_resume(cell, true, scalar, true);", "return unload_for_resume(cell, true, scalar, false);"),
            ("return prepare_resume_impl(saved, &policy);", "return prepare_resume_impl(saved, nullptr);"),
            ("saved.world.tags.has_value() != (policy != nullptr)", "false"),
            ("policy && !candidate->scene.configure_tags(policy->declarations, policy->capacity)",
             "policy && !policy->declarations.empty() && "
             "!candidate->scene.configure_tags(policy->declarations, policy->capacity)"),
            ("candidate->scene.configure_tags(policy->declarations, policy->capacity)",
             "candidate->scene.configure_tags(policy->declarations, 4)"),
            ("group.requires_tags = proof->tagged.has_value();", ""),
            ("(group.pending && &group != completing) || group.records.empty()", "group.records.empty()"),
            ("&group != completing", "false"),
            ("group.requires_scalar = proof->scalar.has_value();", ""),
            ("scalar && !proof->valid_scalar(registry, active->scene.components())", "false"),
            ("group.unloaded != group.resume_qualified", "false"),
            ("if (!required_targets(*active, &group) || !controller.deactivate_group(cell)) { return false; }",
             "group.resume_qualified = true; if (!required_targets(*active, &group) || !controller.deactivate_group(cell)) { return false; }"),
            ("if (pending) { return std::nullopt; }", ""),
            ("*restored != saved.world || !resume_groups(*candidate, *restored)", "*restored != saved.world"),
            ("return unload_for_resume(cell, false);", "return unload_for_resume(cell, true);"),
            ("return unload_for_resume(cell, true);", "return unload_for_resume(cell, false);"),
            (" || proof->second.resume_rows != group.resume_rows", ""),
            ("group.resume_rows = proof->resume_rows;", ""),
            ("group.resume_rows = entry->second.resume_rows;", ""),
            ("const auto entry = staged.insert_or_assign(cell, std::move(*proof)).first;", ""),
            ("clock.begun() == clock.completed()", "true"),
        )

    def test_pose_allows_only_selected_parentless_root_translations(self):
        def verify(source):
            require_order(body(source, "struct Record"),
                          "StableId id; StableId parent; Vec3 local;",
                          "return id == other.id && parent == other.parent && local == other.local;")
            qualify = body(source, "static std::optional<Unload> stage_unload(")
            self.assertEqual(qualify, compact("""
                if (preserve_tags != before.tags.has_value() || (preserve_tags && !preserve_pose)) {
                    return std::nullopt;
                }
                const auto authored = pinned.activation_snapshot();
                if (!authored || cell == Cell{}) {
                    return std::nullopt;
                }
                Unload result;
                std::map<StableId, Record> expected;
                for (const auto &row : *authored) {
                    const auto member = pinned.member(row.id);
                    if (!member || member->owner != pinned.scene().instance) {
                        return std::nullopt;
                    }
                    if (member->cell == cell && !expected.emplace(row.id, row).second) {
                        return std::nullopt;
                    }
                    if (member->cell == cell) {
                        result.members.emplace(row.id, *member);
                    }
                }
                if (expected.empty()) {
                    return std::nullopt;
                }
                Snapshot live;
                for (const auto &row : before.records) {
                    const auto it = expected.find(row.id);
                    if (it == expected.end()) {
                        if (result.members.count(row.id) || result.members.count(row.parent)) {
                            return std::nullopt;
                        }
                        continue;
                    }
                    const auto &original = it->second;
                    if (row.parent != original.parent || (row.parent && !result.members.count(row.parent))) {
                        return std::nullopt;
                    }
                    if (row != original && (!preserve_pose || row.parent || result.members.at(row.id).placed_root != row.id)) {
                        return std::nullopt;
                    }
                    result.rows.push_back(original);
                    if (preserve_pose) {
                        live.push_back(row);
                    }
                    expected.erase(it);
                }
                if (!expected.empty()) {
                    return std::nullopt;
                }
                for (StableId id : before.retired_ids) {
                    if (result.members.count(id)) {
                        return std::nullopt;
                    }
                }
                if (plan && scalar && scalar->id == plan->schema.type.id) {
                    return std::nullopt;
                }
                if (scalar) {
                    result.scalar = ComponentColumn{ *scalar, {} };
                }
                for (const auto &column : before.components) {
                    for (const auto &row : column.rows) {
                        if (!result.members.count(row.owner)) {
                            continue;
                        }
                        if (plan && column.type == plan->schema.type) {
                            if (!result.links) {
                                result.links = ComponentColumn{ column.type, {} };
                            }
                            result.links->rows.push_back(row);
                            continue;
                        }
                        if (!scalar || column.type != *scalar) {
                            return std::nullopt;
                        }
                        result.scalar->rows.push_back(row);
                    }
                }
                if (before.tags) {
                    auto &pairs = result.tagged.emplace();
                    TagId previous_tag{};
                    for (const auto &column : *before.tags) {
                        if (column.tag <= previous_tag) {
                            return std::nullopt;
                        }
                        previous_tag = column.tag;
                        StableId previous_owner = 0;
                        for (StableId id : column.members) {
                            if (id <= previous_owner) {
                                return std::nullopt;
                            }
                            previous_owner = id;
                            if (result.members.count(id)) {
                                pairs.emplace_back(column.tag, id);
                            }
                        }
                    }
                }
                if (preserve_pose) {
                    result.resume_rows = std::make_shared<const Snapshot>(std::move(live));
                }
                return result;
            """))

        self.check_mutants(
            self.world + self.resume, verify,
            ("row.parent != original.parent || ", ""),
            ("!preserve_pose || row.parent ||", "!preserve_pose ||"),
            (" || result.members.at(row.id).placed_root != row.id", ""),
            ("if (row != original && (!preserve_pose ||", "if (row != original && ("),
            ("continue; } const auto &original = it->second;", "return std::nullopt; } const auto &original = it->second;"),
            ("if (!result.members.count(row.owner)) { continue; } if (plan && column.type == plan->schema.type)",
             "if (false) { continue; } if (plan && column.type == plan->schema.type)"),
            ("if (!scalar || column.type != *scalar)", "if (!scalar)"),
            ("if (!scalar || column.type != *scalar)", "if (false)"),
            ("if (plan && column.type == plan->schema.type)", "if (plan && column.type.id == plan->schema.type.id)"),
            ("result.links->rows.push_back(row);", "result.links->rows.push_back({ row.owner, row.value, {} });"),
            ("result.links->rows.push_back(row); continue;", "result.links->rows.push_back(row);"),
            ("result.scalar->rows.push_back(row);", ""),
            ("if (result.members.count(id)) { pairs.emplace_back(column.tag, id); }",
             "pairs.emplace_back(column.tag, id);"),
            ("preserve_tags != before.tags.has_value()", "false"),
            ("(preserve_tags && !preserve_pose)", "false"),
            ("if (id <= previous_owner) { return std::nullopt; }", ""),
            ("result.rows.push_back(original);", "result.rows.push_back(row);"),
            ("if (preserve_pose) { result.resume_rows =", "if (true) { result.resume_rows ="),
            ("if (expected.empty()) { return std::nullopt; } Snapshot live;",
             "if (expected.empty() || !before.components.empty()) { return std::nullopt; } Snapshot live;"),
        )

    def test_scalar_reload_stages_then_publishes_only_the_matching_request(self):
        def verify(source):
            self.assertEqual(body(source, "bool LevelTransition::deactivate_for_resume_with_scalar("),
                             compact("return unload_for_resume(cell, true, &scalar);"))
            self.assertEqual(body(source, "std::uint64_t LevelTransition::active_epoch("),
                             compact("return active ? active->scene.world().epoch() : 0;"))
            self.assertEqual(body(source, "bool LevelTransition::activate_for_resume_with_scalar("),
                             compact("return activate_payload(expected_epoch, cell, ticket, &scalar, false);"))
            self.assertEqual(body(source, "bool LevelTransition::activate_for_resume_with_tags("),
                             compact("return activate_payload(expected_epoch, cell, ticket, scalar, true);"))
            self.assertEqual(body(source, "bool LevelTransition::activate_for_resume_with_links("),
                             compact("return active && activate_payload(expected_epoch, cell, ticket, scalar, "
                                     "active->cells->tagged_controller, true);"))
            publish = body(source, "bool LevelTransition::activate_payload(")
            self.assertEqual(publish, compact("""
                if (pending || !active || active_epoch() != expected_epoch || active->cells->tagged_controller != tagged ||
                        active->cells->linked_controller != linked) {
                    return false;
                }
                auto &controller = *active->cells;
                const auto it = controller.groups.find(cell);
                if (it == controller.groups.end() || controller.request(ticket) != &it->second ||
                        it->second.requires_tags != tagged || it->second.requires_scalar != (scalar != nullptr)) {
                    return false;
                }
                auto &group = it->second;
                std::size_t dormant = 0;
                if (const auto before = capture(); !before || !resume_groups(*active, *before, &group, &dormant)) {
                    return false;
                }
                const auto proof = active->evidence.find(cell);
                if (!group.unloaded || !group.resume_qualified || !group.resume_rows || proof == active->evidence.end() ||
                        !required_targets(*active, &group)) {
                    return false;
                }
                const auto &links = proof->second.links;
                const auto &column = proof->second.scalar;
                if (column && (!scalar || column->type != *scalar)) {
                    return false;
                }
                auto &store = active->scene.components();
                auto remaining = store.entries.max_size() - store.entries.size();
                decltype(store.entries) staged(store.entries.key_comp(), store.entries.get_allocator());
                for (const auto *payload : { &column, &links }) {
                    if (!*payload) {
                        continue;
                    }
                    const auto &incoming = **payload;
                    if (incoming.rows.size() > remaining) {
                        return false;
                    }
                    remaining -= incoming.rows.size();
                    for (const auto &row : incoming.rows) {
                        const auto key = std::make_pair(incoming.type.id, row.owner);
                        const auto existing = store.entries.find(key);
                        if (existing != store.entries.end() && store.world.alive(existing->second.owner)) {
                            return false;
                        }
                        if (!staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }).second) {
                            return false;
                        }
                    }
                }
                std::optional<SparseTags::Reload> staged_tags;
                auto *membership = active->scene.tags();
                if (membership) {
                    const auto &pairs = *proof->second.tagged;
                    if (!membership->stage_reload(pairs, dormant - pairs.size(), staged_tags.emplace())) {
                        return false;
                    }
                }
                if (!controller.reload_payload_group(group)) {
                    return false;
                }
                for (auto &[key, entry] : staged) {
                    entry.owner = store.world.find(key.second);
                }
                store.prune_stale();
                store.entries.merge(staged);
                if (membership) {
                    membership->publish_reload(*staged_tags);
                }
                group.pending = 0;
                group.unloaded = false;
                group.live = true;
                group.resume_qualified = false;
                group.requires_scalar = false;
                group.requires_tags = false;
                group.resume_rows.reset();
                active->evidence.erase(proof);
                return true;
            """))
            self.assertEqual(source.count(compact("resume_groups(*active, *before, &group, &dormant)")), 1)

        self.check_mutants(
            self.transition, verify,
            ("|| active->cells->linked_controller != linked) { return false; }", ") { return false; }"),
            ("!group.unloaded || !group.resume_qualified || !group.resume_rows || proof == active->evidence.end() ||",
             "!group.resume_qualified || !group.resume_rows ||"),
            ("if (!group.unloaded || !group.resume_qualified || !group.resume_rows || proof == active->evidence.end() ||",
             "if (!group.resume_qualified || !group.resume_rows || proof == active->evidence.end() ||"),
            ("|| proof == active->evidence.end()", ""),
            ("!required_targets(*active, &group)) { return false; }", "false) { return false; }"),
            ("for (const auto *payload : { &column, &links })", "for (const auto *payload : { &column })"),
            ("for (const auto *payload : { &column, &links })", "for (const auto *payload : { &links })"),
            ("remaining -= incoming.rows.size();", ""),
            ("store.entries.merge(staged); if (membership)",
             "store.entries.merge(staged); if (!staged.empty()) { return false; } if (membership)"),
            ("active_epoch() != expected_epoch || active->cells->tagged_controller != tagged",
             "active_epoch() != expected_epoch"),
            ("return activate_payload(expected_epoch, cell, ticket, scalar, true);",
             "return activate_payload(expected_epoch, cell, ticket, scalar, false);"),
            ("it->second.requires_tags != tagged ||", ""),
            ("it->second.requires_scalar != (scalar != nullptr)", "false"),
            ("dormant - pairs.size()", "dormant"),
            ("if (membership) { membership->publish_reload(*staged_tags); }", ""),
            ("group.requires_tags = false;", ""),
            ("active_epoch() != expected_epoch", "false"),
            ("return active ? active->scene.world().epoch() : 0;", "return 1;"),
            ("controller.request(ticket) != &it->second", "!controller.request(ticket)"),
            ("it->second.requires_tags != tagged || it->second.requires_scalar != (scalar != nullptr)", "false"),
            ("resume_groups(*active, *before, &group, &dormant)", "resume_groups(*active, *before)"),
            ("column && (!scalar || column->type != *scalar)", "column && (!scalar || column->type.id != scalar->id)"),
            ("if (incoming.rows.size() > remaining) { return false; }", ""),
            ("store.entries.max_size() - store.entries.size()", "store.entries.max_size()"),
            ("decltype(store.entries) staged(store.entries.key_comp(), store.entries.get_allocator());",
             "auto staged = store.entries;"),
            ("decltype(store.entries) staged(store.entries.key_comp(), store.entries.get_allocator());",
             "decltype(store.entries) staged(store.entries.key_comp());"),
            ("if (existing != store.entries.end() && store.world.alive(existing->second.owner)) { return false; }", ""),
            ("staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation })",
             "store.entries.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation })"),
            ("staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation })",
             "staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, {} })"),
            ("ComponentStore::Entry{ {}, row.value, row.activation }",
             "ComponentStore::Entry{ {}, StableId{}, row.activation }"),
            ("!staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }).second",
             "(staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }), false)"),
            ("if (!controller.reload_payload_group(group)) { return false; }",
             "store.prune_stale(); if (!controller.reload_payload_group(group)) { return false; }"),
            ("!controller.reload_payload_group(group)", "!controller.activate(ticket)"),
            ("if (!controller.reload_payload_group(group)) { return false; }",
             "if (!controller.reload_payload_group(group)) { return false; } "
             "std::vector<StableId> bindings; bindings.reserve(2);"),
            ("entry.owner = store.world.find(key.second);", "entry.owner = store.world.find(key.first);"),
            ("entry.owner = store.world.find(key.second);",
             "entry.owner = store.world.find(key.second); if (!entry.owner) { return false; }"),
            ("for (auto &[key, entry] : staged) { entry.owner = store.world.find(key.second); } "
             "store.prune_stale(); store.entries.merge(staged);",
             "store.entries.merge(staged); for (auto &[key, entry] : staged) { "
             "entry.owner = store.world.find(key.second); } store.prune_stale();"),
            ("store.prune_stale(); store.entries.merge(staged);", "store.entries.merge(staged);"),
            ("store.entries.merge(staged);", "store.entries.swap(staged);"),
            ("group.pending = 0; group.unloaded = false; group.live = true; "
             "group.resume_qualified = false; group.requires_scalar = false;",
             "group.unloaded = false; group.live = true; group.resume_qualified = false; group.requires_scalar = false;"),
            ("group.requires_scalar = false;", ""),
            ("group.resume_rows.reset(); active->evidence.erase(proof);", "group.resume_rows.reset();"),
        )
        require_order(
            self.transition_header, "private:",
            "bool unload_for_resume(documents::Cell cell, bool preserve_pose, const TypeDescriptor *scalar = nullptr, bool tagged = false, bool linked = false);",
            "bool activate_payload(",
            "const CellLifecycle::Group *completing = nullptr, std::size_t *dormant_count = nullptr);",
        )
        self.assertEqual(body(self.lifecycle, "CellLifecycle::Group *CellLifecycle::request("), compact("""
            if (valid() && ticket) {
                for (auto &entry : groups) {
                    if (entry.second.pending == ticket) { return &entry.second; }
                }
            }
            return nullptr;
        """))
        def verify_reload(source):
            self.assertEqual(body(source, "bool CellLifecycle::reload_payload_group("), compact("""
                return (linked_controller || group.requires_scalar || group.requires_tags) && group.unloaded && group.resume_qualified &&
                       group.resume_rows && available(group) && world.reload_cell(*group.resume_rows);
            """))

        self.check_mutants(
            self.lifecycle, verify_reload,
            ("(linked_controller || group.requires_scalar || group.requires_tags)",
             "(group.requires_scalar || group.requires_tags)"),
            ("(linked_controller || group.requires_scalar || group.requires_tags)",
             "(linked_controller || group.requires_tags)"),
            ("(linked_controller || group.requires_scalar || group.requires_tags)",
             "(linked_controller || group.requires_scalar)"),
            ("(linked_controller || group.requires_scalar || group.requires_tags)", "group.requires_scalar"),
            ("group.unloaded && group.resume_qualified && group.resume_rows",
             "group.unloaded && group.resume_rows"),
            ("available(group) && world.reload_cell(*group.resume_rows)", "world.reload_cell(group.records)"),
        )
        self.assertEqual(body(self.store, "std::size_t ComponentStore::prune_stale("), compact("""
            return std::erase_if(entries, [this](const auto &item) { return !world.alive(item.second.owner); });
        """))
        self.assertEqual(body(self.world_source, "Handle World::find("), compact("""
            const auto it = state.entities.find(key);
            if (it == state.entities.end()) { return {}; }
            const auto index = it->second.slot;
            return { current_epoch, index, state.slots[index].generation };
        """))

    def test_tagged_mode_and_canonical_proof_include_empty_payloads(self):
        def verify_destination_api(source):
            require_order(
                source,
                "Ticket prepare_bound(terrain::GeneratorBinding destination, const documents::Draft &draft, "
                "std::vector<documents::Cell> cells, const ComponentSnapshot &components = {}, "
                "const RuntimeTags *initial = nullptr, const CellLinkPlan *plan = nullptr);",
                "Ticket prepare_resume_bound(terrain::GeneratorBinding destination, const LevelResume &saved, "
                "const TagPolicy *policy = nullptr, const CellLinkPlan *expected = nullptr);",
                "private:",
                "const CellLinkPlan *plan = nullptr, const terrain::GeneratorBinding *destination = nullptr);",
                "Ticket prepare_resume_impl(const LevelResume &saved, const TagPolicy *policy, "
                "const CellLinkPlan *expected = nullptr, const terrain::GeneratorBinding *destination = nullptr);",
            )

        self.check_mutants(
            self.transition_header, verify_destination_api,
            ("const CellLinkPlan *plan = nullptr, const terrain::GeneratorBinding *destination = nullptr);",
             "const CellLinkPlan *plan, const terrain::GeneratorBinding *destination);"),
            ("const CellLinkPlan *expected = nullptr, const terrain::GeneratorBinding *destination = nullptr);",
             "const CellLinkPlan *expected, const terrain::GeneratorBinding *destination);"),
        )

        def verify_entry(source):
            require_order(source,
                          "LevelTransition::Level::Level(TypeRegistry &types, const documents::Draft &draft) : "
                          "pinned(draft), scene(types) {}",
                          "LevelTransition::Level::Level(TypeRegistry &types, const documents::Draft &draft, "
                          "terrain::GeneratorBinding binding) : pinned(draft), scene(types, binding) {}")
            self.assertEqual(body(source, "LevelTransition::Ticket LevelTransition::prepare("),
                             compact("return prepare_for(nullptr, draft, std::move(requested), seeds);"))
            self.assertEqual(body(source, "LevelTransition::Ticket LevelTransition::prepare_tagged("),
                             compact("return prepare_for(nullptr, draft, std::move(requested), seeds, &initial);"))
            self.assertEqual(body(source, "LevelTransition::prepare_linked("), compact(
                "return prepare_for(nullptr, draft, std::move(requested), seeds, initial, &plan);"))
            self.assertEqual(body(source, "LevelTransition::prepare_bound("), compact(
                "return prepare_for(nullptr, draft, std::move(requested), seeds, initial, plan, &destination);"))
            prepare = body(source, "LevelTransition::Ticket LevelTransition::prepare_for(")
            self.assertNotIn("generator()", prepare)
            self.assertNotIn("GeneratorBinding::make(", prepare)
            require_order(prepare,
                          "if (pending || !registry.frozen() || !at_boundary() || requested.empty()) { return 0; }",
                          "std::sort(requested.begin(), requested.end());",
                          "if (std::adjacent_find(requested.begin(), requested.end()) != requested.end()) { return 0; }",
                          "auto candidate = destination ? std::make_unique<Level>(registry, draft, *destination) : "
                          "std::make_unique<Level>(registry, draft);",
                          "if (initial && (initial->seeds.size() > initial->policy.capacity || "
                          "!candidate->scene.configure_tags(initial->policy.declarations, initial->policy.capacity))) "
                          "{ return 0; }",
                          "candidate->cells->tagged_controller = initial != nullptr;",
                          "if (!ticket || !candidate->cells->activate(ticket)) { return 0; }",
                          "if ((initial || !seeds.empty()) && !scene.capture(clock.completed())) { return 0; }",
                          "pending = std::move(candidate);")

        self.check_mutants(
            self.transition, verify_entry,
            ("seeds, &initial);", "seeds);"),
            ("seeds, initial, plan, &destination);", "seeds, initial, plan);"),
            ("seeds, initial, plan, &destination);", "seeds, nullptr, plan, &destination);"),
            ("seeds, initial, plan, &destination);", "seeds, initial, nullptr, &destination);"),
            ("seeds, initial, plan, &destination);", "{}, initial, plan, &destination);"),
            ("seeds, initial, &plan);", "seeds, initial, nullptr);"),
            ("auto candidate = destination ? std::make_unique<Level>(registry, draft, *destination)",
             "auto candidate = active ? std::make_unique<Level>(registry, draft, *destination)"),
            ("std::make_unique<Level>(registry, draft, *destination)",
             "std::make_unique<Level>(registry, draft)"),
            ("pinned(draft), scene(types, binding) {}", "pinned(draft), scene(types) {}"),
            ("auto candidate = destination ? std::make_unique<Level>(registry, draft, *destination)",
             "auto unused = active->scene.world().generator(); "
             "auto candidate = destination ? std::make_unique<Level>(registry, draft, *destination)"),
            ("candidate->cells->tagged_controller = initial != nullptr;",
             "candidate->cells->tagged_controller = initial && !initial->seeds.empty();"),
            ("(initial || !seeds.empty()) && !scene.capture(clock.completed())",
             "!seeds.empty() && !scene.capture(clock.completed())"),
        )

        def verify_proof(source):
            require_order(body(source, "bool valid_tags("),
                          "if (!tagged || !resume_rows || !resident.tags) { return false; }",
                          "for (const auto &pair : *tagged)",
                          "if (tag == TagId{} || !owner || pair <= previous || column == resident.tags->end() || "
                          "column->tag != tag || !members.count(owner) || "
                          "!std::binary_search(resident.retired_ids.begin(), resident.retired_ids.end(), owner)) "
                          "{ return false; }",
                          "previous = pair;", "return true;")

        self.check_mutants(
            self.resume, verify_proof,
            ("if (!tagged || !resume_rows || !resident.tags)", "if (!resume_rows || !resident.tags)"),
            ("if (!tagged || !resume_rows || !resident.tags)", "if (!tagged || tagged->empty() || !resume_rows || !resident.tags)"),
            ("pair <= previous", "pair < previous"),
            ("column->tag != tag || !members.count(owner)", "column->tag != tag"),
            ("!std::binary_search(resident.retired_ids.begin(), resident.retired_ids.end(), owner)", "false"),
        )

    def test_ordinary_origin_and_resident_adoption_are_distinct(self):
        def verify(source):
            require_order(source,
                          "bool resume_qualified = false;", "bool resume_origin = true;",
                          "CellLifecycle::CellLifecycle(World &source, const documents::Draft &draft) : world(source)",
                          "initialize(draft, staging.snapshot());",
                          "CellLifecycle::CellLifecycle(World &source, const documents::Draft &draft, const Snapshot &live, "
                          "const std::vector<Cell> &active_cells) : world(source), resume_origin(false)")
            self.assertNotIn("resume_origin", body(source,
                "CellLifecycle::CellLifecycle(World &source, const documents::Draft &draft)"))
            self.assertEqual(body(source, "void CellLifecycle::adopt("), compact(
                "groups.swap(candidate.groups); membership.swap(candidate.membership); resume_origin = false;"))
            require_order(body(source, "bool CellLifecycle::fully_resident("),
                          "if (!group.live || group.pending || group.unloaded) { return false; }")
            require_order(body(source, "CellMovePublication::recover("),
                          "result->resident.reset(new CellLifecycle(result->world(), image->draft, "
                          "image->checkpoint->records, image->active_cells));")
            self.assertEqual(body(source, "CellMovePublication::prepare("), compact(
                "if (active->move) { return {}; } return stage(request, destination_ready);"))
            self.assertEqual(body(source, "CellMovePublication::prepare_successor("), compact(
                "if (!active->move || active->prior || request.operation == active->move->operation) { return {}; } "
                "return stage(request, destination_ready);"))
            require_order(body(source, "CellMovePublication::stage("),
                          "if (!destination_ready ||",
                          "auto moved = draft();",
                          "auto candidate = std::unique_ptr<CellLifecycle>(new CellLifecycle(world(), moved, "
                          "active->checkpoint->records, active->active_cells));",
                          "if (!candidate->valid()) { return {}; }",
                          "const auto after = candidate->member(id);",
                          "pending = std::make_unique<Pending>(Pending{ ticket, active, std::move(successor), "
                          "std::move(candidate),")
            require_order(body(source, "CellMovePublication::publish("),
                          "if (!pending || pending->ticket != ticket) { return {}; }",
                          "auto staged = std::move(pending);", "!unchanged()) { return {}; }",
                          "resident->adopt(*staged->cells);", "active.swap(staged->successor);")

        self.check_mutants(
            self.header + self.lifecycle + self.move, verify,
            ("bool resume_qualified = false;", "bool resume_qualified = true;"),
            ("bool resume_origin = true;", "bool resume_origin = false;"),
            ("resume_origin(false)", "resume_origin(true)"),
            ("resume_origin = false;", "resume_origin = candidate.resume_origin;"),
            ("resume_origin = false;", "resume_origin = false; next = candidate.next;"),
            ("!group.live || group.pending || group.unloaded", "!group.live || group.unloaded"),
            ("result->world(), image->draft, image->checkpoint->records, image->active_cells",
             "result->world(), image->draft"),
            ("if (active->move) { return {}; } return stage(request, destination_ready);",
             "if (active->move) { return {}; } return stage(request, true);"),
            ("request.operation == active->move->operation) { return {}; } return stage(request, destination_ready);",
             "request.operation == active->move->operation) { return {}; } return prepare(request, destination_ready);"),
            ("new CellLifecycle(world(), moved, active->checkpoint->records, active->active_cells)",
             "new CellLifecycle(world(), moved)"),
            ("if (!candidate->valid()) { return {}; }", ""),
            ("Pending{ ticket, active, std::move(successor), std::move(candidate),",
             "Pending{ ticket, active, std::move(successor), {},"),
            ("if (!pending || pending->ticket != ticket) { return {}; }", "if (!pending) { return {}; }"),
            ("resident->adopt(*staged->cells); active.swap(staged->successor);",
             "active.swap(staged->successor); resident->adopt(*staged->cells);"),
        )
