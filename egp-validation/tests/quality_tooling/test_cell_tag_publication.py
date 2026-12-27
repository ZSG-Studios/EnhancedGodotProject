"""Portable publication controls for qualified tagged cell reloads."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


ROOT = Path(__file__).resolve().parents[3]
WORLD = ROOT / "egp-engine/core/egp_world"
LEVEL = WORLD / "level_transition.cpp"
SPARSE = WORLD / "sparse_tags.cpp"
DORMANT = ROOT / "egp-validation/tests/native_world/cell_tag_dormant_cases.h"


class CellTagPublicationTests(unittest.TestCase):
    def assert_controls(self, path, check, *mutations):
        source = (ROOT / path).read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(file=path.name, mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_direct_unload_and_reconstructed_controller_reserve_all_dormant_pairs(self):
        def check(source):
            self.assertEqual(body(source, "bool fits_tags("), compact("""
                const auto remaining = UINT64_MAX - store.revision();
                return live <= store.capacity() && dormant <= store.capacity() - live &&
                       charge <= remaining && live <= remaining - charge && dormant <= (remaining - charge - live) / 2;
            """))
            require_order(body(source, "LevelTransition::resume_groups("),
                          "std::size_t dormant = 0;",
                          "controller.tagged_controller != image.tags.has_value() || controller.tagged_controller != (store != nullptr)",
                          "for (const auto &[cell, group] : controller.groups) {",
                          "(group.pending && &group != completing)", """
                if (group.requires_tags != (group.unloaded && controller.tagged_controller)) { return std::nullopt; }
                if (group.unloaded) {
                    const auto &saved = proof->second;
                    if (saved.tagged.has_value() != group.requires_tags) { return std::nullopt; }
                    if (saved.tagged) {
                        if (!saved.valid_tags(image) || saved.tagged->size() > store->capacity() - dormant) {
                            return std::nullopt;
                        }
                        dormant += saved.tagged->size();
                    }
                }
            """, "(store && !fits_tags(*store, store->stored, dormant))",
                          "if (controller.linked_controller != bool(level.plan) || (level.plan && !valid_links(level, image, result))) {",
                          "if (dormant_count) { *dormant_count = dormant; }")
            require_order(body(source, "LevelTransition::unload_for_resume("),
                          "active->cells->tagged_controller != tagged || active->cells->linked_controller != linked",
                          "!resume_groups(*active, *before, nullptr, &dormant)",
                          "LevelResume::stage_unload(active->pinned, cell, *before, preserve_pose, scalar, tagged, active->plan.get())",
                          "departing > membership->stored || !fits_tags(*membership, membership->stored - departing, dormant + departing, departing)",
                          "auto staged = active->evidence;",
                          "staged.insert_or_assign(cell, std::move(*proof))",
                          "if (!required_targets(*active, &group) || !controller.deactivate_group(cell)) { return false; }",
                          "if (membership) { membership->prune_stale(); group.requires_tags = true; }",
                          "active->evidence.swap(staged);", "group.resume_qualified = true;")
            require_order(body(source, "LevelTransition::prepare_resume_impl("),
                          "saved.world.tags.has_value() != (policy != nullptr) || bool(saved.plan) != (expected != nullptr) || (expected && *saved.plan != *expected)",
                          "std::make_unique<Level>(registry, documents::Draft(saved.document))",
                          "candidate->scene.configure_tags(policy->declarations, policy->capacity)",
                          "!candidate->scene.restore(saved.world, clock.completed())",
                          "candidate->cells.emplace(candidate->scene.world(), candidate->pinned)",
                          "controller.tagged_controller = policy != nullptr;",
                          "candidate->plan = saved.plan;",
                          "controller.linked_controller = expected != nullptr;",
                          "candidate->evidence.emplace(cell, *proof);",
                          "group.requires_tags = proof->tagged.has_value();",
                          "!restored || *restored != saved.world || !resume_groups(*candidate, *restored)",
                          "pending = std::move(candidate);")

        self.assert_controls(LEVEL, check,
                             ("dormant <= (remaining - charge - live) / 2", "dormant <= remaining - charge - live"),
                             ("(group.pending && &group != completing)", "false"),
                             ("dormant += saved.tagged->size();", "dormant += 1;"),
                             ("*dormant_count = dormant;", "*dormant_count = 0;"),
                             ("membership->stored - departing, dormant + departing, departing",
                              "membership->stored - departing, departing, departing"),
                             ("scalar, tagged, active->plan.get());", "scalar, tagged, nullptr);"),
                             ("!required_targets(*active, &group) || !controller.deactivate_group(cell)",
                              "!controller.deactivate_group(cell)"),
                             ("(expected && *saved.plan != *expected)", "false"),
                             ("candidate->plan = saved.plan;", ""),
                             ("controller.linked_controller = expected != nullptr;",
                              "controller.linked_controller = false;"),
                             ("controller.tagged_controller = policy != nullptr;", "controller.tagged_controller = false;"),
                             ("group.requires_tags = proof->tagged.has_value();", "group.requires_tags = false;"),
                             ("|| !resume_groups(*candidate, *restored)", ""))

    def test_reload_excludes_only_the_current_group_and_publishes_once(self):
        def check(source):
            self.assertEqual(body(source, "LevelTransition::activate_for_resume_with_tags("),
                             compact("return activate_payload(expected_epoch, cell, ticket, scalar, true);"))
            self.assertEqual(body(source, "LevelTransition::activate_for_resume_with_links("),
                             compact("return active && activate_payload(expected_epoch, cell, ticket, scalar, active->cells->tagged_controller, true);"))
            reload = body(source, "LevelTransition::activate_payload(")
            for call in ("stage_reload(", "reload_payload_group(", "publish_reload("):
                self.assertEqual(reload.count(call), 1)
            require_order(reload,
                          """
                if (pending || !active || active_epoch() != expected_epoch || active->cells->tagged_controller != tagged ||
                        active->cells->linked_controller != linked) { return false; }
            """,
                          "controller.request(ticket) != &it->second || it->second.requires_tags != tagged",
                          "!resume_groups(*active, *before, &group, &dormant)",
                          """
                if (!group.unloaded || !group.resume_qualified || !group.resume_rows || proof == active->evidence.end() ||
                        !required_targets(*active, &group)) { return false; }
                const auto &links = proof->second.links;
                const auto &column = proof->second.scalar;
                if (column && (!scalar || column->type != *scalar)) { return false; }
            """,
                          "auto remaining = store.entries.max_size() - store.entries.size();",
                          "for (const auto *payload : { &column, &links }) {",
                          "if (incoming.rows.size() > remaining) { return false; }",
                          "remaining -= incoming.rows.size();",
                          "const auto key = std::make_pair(incoming.type.id, row.owner);",
                          "if (existing != store.entries.end() && store.world.alive(existing->second.owner)) { return false; }",
                          "if (!staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }).second) { return false; }",
                          "std::optional<SparseTags::Reload> staged_tags;")
            self.assertTrue(reload.endswith(compact("""
                std::optional<SparseTags::Reload> staged_tags;
                auto *membership = active->scene.tags();
                if (membership) {
                    const auto &pairs = *proof->second.tagged;
                    if (!membership->stage_reload(pairs, dormant - pairs.size(), staged_tags.emplace())) {
                        return false;
                    }
                }
                if (!controller.reload_payload_group(group)) { return false; }
                for (auto &[key, entry] : staged) { entry.owner = store.world.find(key.second); }
                store.prune_stale();
                store.entries.merge(staged);
                if (membership) { membership->publish_reload(*staged_tags); }
                group.pending = 0;
                group.unloaded = false;
                group.live = true;
                group.resume_qualified = false;
                group.requires_scalar = false;
                group.requires_tags = false;
                group.resume_rows.reset();
                active->evidence.erase(proof);
                return true;
            """)))

        self.assert_controls(LEVEL, check,
                             ("activate_payload(expected_epoch, cell, ticket, scalar, true)",
                              "activate_payload(expected_epoch, cell, ticket, scalar, false)"),
                             ("it->second.requires_tags != tagged || ", ""),
                             ("activate_payload(expected_epoch, cell, ticket, scalar, active->cells->tagged_controller, true);",
                              "activate_payload(expected_epoch, cell, ticket, scalar, false, true);"),
                             ("!required_targets(*active, &group))", "false)"),
                             ("!scalar || column->type != *scalar", "column->type != *scalar"),
                             ("{ &column, &links }", "{ &column }"),
                             ("remaining -= incoming.rows.size();", ""),
                             ("incoming.type.id, row.owner", "scalar->id, row.owner"),
                             ("{}, row.value, row.activation", "{}, row.value, {}"),
                             ("!resume_groups(*active, *before, &group, &dormant)", "!resume_groups(*active, *before)"),
                             ("dormant - pairs.size()", "0"),
                             ("dormant - pairs.size()", "dormant"),
                             ("std::optional<SparseTags::Reload> staged_tags;",
                              "controller.reload_payload_group(group); std::optional<SparseTags::Reload> staged_tags;"),
                             ("if (!controller.reload_payload_group(group))", "if (false)"),
                             ("membership->publish_reload(*staged_tags);", ""),
                             ("membership->publish_reload(*staged_tags);",
                              "membership->publish_reload(*staged_tags); if (!membership->size()) { return false; }"),
                             ("active->evidence.erase(proof);", ""))

    def test_tag_staging_checks_capacity_and_revision_then_swaps_preallocated_rows(self):
        def check(source):
            require_order(body(source, "SparseTags::stage_reload("), """
                if (!initialized || other_dormant > limit || pairs.size() > limit - other_dormant) { return false; }
                Reload candidate;
                candidate.columns = columns;
                candidate.stored = stored;
                candidate.changes = changes;
            """, """
                const auto remaining = UINT64_MAX - candidate.changes;
                if (candidate.stored > limit - other_dormant - pairs.size() || candidate.stored > remaining ||
                        pairs.size() + other_dormant > (remaining - candidate.stored) / 2) {
                    return false;
                }
            """, "candidate.bindings.reserve(pairs.size());",
                          "column->second.owners.try_emplace(id, Handle{});",
                          "candidate.bindings.emplace_back(id, &entry->second);",
                          "out.columns.swap(candidate.columns);", "out.bindings.swap(candidate.bindings);")
            require_order(source, "void SparseTags::publish_reload(Reload &staged) noexcept")
            self.assertEqual(body(source, "void SparseTags::publish_reload("), compact("""
                static_assert(noexcept(columns.swap(staged.columns)));
                for (const auto &[id, handle] : staged.bindings) { *handle = world.find(id); }
                columns.swap(staged.columns);
                stored = staged.stored;
                changes = staged.changes;
            """))

        self.assert_controls(SPARSE, check,
                             ("candidate.stored > limit - other_dormant - pairs.size()", "candidate.stored > limit - pairs.size()"),
                             ("pairs.size() + other_dormant > (remaining - candidate.stored) / 2",
                              "pairs.size() > (remaining - candidate.stored) / 2"),
                             ("candidate.bindings.emplace_back(id, &entry->second);", ""),
                             ("void SparseTags::publish_reload(Reload &staged) noexcept", "void SparseTags::publish_reload(Reload &staged)"),
                             ("*handle = world.find(id);", "*handle = Handle{};"),
                             ("columns.swap(staged.columns);", "columns = staged.columns;"))

    def test_tagged_controller_blocks_raw_payload_bypass(self):
        def check(source):
            self.assertEqual(body(source, "CellLifecycle::reload_payload_group("), compact("""
                return (linked_controller || group.requires_scalar || group.requires_tags) && group.unloaded &&
                       group.resume_qualified && group.resume_rows &&
                       available(group) && world.reload_cell(*group.resume_rows);
            """))
            require_order(body(source, "CellLifecycle::activate("),
                          "if (!group || (linked_controller && group->unloaded) || group->requires_scalar || group->requires_tags || !available(*group)) { return false; }",
                          "group->unloaded ? world.reload_cell(rows) : world.spawn_batch(group->records)")
            self.assertEqual(body(source, "CellLifecycle::deactivate(Cell cell)"),
                             compact("return !linked_controller && !tagged_controller && deactivate_group(cell);"))

        self.assert_controls(WORLD / "cell_lifecycle.cpp", check,
                             ("group.requires_scalar || group.requires_tags", "group.requires_scalar"),
                             ("linked_controller || group.requires_scalar", "group.requires_scalar"),
                             ("|| group->requires_tags ||", "||"),
                             ("(linked_controller && group->unloaded)", "linked_controller"),
                             ("(linked_controller && group->unloaded) || ", ""),
                             ("!linked_controller && !tagged_controller", "!linked_controller"),
                             ("!linked_controller && !tagged_controller", "!tagged_controller"))

    def test_fixture_keeps_one_other_dormant_pair_when_reloading_two_pairs(self):
        def check(source):
            require_order(source,
                          "const RuntimeTags seeds{ { { a, b, c }, 4 }, { { a, west_child }, { a, east_root }, { b, east_root }, { c, north_child } } };",
                          "!level.deactivate_for_resume_with_tags(north)", "!level.deactivate_for_resume_with_tags(east)")
            require_order(body(source, "inline bool restart("),
                          "level.prepare_resume_tagged(saved.proof, TagPolicy{ { a, b, c }, 3 })",
                          "const auto epoch = level.prepare_resume_tagged(saved.proof, TagPolicy{ { a, b, c }, 4 });",
                          "const auto other = cells.prepare(north); const auto first = cells.prepare(east);",
                          "level.activate_for_resume_with_tags(epoch, east, first) || !cells.cancel(other)",
                          "!level.activate_for_resume_with_tags(epoch, east, first)",
                          "tags.size() != 3",
                          "!tags.contains(world.find(east_root), a) || !tags.contains(world.find(east_root), b)",
                          "|| cells.active(north) || cells.member(north_child)",
                          "!level.activate_for_resume_with_tags(epoch, north, last)",
                          "tags.size() == 4 && tags.contains(world.find(north_child), c)")

        self.assert_controls(DORMANT, check,
                             ("{ b, east_root }, { c, north_child }", "{ b, east_root }"),
                             ("TagPolicy{ { a, b, c }, 3 }", "TagPolicy{ { a, b, c }, 4 }"),
                             ("|| !cells.cancel(other)", ""),
                             ("|| cells.active(north) || cells.member(north_child)", ""),
                             ("tags.size() == 4 && tags.contains(world.find(north_child), c)", "true"))


if __name__ == "__main__":
    unittest.main()
