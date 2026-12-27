"""Portable source controls for coordinated linked-cell admission."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
TRANSITION = "level_transition.cpp"


class CellLinkAdmissionTests(unittest.TestCase):
    def check_mutations(self, name, verify, *mutations):
        source = compact((WORLD / name).read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(file=name, mutation=before, replacement=after):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_link_plan_admission_requires_pinned_references_and_exact_rows(self):
        def verify(source):
            require_order(
                body(source, "bool LevelTransition::valid_links("),
                """const auto &plan = *level.plan; const auto &draft = level.pinned;
                   const auto &entry = draft.scene().entry; const auto &type = plan.schema.type;
                   const auto *registered = level.scene.types().find(type.id);
                   if (!level.scene.types().frozen() || !plan.canonical() || plan.entry.doc != entry.doc ||
                       plan.entry.revision != entry.revision || !registered || *registered != type) { return false; }""",
                """const auto endpoint = [&](const documents::AuthoringReference &ref) {
                       const auto member = draft.member(ref.id); const auto state = states.find(ref.cell);
                       return ref.key.scene == draft.scene().instance && draft.id(ref.key) == ref.id &&
                              member && member->owner == ref.key.scene && member->cell == ref.cell &&
                              state != states.end() && !std::holds_alternative<LevelResume::NeverActivated>(state->second);
                   };""",
                """if (column.type != type || column.rows.empty()) { return false; }""",
                """if (row.owner <= previous || (proof ? !proof->members.count(row.owner) : !level.cells->member(row.owner)) ||
                       !rows.emplace(row.owner, &row).second) { return false; }""",
                """for (const auto &column : image.components) {
                       if (column.type.id == type.id && !collect(column, nullptr)) { return false; }
                   }""",
                """(proof->scalar && proof->scalar->type.id == type.id) ||
                   (proof->links && !collect(*proof->links, proof))) { return false; }""",
                """if (saved.id != original.id || saved.parent != original.parent ||
                       (saved.parent && saved != original)) { return false; }""",
                """if (rows.size() != plan.bindings.size()) { return false; }
                   for (const auto &[source, target] : plan.bindings) {
                       const auto row = rows.find(source.id);
                       if (!endpoint(source) || !endpoint(target) || row == rows.end() ||
                           row->second->value != ComponentValue{ target.id }) { return false; }
                   }
                   return required_targets(level);""",
            )
            require_order(
                body(source, "LevelTransition::Ticket LevelTransition::prepare_for("),
                """if (plan) {
                       candidate->plan = std::make_shared<const CellLinkPlan>(*plan);
                       candidate->cells->linked_controller = true;
                       const auto image = scene.capture(clock.completed());
                       if (!image || !resume_groups(*candidate, *image)) { return 0; }
                   }""",
                "pending = std::move(candidate);",
            )
            require_order(
                body(source, "LevelTransition::Ticket LevelTransition::prepare_resume_impl("),
                "bool(saved.plan) != (expected != nullptr) || (expected && *saved.plan != *expected)",
                "auto &controller = candidate->cells.emplace(candidate->scene.world(), candidate->pinned);",
                "candidate->plan = saved.plan; controller.linked_controller = expected != nullptr;",
                """const auto restored = candidate->scene.capture(clock.completed());
                   if (!restored || *restored != saved.world || !resume_groups(*candidate, *restored)) { return 0; }""",
                "pending = std::move(candidate);",
            )

        self.check_mutations(
            TRANSITION, verify,
            ("!plan.canonical() ||", ""),
            ("plan.entry.revision != entry.revision ||", ""),
            ("*registered != type", "registered->id != type.id"),
            ("draft.id(ref.key) == ref.id", "true"),
            ("member->cell == ref.cell", "true"),
            ("&& !std::holds_alternative<LevelResume::NeverActivated>(state->second)", ""),
            ("!proof->members.count(row.owner)", "!level.cells->member(row.owner)"),
            ("!rows.emplace(row.owner, &row).second", "false"),
            ("(proof->scalar && proof->scalar->type.id == type.id) ||", ""),
            ("(saved.parent && saved != original)", "false"),
            ("rows.size() != plan.bindings.size()", "rows.size() > plan.bindings.size()"),
            ("!endpoint(source) || !endpoint(target)", "!endpoint(source)"),
            ("row->second->value != ComponentValue{ target.id }", "false"),
            ("!image || !resume_groups(*candidate, *image)", "!image"),
            ("(expected && *saved.plan != *expected)", "(expected && saved.plan->schema.type.id != expected->schema.type.id)"),
            ("*restored != saved.world || !resume_groups(*candidate, *restored)", "*restored != saved.world"),
        )

    def test_required_projection_refuses_before_unload_or_reentry_publication(self):
        def verify(source):
            self.assertEqual(body(source, "bool LevelTransition::required_targets("), compact("""
                if (!level.plan || level.plan->schema.requirement == LinkRequirement::Deferred) { return true; }
                const auto resident = [&](documents::Cell cell) {
                    const auto &group = level.cells->groups.at(cell);
                    return &group == changing ? !group.live : group.live;
                };
                for (const auto &[source, target] : level.plan->bindings) {
                    if (resident(source.cell) && !resident(target.cell)) { return false; }
                }
                return true;
            """))
            require_order(
                body(source, "bool LevelTransition::unload_for_resume("),
                "auto staged = active->evidence;",
                "const auto entry = staged.insert_or_assign(cell, std::move(*proof)).first;",
                "if (!required_targets(*active, &group) || !controller.deactivate_group(cell)) { return false; }",
                "active->evidence.swap(staged);",
            )
            require_order(
                body(source, "bool LevelTransition::activate_payload("),
                """if (!group.unloaded || !group.resume_qualified || !group.resume_rows || proof == active->evidence.end() ||
                       !required_targets(*active, &group)) { return false; }
                   const auto &links = proof->second.links;
                   const auto &column = proof->second.scalar;""",
                "if (!controller.reload_payload_group(group)) { return false; }",
                "active->evidence.erase(proof);",
            )

        self.check_mutations(
            TRANSITION, verify,
            ("return &group == changing ? !group.live : group.live;", "return group.live;"),
            ("resident(source.cell) && !resident(target.cell)", "!resident(target.cell)"),
            ("level.plan->schema.requirement == LinkRequirement::Deferred", "level.plan->schema.requirement == LinkRequirement::Required"),
            ("!required_targets(*active, &group) || !controller.deactivate_group(cell)",
             "!controller.deactivate_group(cell) || !required_targets(*active, &group)"),
            ("proof == active->evidence.end() || !required_targets(*active, &group)", "proof == active->evidence.end()"),
        )

    def test_link_and_scalar_keep_separate_rows_switches_and_fresh_owners(self):
        def verify_partition(source):
            require_order(
                body(source, "static std::optional<Unload> stage_unload("),
                "if (plan && scalar && scalar->id == plan->schema.type.id) { return std::nullopt; }",
                """if (!result.members.count(row.owner)) { continue; }
                   if (plan && column.type == plan->schema.type) {
                       if (!result.links) { result.links = ComponentColumn{ column.type, {} }; }
                       result.links->rows.push_back(row);
                       continue;
                   }
                   if (!scalar || column.type != *scalar) { return std::nullopt; }
                   result.scalar->rows.push_back(row);""",
            )

        def verify_reentry(source):
            activate = body(source, "bool LevelTransition::activate_payload(")
            require_order(
                activate,
                "const auto &links = proof->second.links; const auto &column = proof->second.scalar;",
                "for (const auto *payload : { &column, &links })",
                "const auto key = std::make_pair(incoming.type.id, row.owner);",
                "if (!staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }).second) { return false; }",
                """if (!controller.reload_payload_group(group)) { return false; }
                   for (auto &[key, entry] : staged) { entry.owner = store.world.find(key.second); }
                   store.prune_stale();
                   store.entries.merge(staged);""",
                "active->evidence.erase(proof); return true;",
            )

        self.check_mutations(
            "cell_resume.h", verify_partition,
            ("scalar->id == plan->schema.type.id", "false"),
            ("plan && column.type == plan->schema.type", "plan && column.type.id == plan->schema.type.id"),
            ("result.links->rows.push_back(row);", "result.scalar->rows.push_back(row);"),
        )
        self.check_mutations(
            TRANSITION, verify_reentry,
            ("{ &column, &links }", "{ &column }"),
            ("std::make_pair(incoming.type.id, row.owner)", "std::make_pair(incoming.type.id, StableId{})"),
            ("{}, row.value, row.activation", "{}, row.value, ComponentSwitch{ true }"),
            ("entry.owner = store.world.find(key.second);", "entry.owner = {};"),
            ("store.prune_stale(); store.entries.merge(staged);", "store.entries.merge(staged); store.prune_stale();"),
        )

    def test_resolve_distinguishes_disabled_missing_and_qualified_deferred(self):
        def verify(source):
            require_order(
                body(source, "CellLinkResult LevelTransition::resolve_link("),
                "type != active->plan->schema.type.id || field != active->plan->schema.field",
                "const auto id = world.id(source);",
                "if (!id || link == rows.end() || link->source.id != id || !active->cells->member(id))",
                """const auto activation = store.activation(source, type);
                   if (!activation || store.find(source, type) != ComponentValue{ link->target.id }) {
                       return Failure::BindingMismatch;
                   }
                   const auto image = capture();
                   const auto states = image ? resume_groups(*active, *image) : std::nullopt;""",
                """if (!states) {
                       if (active->plan->schema.requirement == LinkRequirement::Required && !world.alive(world.find(link->target.id))) {
                           return Failure::RequiredMissing;
                       }
                       return Failure::Missing;
                   }
                   if (!activation->enabled()) { return Failure::Disabled; }""",
                """const auto target = world.find(link->target.id);
                   if (world.alive(target)) { return target; }
                   if (active->plan->schema.requirement == LinkRequirement::Required) { return Failure::RequiredMissing; }
                   const auto state = states->find(link->target.cell);
                   return state != states->end() && std::holds_alternative<LevelResume::Unload>(state->second) ?
                       Failure::Unloaded : Failure::Missing;""",
            )

        self.check_mutations(
            TRANSITION, verify,
            ("|| field != active->plan->schema.field", ""),
            ("link->source.id != id || !active->cells->member(id)", "link->source.id != id"),
            ("if (active->plan->schema.requirement == LinkRequirement::Required) { return Failure::RequiredMissing; }", ""),
            ("!activation || store.find(source, type) != ComponentValue{ link->target.id }", "!activation"),
            ("return Failure::Disabled;", "return Failure::Missing;"),
            ("if (world.alive(target)) { return target; }", "if (target) { return target; }"),
            ("state != states->end() && std::holds_alternative<LevelResume::Unload>(state->second)", "state != states->end()"),
            ("Failure::Unloaded : Failure::Missing", "Failure::Missing : Failure::Unloaded"),
        )


if __name__ == "__main__":
    unittest.main()
