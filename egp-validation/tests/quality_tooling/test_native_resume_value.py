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
                          "std::optional<ComponentColumn> links;",
                          "using Groups = std::map<Cell, std::variant<NeverActivated, Resident, Unload>>;",
                          "const documents::Checkpoint document; const WorldCheckpoint world; const Groups groups;",
                          "const std::shared_ptr<const CellLinkPlan> plan;",
                          "const std::shared_ptr<const CellLinkPlan> &links) : "
                          "document(source), world(saved), groups(states), plan(links) {}")
            self.assertEqual(public.count("LevelResume("), 1)
            require_order(public, "LevelResume(const LevelResume &) = default;",
                          "LevelResume &operator=(const LevelResume &) = delete;",
                          "std::uint64_t tick() const noexcept { return world.tick; }")

        self.challenge(self.value, check,
                       ("const WorldCheckpoint world;", "const WorldCheckpoint &world;"),
                       ("std::shared_ptr<const Snapshot> resume_rows;", "const Snapshot *resume_rows;"),
                       ("std::optional<ComponentColumn> scalar;", "const ComponentColumn *scalar;"),
                       ("std::optional<ComponentColumn> links;", ""),
                       ("const std::shared_ptr<const CellLinkPlan> plan;", "const std::shared_ptr<CellLinkPlan> plan;"),
                       ("plan(links)", "plan()"),
                       ("groups(states)", "groups()"),
                       ("public:", "public: LevelResume(const WorldCheckpoint &);"),
                       ("return world.tick;", "return 0;"))

    def test_unload_separates_authored_rows_from_opt_in_root_pose(self):
        def check(stage):
            require_order(stage,
                          "if (preserve_tags != before.tags.has_value() || (preserve_tags && !preserve_pose)) "
                          "{ return std::nullopt; }",
                          "const auto authored = pinned.activation_snapshot();",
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
                          "if (plan && scalar && scalar->id == plan->schema.type.id) { return std::nullopt; }",
                          "if (scalar) { result.scalar = ComponentColumn{ *scalar, {} }; }",
                          "for (const auto &column : before.components) { for (const auto &row : column.rows) {",
                          "if (!result.members.count(row.owner)) { continue; }",
                          "if (plan && column.type == plan->schema.type) { "
                          "if (!result.links) { result.links = ComponentColumn{ column.type, {} }; } "
                          "result.links->rows.push_back(row); continue; }",
                          "if (!scalar || column.type != *scalar) { return std::nullopt; }",
                          "result.scalar->rows.push_back(row);",
                          "if (before.tags) { auto &pairs = result.tagged.emplace();",
                          "if (column.tag <= previous_tag) { return std::nullopt; }",
                          "for (StableId id : column.members)",
                          "if (id <= previous_owner) { return std::nullopt; } previous_owner = id;",
                          "if (result.members.count(id)) { pairs.emplace_back(column.tag, id); }",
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
                       ("scalar->id == plan->schema.type.id", "false"),
                       ("column.type == plan->schema.type", "column.type.id == plan->schema.type.id"),
                       ("result.links->rows.push_back(row);", "result.scalar->rows.push_back(row);"),
                       ("result.links->rows.push_back(row); continue;", "result.links->rows.push_back(row);"),
                       ("ComponentColumn{ *scalar, {} }", "ComponentColumn{}"),
                       ("if (before.tags)", "if (false)"),
                       ("preserve_tags != before.tags.has_value()", "false"),
                       ("pairs.emplace_back(column.tag, id);", "pairs.emplace_back(column.tag, previous_tag);"))

    def test_linked_prepare_owns_an_immutable_plan_before_issuing_a_ticket(self):
        def check(source):
            self.assertEqual(body(source, "LevelTransition::prepare_linked("),
                             compact("return prepare_for(nullptr, draft, std::move(requested), seeds, initial, &plan);"))
            require_order(body(source, "LevelTransition::prepare_for("),
                          "if (plan) { candidate->plan = std::make_shared<const CellLinkPlan>(*plan); "
                          "candidate->cells->linked_controller = true; "
                          "const auto image = scene.capture(clock.completed()); "
                          "if (!image || !resume_groups(*candidate, *image)) { return 0; } }",
                          "prepared_tick = clock.completed(); source_epoch = active_epoch(); "
                          "pending = std::move(candidate); pending_owner = owner; return pending->scene.world().epoch();")

        self.challenge(self.transition, check,
                       ("seeds, initial, &plan);", "seeds, initial, nullptr);"),
                       ("std::make_shared<const CellLinkPlan>(*plan)", "std::make_shared<CellLinkPlan>(*plan)"),
                       ("candidate->cells->linked_controller = true;", ""),
                       ("!resume_groups(*candidate, *image)", "false"),
                       ("candidate->plan = std::make_shared<const CellLinkPlan>(*plan);",
                        "pending = std::move(candidate); candidate->plan = std::make_shared<const CellLinkPlan>(*plan);"))

        def check_plan(source):
            require_order(body(source, "struct CellLinkPlan"),
                          "const documents::Pin entry;", "const CellLinkField schema;",
                          "const std::vector<CellLinkBinding> bindings;")

        values = compact((WORLD / "cell_link_values.h").read_text(encoding="utf-8"))
        self.challenge(values, check_plan,
                       ("const documents::Pin entry;", "documents::Pin entry;"),
                       ("const CellLinkField schema;", "CellLinkField schema;"),
                       ("const std::vector<CellLinkBinding> bindings;", "const std::vector<CellLinkBinding> &bindings;"))

    def test_capture_precedes_removal_and_never_uses_pending(self):
        def check(source):
            for name, allowed in (("deactivate_for_resume", "false"), ("deactivate_for_resume_with_pose", "true")):
                self.assertEqual(body(source, f"bool LevelTransition::{name}("),
                                 compact(f"return unload_for_resume(cell, {allowed});"))
            self.assertEqual(body(source, "bool LevelTransition::deactivate_for_resume_with_scalar("),
                             compact("return unload_for_resume(cell, true, &scalar);"))
            self.assertEqual(body(source, "bool LevelTransition::deactivate_for_resume_with_tags("),
                             compact("return unload_for_resume(cell, true, scalar, true);"))
            self.assertEqual(body(source, "bool LevelTransition::deactivate_for_resume_with_links("),
                             compact("return active && unload_for_resume(cell, true, scalar, active->cells->tagged_controller, true);"))
            remove = body(source, "bool LevelTransition::unload_for_resume(")
            require_order(remove, "if (pending || !active || active->cells->tagged_controller != tagged || "
                          "active->cells->linked_controller != linked || !active->cells->active(cell)) { return false; }",
                          "const auto before = capture(); std::size_t dormant = 0; "
                          "if (!before || !resume_groups(*active, *before, nullptr, &dormant))"
                          "{ return false; } auto proof = LevelResume::stage_unload(active->pinned, cell, *before, preserve_pose, scalar, tagged, active->plan.get());"
                          "if (!proof || (scalar && !proof->valid_scalar(registry, active->scene.components()))) { return false; }",
                          "if (departing > membership->stored || "
                          "!fits_tags(*membership, membership->stored - departing, dormant + departing, departing)) { return false; }",
                          "auto staged = active->evidence;",
                          "const auto entry = staged.insert_or_assign(cell, std::move(*proof)).first;",
                          "if (!required_targets(*active, &group) || !controller.deactivate_group(cell)) { return false; } "
                          "if (membership) { membership->prune_stale(); group.requires_tags = true; } "
                          "if (scalar || entry->second.links) { active->scene.components().prune_stale(); "
                          "group.requires_scalar = scalar != nullptr; } "
                          "group.resume_rows = entry->second.resume_rows;",
                          "active->evidence.swap(staged); group.resume_qualified = true; return true;")
            self.assertEqual(remove.count("deactivate_group("), 1)
            self.assertNotIn("deactivate(", remove)
            self.assertEqual(body(source, "LevelTransition::capture_resume()"), compact("""
                if (pending) { return std::nullopt; }
                const auto image = capture();
                if (!image) { return std::nullopt; }
                const auto states = resume_groups(*active, *image);
                const auto document = active->pinned.save();
                if (!states || !document) { return std::nullopt; }
                return LevelResume(*document, *image, *states, active->plan);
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
                       (" || !controller.deactivate_group(cell)", ""),
                       ("!required_targets(*active, &group) || !controller.deactivate_group(cell)",
                        "!controller.deactivate_group(cell) || !required_targets(*active, &group)"),
                       ("scalar, tagged, active->plan.get()", "scalar, tagged, nullptr"),
                       ("group.requires_scalar = scalar != nullptr;", "group.requires_scalar = true;"),
                       ("*states, active->plan", "*states, nullptr"),
                       ("const auto before = capture(); std::size_t dormant = 0;",
                        "active->cells->deactivate(cell); const auto before = capture(); std::size_t dormant = 0;"),
                       ("!resume_groups(*active, *before, nullptr, &dormant)", "false"),
                       ("unload_for_resume(cell, true, scalar, true)", "unload_for_resume(cell, true, scalar, false)"),
                       ("dormant + departing, departing", "dormant, departing"),
                       ("if (pending) { return std::nullopt; }", ""),
                       ("active->scene.capture(clock.completed())", "active->scene.capture(clock.begun())"))

    def test_every_pinned_row_and_only_proven_reservations(self):
        def check(groups):
            require_order(groups, "if (!controller.valid() || !controller.resume_origin || "
                          "controller.tagged_controller != image.tags.has_value() || "
                          "controller.tagged_controller != (store != nullptr) || (store && store->stored != store->size()))",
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
                          "if (group.requires_tags != (group.unloaded && controller.tagged_controller)) { return std::nullopt; }",
                          "if (saved.tagged.has_value() != group.requires_tags) { return std::nullopt; }",
                          "if (!saved.valid_tags(image) || saved.tagged->size() > store->capacity() - dormant) "
                          "{ return std::nullopt; } dormant += saved.tagged->size();",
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
            """, "if (!expected.empty() || residents != image.records.size() || "
                 "(store && !fits_tags(*store, store->stored, dormant))) { return std::nullopt; } "
                 "if (controller.linked_controller != bool(level.plan) || (level.plan && !valid_links(level, image, result))) "
                 "{ return std::nullopt; } if (dormant_count) { *dormant_count = dormant; } return result;")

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
                       ("image.retired_ids.end(), row.id) != group.unloaded)", "image.retired_ids.end(), row.id) && !group.unloaded)"),
                       ("saved.tagged.has_value() != group.requires_tags", "false"),
                       ("!saved.valid_tags(image) ||", ""),
                       ("dormant += saved.tagged->size();", ""),
                       ("controller.linked_controller != bool(level.plan)", "false"),
                       ("!valid_links(level, image, result)", "false"),
                       ("LevelResume::NeverActivated{}", "LevelResume::Unload{}"),
                       ("!expected.empty()", "false"),
                       ("residents != image.records.size()", "false"))

    def test_fresh_candidate_restores_before_binding_and_stays_private(self):
        def check_forwarding(source):
            for entry, arguments in (
                ("prepare_resume", "saved, nullptr"),
                ("prepare_resume_tagged", "saved, &policy"),
                ("prepare_resume_linked", "saved, policy, &expected"),
                ("prepare_resume_bound", "saved, policy, expected, &destination"),
            ):
                self.assertEqual(body(source, f"LevelTransition::{entry}("),
                                 compact(f"return prepare_resume_impl({arguments});"))

        self.challenge(
            self.transition, check_forwarding,
            ("prepare_resume_impl(saved, nullptr);",
             "prepare_resume_impl(saved, nullptr, nullptr, &destination);"),
            ("prepare_resume_impl(saved, &policy);", "prepare_resume_impl(saved, nullptr);"),
            ("prepare_resume_impl(saved, policy, &expected);", "prepare_resume_impl(saved, policy);"),
            ("prepare_resume_impl(saved, policy, expected, &destination);",
             "prepare_resume_impl(saved, policy, expected);"),
            ("prepare_resume_impl(saved, policy, expected, &destination);",
             "prepare_resume_impl(saved, nullptr, expected, &destination);"),
            ("prepare_resume_impl(saved, policy, expected, &destination);",
             "prepare_resume_impl(saved, policy, nullptr, &destination);"),
        )

        def check(prepare):
            self.assertEqual(prepare, compact("""
                if (active || pending || !registry.frozen() || !at_boundary() || saved.tick() != clock.completed() ||
                        saved.world.generator.has_value() != (destination != nullptr) ||
                        (destination && *saved.world.generator != destination->identity()) ||
                        saved.world.tags.has_value() != (policy != nullptr) || bool(saved.plan) != (expected != nullptr) ||
                        (expected && *saved.plan != *expected)) {
                    return 0;
                }
                auto candidate = destination ? std::make_unique<Level>(registry, documents::Draft(saved.document), *destination) :
                        std::make_unique<Level>(registry, documents::Draft(saved.document));
                if ((policy && !candidate->scene.configure_tags(policy->declarations, policy->capacity)) ||
                        !candidate->scene.restore(saved.world, clock.completed())) { return 0; }
                auto &controller = candidate->cells.emplace(candidate->scene.world(), candidate->pinned);
                controller.tagged_controller = policy != nullptr;
                candidate->plan = saved.plan;
                controller.linked_controller = expected != nullptr;
                if (!controller.valid() || controller.groups.size() != saved.groups.size()) { return 0; }
                for (auto &[cell, group] : controller.groups) {
                    const auto state = saved.groups.find(cell);
                    if (state == saved.groups.end() || state->second.valueless_by_exception()) { return 0; }
                    group.live = std::holds_alternative<LevelResume::Resident>(state->second);
                    if (const auto *proof = std::get_if<LevelResume::Unload>(&state->second)) {
                        candidate->evidence.emplace(cell, *proof);
                        group.requires_scalar = proof->scalar.has_value();
                        group.requires_tags = proof->tagged.has_value();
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

        self.challenge(body(self.transition, "LevelTransition::prepare_resume_impl("), check,
                       ("active || pending", "pending"),
                       ("saved.tick() != clock.completed()", "false"),
                       ("saved.world.generator.has_value() != (destination != nullptr)", "false"),
                       ("saved.world.generator.has_value() != (destination != nullptr)",
                        "saved.world.generator.has_value() && !destination"),
                       ("(destination && *saved.world.generator != destination->identity())", "false"),
                       ("destination && *saved.world.generator != destination->identity()",
                        "destination && saved.world.generator->backend != destination->identity().backend"),
                       ("auto candidate = destination ?", "auto candidate = saved.world.generator ?"),
                       ("documents::Draft(saved.document), *destination)",
                        "documents::Draft(saved.document), *terrain::GeneratorBinding::make(*saved.world.generator))"),
                       ("if (active || pending || !registry.frozen()",
                        "auto unused = std::make_unique<Level>(registry, documents::Draft(saved.document)); "
                        "if (active || pending || !registry.frozen()"),
                       ("controller.groups.size() != saved.groups.size()", "false"),
                       ("std::get_if<LevelResume::Unload>", "std::get_if<LevelResume::Resident>"),
                       ("group.resume_rows = proof->resume_rows;", ""),
                       ("group.requires_scalar = proof->scalar.has_value();", ""),
                       ("group.requires_tags = proof->tagged.has_value();", "group.requires_tags = policy != nullptr;"),
                       ("saved.world.tags.has_value() != (policy != nullptr)", "false"),
                       ("bool(saved.plan) != (expected != nullptr)", "false"),
                       ("*saved.plan != *expected", "false"),
                       ("candidate->plan = saved.plan;", ""),
                       ("controller.linked_controller = expected != nullptr;", "controller.linked_controller = false;"),
                       ("policy->declarations, policy->capacity", "policy->declarations, 0"),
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
                "if (!group || (linked_controller && group->unloaded) || group->requires_scalar || "
                "group->requires_tags || !available(*group)) { return false; }",
                "if (group->resume_rows && (!group->unloaded || !group->resume_qualified)) { return false; }",
                "const auto &rows = group->resume_rows ? *group->resume_rows : group->records;",
                "group->unloaded ? world.reload_cell(rows) : world.spawn_batch(group->records)",
                "if (!published) { return false; }",
                "group->unloaded = false; group->live = true; group->resume_qualified = false; "
                "group->resume_rows.reset(); return true;",
            )

        self.challenge(body(self.lifecycle, "bool CellLifecycle::activate("), check,
                       ("group->requires_scalar ||", ""),
                       ("group->requires_tags ||", ""),
                       ("(linked_controller && group->unloaded) ||", ""),
                       ("linked_controller && group->unloaded", "linked_controller"),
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
        def check_routes(source):
            self.assertEqual(body(source, "bool LevelTransition::activate_for_resume_with_scalar("),
                             compact("return activate_payload(expected_epoch, cell, ticket, &scalar, false);"))
            self.assertEqual(body(source, "bool LevelTransition::activate_for_resume_with_tags("),
                             compact("return activate_payload(expected_epoch, cell, ticket, scalar, true);"))
            self.assertEqual(body(source, "bool LevelTransition::activate_for_resume_with_links("),
                             compact("return active && activate_payload(expected_epoch, cell, ticket, scalar, "
                                     "active->cells->tagged_controller, true);"))

        self.challenge(self.transition, check_routes,
                       ("activate_payload(expected_epoch, cell, ticket, &scalar, false)",
                        "activate_payload(expected_epoch, cell, ticket, &scalar, true)"),
                       ("activate_payload(expected_epoch, cell, ticket, scalar, true)",
                        "activate_payload(expected_epoch, cell, ticket, scalar, false)"),
                       ("activate_payload(expected_epoch, cell, ticket, scalar, true)",
                        "activate_payload(expected_epoch, cell, ticket, nullptr, true)"),
                       ("activate_payload(expected_epoch, cell, ticket, scalar, active->cells->tagged_controller, true)",
                        "activate_payload(expected_epoch, cell, ticket, scalar, false, true)"))

        def check(activate):
            self.assertEqual(activate, compact("""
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
                        !required_targets(*active, &group)) { return false; }
                const auto &links = proof->second.links;
                const auto &column = proof->second.scalar;
                if (column && (!scalar || column->type != *scalar)) { return false; }
                auto &store = active->scene.components();
                auto remaining = store.entries.max_size() - store.entries.size();
                decltype(store.entries) staged(store.entries.key_comp(), store.entries.get_allocator());
                for (const auto *payload : { &column, &links }) {
                    if (!*payload) { continue; }
                    const auto &incoming = **payload;
                    if (incoming.rows.size() > remaining) { return false; }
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
                    if (!membership->stage_reload(pairs, dormant - pairs.size(), staged_tags.emplace())) { return false; }
                }
                if (!controller.reload_payload_group(group)) { return false; }
                for (auto &[key, entry] : staged) {
                    entry.owner = store.world.find(key.second);
                }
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
            """))

        self.challenge(body(self.transition, "bool LevelTransition::activate_payload("), check,
                       ("active_epoch() != expected_epoch", "false"),
                       ("controller.request(ticket) != &it->second", "!controller.request(ticket)"),
                       ("it->second.requires_scalar != (scalar != nullptr)", "false"),
                       ("it->second.requires_tags != tagged", "false"),
                       ("active->cells->tagged_controller != tagged", "false"),
                       ("active->cells->linked_controller != linked", "false"),
                       ("if (const auto before = capture(); !before || !resume_groups(*active, *before, &group, &dormant))",
                        "const auto before = capture(); if (!before || !resume_groups(*active, *before, &group, &dormant))"),
                       ("resume_groups(*active, *before, &group, &dormant)", "resume_groups(*active, *before, nullptr, &dormant)"),
                       ("active->evidence.find(cell)", "active->evidence.begin()"),
                       (" || proof == active->evidence.end()", ""),
                       (" || !required_targets(*active, &group)", ""),
                       ("!scalar || column->type != *scalar", "column->type != *scalar"),
                       ("column->type != *scalar", "column->type.id != scalar->id"),
                       ("store.entries.max_size() - store.entries.size()", "store.entries.max_size()"),
                       ("{ &column, &links }", "{ &column, &column }"),
                       ("const auto &incoming = **payload;", "const auto &incoming = *column;"),
                       ("if (incoming.rows.size() > remaining) { return false; }", ""),
                       ("remaining -= incoming.rows.size();", ""),
                       ("decltype(store.entries) staged(store.entries.key_comp(), store.entries.get_allocator());",
                        "auto staged = store.entries;"),
                       ("store.entries.key_comp(), store.entries.get_allocator()", "store.entries.key_comp()"),
                       ("store.entries.key_comp(), store.entries.get_allocator()", "store.entries.get_allocator()"),
                       ("std::make_pair(incoming.type.id, row.owner)", "std::make_pair(incoming.type.id, row.value)"),
                       ("std::make_pair(incoming.type.id, row.owner)", "std::make_pair(column->type.id, row.owner)"),
                       ("store.entries.find(key)", "staged.find(key)"),
                       (" && store.world.alive(existing->second.owner)", ""),
                       ("if (existing != store.entries.end() && store.world.alive(existing->second.owner)) "
                        "{ return false; }", ""),
                       ("if (!staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }).second) "
                        "{ return false; }", "staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation });"),
                       ("staged.try_emplace(", "store.entries.try_emplace("),
                       ("{}, row.value, row.activation", "{}, row.value, ComponentSwitch{ true }"),
                       ("{}, row.value, row.activation", "{}, StableId{}, row.activation"),
                       ("!controller.reload_payload_group(group)", "!controller.activate(ticket)"),
                       ("dormant - pairs.size()", "dormant"),
                       ("if (!membership->stage_reload(pairs, dormant - pairs.size(), staged_tags.emplace())) { return false; }",
                        "(void)membership->stage_reload(pairs, dormant - pairs.size(), staged_tags.emplace());"),
                       ("membership->publish_reload(*staged_tags);", ""),
                       ("store.entries.merge(staged);", "store.entries.merge(staged); if (!staged.empty()) { return false; }"),
                       ("store.entries.merge(staged);", "store.entries.merge(staged); staged_tags.emplace();"),
                       ("entry.owner = store.world.find(key.second);", ""),
                       ("store.world.find(key.second)", "store.world.find(entry.value)"),
                       ("store.prune_stale();", ""),
                       ("store.entries.merge(staged);", ""),
                       ("store.prune_stale(); store.entries.merge(staged);",
                        "store.entries.merge(staged); store.prune_stale();"),
                       ("if (!controller.reload_payload_group(group))",
                        "store.prune_stale(); if (!controller.reload_payload_group(group))"),
                       ("group.pending = 0;", ""),
                       ("group.requires_scalar = false;", ""),
                       ("group.requires_tags = false;", ""),
                       ("active->evidence.erase(proof);", ""))

        def private_reload(source):
            require_order(body(source, "class CellLifecycle"), "private:",
                          "bool requires_scalar = false;", "bool requires_tags = false;",
                          "bool reload_payload_group(const Group &group);")
            self.assertNotIn(compact("public: bool reload_payload_group"), source)

        self.challenge(self.lifecycle_header, private_reload,
                       ("bool reload_payload_group(const Group &group);",
                        "public: bool reload_payload_group(const Group &group); private:"))
        def check_reload(reload):
            self.assertEqual(reload, compact("""
                return (linked_controller || group.requires_scalar || group.requires_tags) && group.unloaded &&
                    group.resume_qualified && group.resume_rows && available(group) &&
                    world.reload_cell(*group.resume_rows);
            """))

        self.challenge(body(self.lifecycle, "bool CellLifecycle::reload_payload_group("), check_reload,
                       ("group.requires_scalar || group.requires_tags", "group.requires_scalar"),
                       ("linked_controller || ", ""),
                       ("group.resume_qualified &&", ""),
                       ("available(group) &&", ""),
                       ("world.reload_cell(*group.resume_rows)", "world.reload_cell(group.records)"))

    def test_tag_proof_and_publication_keep_exact_owner_associations(self):
        def check_proof(proof):
            require_order(proof,
                          "if (!tagged || !resume_rows || !resident.tags) { return false; }",
                          "for (const auto &pair : *tagged) { const auto &[tag, owner] = pair;",
                          "if (tag == TagId{} || !owner || pair <= previous || column == resident.tags->end() || "
                          "column->tag != tag || !members.count(owner) || "
                          "!std::binary_search(resident.retired_ids.begin(), resident.retired_ids.end(), owner)) "
                          "{ return false; } previous = pair;")

        self.challenge(body(self.value, "bool valid_tags("), check_proof,
                       ("|| !resume_rows", ""),
                       ("|| pair <= previous", ""),
                       ("column->tag != tag", "false"),
                       ("!members.count(owner)", "false"),
                       ("resident.retired_ids.end(), owner", "resident.retired_ids.end(), tag"))

        sparse = compact((WORLD / "sparse_tags.cpp").read_text(encoding="utf-8"))

        def check_publication(publication):
            self.assertEqual(publication, compact("""
                static_assert(noexcept(columns.swap(staged.columns)));
                for (const auto &[id, handle] : staged.bindings) { *handle = world.find(id); }
                columns.swap(staged.columns);
                stored = staged.stored;
                changes = staged.changes;
            """))

        self.challenge(body(sparse, "void SparseTags::publish_reload("), check_publication,
                       ("*handle = world.find(id);", "*handle = world.find(0);"),
                       ("*handle = world.find(id);", ""),
                       ("columns.swap(staged.columns);", "columns = staged.columns;"),
                       ("stored = staged.stored;", ""),
                       ("changes = staged.changes;", ""))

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
