"""Portable source and finite reference controls for sequence continuation."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
STATE = "behavior_sequence_state.cpp"


def reference_accepts(occurrences, budget, tick, cursor, active):
    """Use authored child-slot paths for this finite walk's continuation oracle."""
    if budget <= 0 or tick <= 0 or cursor != budget * tick or cursor >= len(occurrences):
        return False
    if any(i < 0 or i >= cursor for i in active):
        return False
    upcoming_path = occurrences[cursor][0]
    ancestors = tuple(upcoming_path[:depth] for depth in range(len(upcoming_path)))
    return tuple(occurrences[i][0] for i in active) == ancestors


class BehaviorSequenceStateTests(unittest.TestCase):
    def assert_controls(self, name, check, *mutations):
        source = (WORLD / name).read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(file=name, mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_capture_owns_definition_storage_and_refuses_terminal_state(self):
        self.assert_controls("behavior_sequence_state.h",
                             lambda source: require_order(source, "std::shared_ptr<const Saved> saved;"),
                             ("std::shared_ptr<const Saved> saved;", "std::shared_ptr<Saved> saved;"))

        def check(source):
            require_order(body(source, "struct BehaviorSequenceState::Saved"),
                          "documents::CookedScene product;", "std::vector<SequenceTrace> events;",
                          "Snapshot rows;", "std::vector<StableId> retired;",
                          "std::uint64_t epoch;", "StableId actor;", "std::optional<StableId> target;",
                          "FixedStep::Count duration;", "FixedStep::Count tick;", "std::size_t budget;")
            require_order(source, """
                next(player.next), open(player.open),
                saved(std::make_shared<const Saved>(Saved{ player.retained, player.events, player.world.snapshot(),
                        player.world.retired_ids(), player.world.epoch(), player.world.id(player.owner),
                        player.target ? std::optional<StableId>{ player.world.id(*player.target) } : std::nullopt,
                        player.clock.duration(), player.last, player.limit })) {}
            """)
            self.assertEqual(body(source, "BehaviorSequenceState::capture("), compact("""
                if (player.state != SequenceStatus::Running || player.clock.begun() != player.last ||
                        player.clock.completed() != player.last || !player.world.alive(player.owner) ||
                        (player.target && !player.world.alive(*player.target))) {
                    return std::nullopt;
                }
                return BehaviorSequenceState(player);
            """))

        self.assert_controls(STATE, check,
                             ("documents::CookedScene product;", "const documents::CookedScene &product;"),
                             ("player.retained, player.events,", "player.retained, {},"),
                             ("player.world.id(*player.target)", "player.world.id(player.owner)"),
                             ("player.state != SequenceStatus::Running || ", ""),
                             ("player.clock.completed() != player.last || ", ""),
                             ("!player.world.alive(player.owner)", "false"))

    def test_resume_requires_exact_ordered_graph_and_full_actor_key(self):
        def check(source):
            require_order(body(source, "bool same_product("), """
                if (a.entry.doc != b.entry.doc || a.entry.revision != b.entry.revision || a.instance != b.instance ||
                        a.root != b.root || a.scene != b.scene) { return false; }
            """, """
                return x.id == y.id && !(left.key < right.key) && !(right.key < left.key) &&
                       left.identity == right.identity && left.role == right.role && left.behavior_tree == right.behavior_tree &&
                       x.member.owner == y.member.owner && x.member.placed_root == y.member.placed_root &&
                       x.member.cell == y.member.cell && x.member.order == y.member.order;
            """, "x.identity == y.identity && x.child_ids == y.child_ids && x.override_names == y.override_names",
                          "x.root_task == y.root_task && same_definition(x, y)", """
                return std::equal(a.nodes.begin(), a.nodes.end(), b.nodes.begin(), b.nodes.end(), same_node) &&
                       std::equal(a.trees.begin(), a.trees.end(), b.trees.begin(), b.trees.end(), same_tree) &&
                       std::equal(a.sequences.begin(), a.sequences.end(), b.sequences.begin(), b.sequences.end(), same_definition);
            """)
            require_order(body(source, "BehaviorSequenceState::resume("), """
                const auto &data = *saved->product.get();
                if (!same_product(data, *product.get())) { return nullptr; }
                const auto node = std::find_if(data.nodes.begin(), data.nodes.end(),
                        [&](const auto &row) { return row.id == saved->actor; });
                if (node == data.nodes.end() || key < node->binding.key || node->binding.key < key ||
                        node->binding.role != documents::SceneNodeRole::behavior_player || !node->binding.behavior_tree) {
                    return nullptr;
                }
                const auto tree = std::find_if(data.trees.begin(), data.trees.end(),
                        [&](const auto &row) { return row.identity == *node->binding.behavior_tree; });
                if (tree == data.trees.end()) { return nullptr; }
            """)

        self.assert_controls(STATE, check,
                             ("a.entry.revision != b.entry.revision", "false"),
                             ("&& x.member.order == y.member.order", ""),
                             ("x.child_ids == y.child_ids", "x.child_ids.size() == y.child_ids.size()"),
                             ("x.root_task == y.root_task && ", ""),
                             ("b.sequences.begin(), b.sequences.end(), same_definition", "b.sequences.rbegin(), b.sequences.rend(), same_definition"),
                             ("!same_product(data, *product.get())", "false"),
                             ("key < node->binding.key || node->binding.key < key", "key < node->binding.key"),
                             ("row.id == saved->actor", "row.id == world.id(*target)"))

    def test_resume_refuses_stale_epoch_and_wrong_owner_or_target(self):
        def check(source):
            self.assertTrue(body(source, "BehaviorSequenceState::resume(").startswith(compact("""
                if (!saved || !product.get() || !clock.valid() || clock.duration() != saved->duration ||
                        clock.completed() != saved->tick || clock.begun() != saved->tick ||
                        clock.scheduled() != saved->tick || clock.remainder() || clock.paused()) {
                    return nullptr;
                }
                const auto &history = world.events();
                if (world.epoch() <= saved->epoch || history.empty() || history.back().kind != EventKind::Restored ||
                        !world.alive(actor) || world.id(actor) != saved->actor ||
                        target.has_value() != saved->target.has_value() ||
                        (target && (!world.alive(*target) || world.id(*target) != *saved->target)) ||
                        world.snapshot() != saved->rows || world.retired_ids() != saved->retired) {
                    return nullptr;
                }
            """)))

        self.assert_controls(STATE, check,
                             ("world.epoch() <= saved->epoch", "world.epoch() < saved->epoch"),
                             ("history.back().kind != EventKind::Restored", "false"),
                             ("!world.alive(actor) || world.id(actor) != saved->actor", "!world.alive(actor)"),
                             ("target.has_value() != saved->target.has_value()", "false"),
                             ("!world.alive(*target) || world.id(*target) != *saved->target", "!world.alive(*target)"),
                             ("world.retired_ids() != saved->retired", "false"),
                             ("clock.scheduled() != saved->tick || clock.remainder() || clock.paused()", "false"))

    def test_cursor_budget_and_occurrence_path_gate_publication(self):
        def check(source):
            self.assertTrue(body(source, "BehaviorSequenceState::resume(").endswith(compact("""
                auto player = std::unique_ptr<BehaviorSequence>(new BehaviorSequence(world, clock, saved->product,
                        actor, saved->budget, target));
                if (!player->compile(*tree) || !next || next >= player->visits.size() ||
                        next % saved->budget || next / saved->budget != saved->tick) {
                    return nullptr;
                }
                for (std::size_t i = 0; i < next; ++i) {
                    if (player->visits[i].end > next) {
                        player->open.push_back(i);
                    }
                }
                if (player->open != open) { return nullptr; }
                player->events.insert(player->events.end(), saved->events.begin(), saved->events.end());
                player->next = next;
                player->last = saved->tick;
                player->state = SequenceStatus::Running;
                return player;
            """)))

        self.assert_controls(STATE, check,
                             ("new BehaviorSequence(world, clock, saved->product,", "new BehaviorSequence(world, clock, product,"),
                             ("!next || next >= player->visits.size()", "next > player->visits.size()"),
                             ("next % saved->budget || ", ""),
                             ("next / saved->budget != saved->tick", "false"),
                             ("player->visits[i].end > next", "player->visits[i].end >= next"),
                             ("player->open != open", "player->open.size() != open.size()"),
                             ("player->events.insert(player->events.end(), saved->events.begin(), saved->events.end());", ""),
                             ("player->next = next;", "player->next = 0;"),
                             ("player->state = SequenceStatus::Running;", "player->state = SequenceStatus::Ready;"))

    def test_reference_distinguishes_same_depth_wrong_occurrences_and_boundaries(self):
        # The same leaf definition occurs under each branch, but has two paths.
        walk = (((), "start"), ((0,), "right"), ((0, 0), "shared"),
                ((1,), "left"), ((1, 0), "shared"))
        cases = (
            (2, 1, 2, (0, 1), True),
            (2, 1, 2, (0, 3), False),  # Same depth, future sibling.
            (2, 2, 4, (0, 3), True),
            (2, 2, 4, (0, 1), False),  # Same depth, completed sibling.
            (2, 2, 4, (0, 2), False),  # Earlier occurrence of the upcoming leaf.
            (2, 2, 4, (3, 0), False),  # Correct indices, wrong order.
            (2, 2, 4, (0, 3, 4), False),  # Unentered occurrence in the path.
            (2, 1, 3, (0,), False),  # Correct stack for this cursor, off budget.
            (2, 1, 4, (0, 3), False),  # Valid path and budget boundary, wrong tick.
            (1, 5, 5, (), False),  # Walk exhausted.
            (1, 0, 0, (), False),  # No running prefix.
            (0, 1, 0, (), False),
        )
        for budget, tick, cursor, active, expected in cases:
            with self.subTest(budget=budget, tick=tick, cursor=cursor, active=active):
                self.assertEqual(reference_accepts(walk, budget, tick, cursor, active), expected)


if __name__ == "__main__":
    unittest.main()
