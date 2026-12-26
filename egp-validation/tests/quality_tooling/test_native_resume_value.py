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
                          "struct Unload { Snapshot rows; Members members; };",
                          "using Groups = std::map<Cell, std::variant<NeverActivated, Resident, Unload>>;",
                          "const documents::Checkpoint document; const WorldCheckpoint world; const Groups groups;",
                          "document(source), world(saved), groups(states) {}")
            self.assertEqual(public.count("LevelResume("), 1)
            require_order(public, "LevelResume(const LevelResume &) = default;",
                          "LevelResume &operator=(const LevelResume &) = delete;",
                          "std::uint64_t tick() const noexcept { return world.tick; }")

        self.challenge(self.value, check,
                       ("const WorldCheckpoint world;", "const WorldCheckpoint &world;"),
                       ("groups(states)", "groups()"),
                       ("public:", "public: LevelResume(const WorldCheckpoint &);"),
                       ("return world.tick;", "return 0;"))

    def test_unload_requires_exact_live_draft_rows_before_removal(self):
        def check(stage):
            require_order(stage, "const auto authored = pinned.activation_snapshot();",
                          "if (!authored || cell == Cell{}) { return std::nullopt; }",
                          "const auto member = pinned.member(row.id);",
                          "if (!member || member->owner != pinned.scene().instance) { return std::nullopt; }",
                          "if (member->cell == cell && !expected.emplace(row.id, row).second)",
                          "if (member->cell == cell) { result.members.emplace(row.id, *member); }",
                          "if (expected.empty()) { return std::nullopt; }",
                          "for (const auto &row : before.records)",
                          "if (result.members.count(row.id) || result.members.count(row.parent))",
                          "if (row != it->second || (row.parent && !result.members.count(row.parent)))"
                          "{ return std::nullopt; } result.rows.push_back(row); expected.erase(it);",
                          "if (!expected.empty()) { return std::nullopt; }",
                          "for (StableId id : before.retired_ids) { if (result.members.count(id)) { return std::nullopt; } }",
                          "for (const auto &column : before.components)",
                          "if (result.members.count(row.owner)) { return std::nullopt; }",
                          "if (before.tags)", "for (StableId id : column.members)",
                          "if (result.members.count(id)) { return std::nullopt; }", "return result;")

        self.challenge(body(self.value, "static std::optional<Unload> stage_unload("), check,
                       ("member->owner != pinned.scene().instance", "false"),
                       ("row != it->second", "row.id != it->second.id"),
                       ("!result.members.count(row.parent)", "false"),
                       ("if (!expected.empty())", "if (false)"),
                       ("before.retired_ids", "std::vector<StableId>{}"),
                       ("result.members.count(row.owner)", "false"),
                       ("if (before.tags)", "if (false)"))

    def test_capture_precedes_removal_and_never_uses_pending(self):
        def check(source):
            remove = body(source, "bool LevelTransition::deactivate_for_resume(")
            require_order(remove, "if (pending || !active || !active->cells->active(cell)) { return false; }",
                          "const auto before = capture(); if (!before || !resume_groups(*active, *before))"
                          "{ return false; } auto proof = LevelResume::stage_unload(active->pinned, cell, *before);"
                          "if (!proof) { return false; }",
                          "staged.insert_or_assign(cell, std::move(*proof));",
                          "if (!controller.deactivate(cell)) { return false; } active->evidence.swap(staged);")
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
                       ("const auto before = capture();", "active->cells->deactivate(cell); const auto before = capture();"),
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
                          "if (group.pending || group.records.empty() || (group.live && group.unloaded) ||"
                          "group.unloaded != group.resume_qualified) { return std::nullopt; }",
                          "if (group.unloaded && (proof == level.evidence.end() || proof->second.rows != group.records ||"
                          "proof->second.members.size() != group.records.size())) { return std::nullopt; }",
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
                       ("*restored != saved.world", "false"),
                       ("pending = std::move(candidate)", "active = std::move(candidate)"),
                       ("pending_owner = nullptr;", ""))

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
