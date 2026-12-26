"""Portable mutation controls for the native empty-sequence BehaviorPlayer."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
PRODUCER = WORLD / "behavior_player.cpp"
HEADER = WORLD / "behavior_player.h"
FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "behavior_player_cases.h"


class BehaviorPlayerTests(unittest.TestCase):
    def assert_mutations(self, path, check, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        check(source)
        for old, new in mutations:
            with self.subTest(path=path.name, old=old, new=new):
                original, replacement = compact(old), compact(new)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, replacement, 1))

    def test_bind_uses_exact_actor_and_only_empty_resolved_tasks(self):
        def check(source):
            require_order(body(source, "std::unique_ptr<BehaviorPlayer> BehaviorPlayer::bind("), """
                const auto *data = product.get();
                if (!data || !clock.valid() || clock.scheduled() || clock.remainder() || !world.alive(actor)) {
                    return nullptr;
                }
                const StableId id = world.id(actor);
                const auto node = std::find_if(data->nodes.begin(), data->nodes.end(),
                    [id](const auto &entry) { return entry.id == id; });
                if (node == data->nodes.end() || node->binding.role != documents::SceneNodeRole::behavior_player ||
                    !node->binding.behavior_tree || key < node->binding.key || node->binding.key < key ||
                    node->member.owner != data->instance || node->member.placed_root != data->root) {
                    return nullptr;
                }
                const auto tree = std::find_if(data->trees.begin(), data->trees.end(),
                    [&](const auto &entry) { return entry.identity == *node->binding.behavior_tree; });
                if (tree == data->trees.end() || !tree->child_ids.empty() || !tree->override_names.empty()) {
                    return nullptr;
                }
                const auto task = std::find_if(data->sequences.begin(), data->sequences.end(),
                    [&](const auto &entry) { return entry.identity == tree->root_task; });
                if (task == data->sequences.end() || !task->child_ids.empty() || !task->override_names.empty() ||
                    world.snapshot() != data->scene) {
                    return nullptr;
                }
                return std::unique_ptr<BehaviorPlayer>(new BehaviorPlayer(world, clock, product, actor, *node, *tree, *task));
            """)
            require_order(source, "world(p_world), clock(p_clock), owner(p_actor), retained(product), "
                          "player_node(p_node), behavior(p_tree), root(p_sequence) {}")

        self.assert_mutations(
            PRODUCER, check,
            ("clock.scheduled() ||", ""),
            ("clock.remainder() ||", ""),
            ("|| !world.alive(actor)", ""),
            ("entry.id == id", "true"),
            ("node->binding.role != documents::SceneNodeRole::behavior_player ||", ""),
            ("key < node->binding.key ||", ""),
            ("node->binding.key < key ||", ""),
            ("node->member.placed_root != data->root", "false"),
            ("entry.identity == *node->binding.behavior_tree", "true"),
            ("!tree->child_ids.empty() ||", ""),
            ("|| !tree->override_names.empty()", ""),
            ("entry.identity == tree->root_task", "true"),
            ("!task->child_ids.empty() ||", ""),
            ("!task->override_names.empty() ||", ""),
            ("world.snapshot() != data->scene", "false"),
            ("retained(product)", "retained()"),
        )

    def test_tick_rejects_duplicates_without_mutating_actor_state(self):
        def check_tick(source):
            self.assertEqual(body(source, "BehaviorTick BehaviorPlayer::tick()"), compact("""
                if (retired()) { return BehaviorTick::Retired; }
                const auto current = clock.begun();
                if (clock.completed() != last || current <= last || current > clock.scheduled()) {
                    return BehaviorTick::Rejected;
                }
                last = current;
                return BehaviorTick::Succeeded;
            """))

        self.assert_mutations(
            PRODUCER, check_tick,
            ("if (retired())", "if (false)"),
            ("return BehaviorTick::Retired;", "return BehaviorTick::Rejected;"),
            ("const auto current = clock.begun();", "const auto current = clock.scheduled();"),
            ("clock.completed() != last ||", ""),
            ("current <= last", "current < last"),
            ("|| current > clock.scheduled()", ""),
            ("return BehaviorTick::Rejected;", "last = current; return BehaviorTick::Rejected;"),
            ("last = current; return BehaviorTick::Succeeded;", "return BehaviorTick::Succeeded;"),
        )

        def check_storage(source):
            player = body(source, "class BehaviorPlayer")
            require_order(player, "bool retired() const { return !world.alive(owner); }",
                          "FixedStep::Count last_tick() const { return last; }", "Handle actor() const { return owner; }",
                          "private:", "const Handle owner;", "const documents::CookedScene retained;",
                          "FixedStep::Count last = 0;")
            self.assertNotIn("staticFixedStep::Countlast", player)
            require_order(player, "BehaviorPlayer(const BehaviorPlayer &) = delete;",
                          "BehaviorPlayer &operator=(const BehaviorPlayer &) = delete;")

        self.assert_mutations(
            HEADER, check_storage,
            ("return !world.alive(owner);", "return false;"),
            ("FixedStep::Count last = 0;", "inline static FixedStep::Count last = 0;"),
            ("const documents::CookedScene retained;", "const documents::CookedScene &retained;"),
            ("BehaviorPlayer(const BehaviorPlayer &) = delete;", "BehaviorPlayer(const BehaviorPlayer &) = default;"),
        )

    def test_retirement_depends_on_real_epoch_slot_and_generation(self):
        def check(source):
            self.assertEqual(body(source, "bool World::alive(Handle h) const"), compact("""
                if (h.epoch == 0 || h.epoch != current_epoch || h.slot >= state.slots.size()) { return false; }
                const Slot &slot = state.slots[h.slot];
                return slot.id != 0 && slot.generation == h.generation;
            """))

        self.assert_mutations(
            WORLD / "world.cpp", check,
            ("h.epoch != current_epoch ||", ""),
            ("|| h.slot >= state.slots.size()", ""),
            ("&& slot.generation == h.generation", ""),
            ("slot.id != 0 &&", ""),
        )

    def test_native_fixture_distinguishes_two_players_and_real_handle_reuse(self):
        def check(source):
            require_order(body(source, "inline std::optional<CookedScene> cook(bool nonempty)"),
                          '{ { tree, task, {}, {} } }, { { task, {}, {} } }',
                          'roles.sequences.front().child_ids.push_back("leaf");',
                          '{ { root, 40 }, { left, 70 }, { right, 20 } }')
            require_order(body(source, "inline bool independent_empty_sequences()"),
                          "const auto a = world.find(70); const auto b = world.find(20);",
                          "!BehaviorPlayer::bind(world, clock, *unsupported, a, left)",
                          "auto first = BehaviorPlayer::bind(world, clock, *product, a, left);",
                          "auto second = BehaviorPlayer::bind(world, clock, *product, b, right);",
                          "product.reset();",
                          "first && second && a != b && first->actor() == a && second->actor() == b",
                          "first->sequence().child_ids.empty() && second->sequence().child_ids.empty()",
                          "clock.advance(9) && clock.remainder() == 9 && !clock.scheduled() && !clock.begin_tick()",
                          "clock.begin_tick() == 1 && first->tick() == Tick::Succeeded && first->last_tick() == 1 && "
                          "!second->last_tick() && first->tick() == Tick::Rejected && first->last_tick() == 1 && "
                          "second->tick() == Tick::Succeeded && second->last_tick() == 1 && second->tick() == Tick::Rejected",
                          "second->last_tick() == 2 && first->last_tick() == 1 && first->tick() == Tick::Succeeded",
                          "return Commands{ Destroy{ 70 }, Spawn{ { { 71, 40, { 0, 1, 0 } } } } };",
                          "replacement.slot == a.slot && replacement.epoch == a.epoch && "
                          "replacement.generation != a.generation && !world.alive(a) && first->retired()",
                          "first->tick() == Tick::Retired && first->last_tick() == 2 && !second->retired()",
                          "world.find(20) == b && second->tick() == Tick::Succeeded && second->last_tick() == 3",
                          "world.restore(rows) && world.epoch() != b.epoch && world.alive(world.find(20)) && !world.alive(b)",
                          "second->retired() && second->tick() == Tick::Retired && second->last_tick() == 3")
            self.assertEqual(body(source, "inline bool run_behavior_player_cases()"), compact("""
                const bool actors = egp::native_world_test::behavior_player_cases::independent_empty_sequences();
                const bool recovery = ::run_behavior_recovery_cases();
                return actors && recovery;
            """))

        self.assert_mutations(
            FIXTURE, check,
            ('roles.sequences.front().child_ids.push_back("leaf");', ""),
            ("BehaviorPlayer::bind(world, clock, *product, b, right)", "BehaviorPlayer::bind(world, clock, *product, a, left)"),
            ("product.reset();", ""),
            ("!second->last_tick() && first->tick() == Tick::Rejected", "first->tick() == Tick::Rejected"),
            ("second->last_tick() == 1 && second->tick() == Tick::Rejected", "second->last_tick() == 1"),
            ("first->last_tick() == 1 && first->tick() == Tick::Succeeded", "first->tick() == Tick::Succeeded"),
            ("replacement.slot == a.slot &&", ""),
            ("replacement.generation != a.generation &&", ""),
            ("first->tick() == Tick::Retired && first->last_tick() == 2 && !second->retired()", "!second->retired()"),
            ("world.epoch() != b.epoch &&", ""),
            ("second->retired() && second->tick() == Tick::Retired", "second->retired()"),
            ("const bool actors = egp::native_world_test::behavior_player_cases::independent_empty_sequences();",
             "return true;"),
            ("const bool recovery = ::run_behavior_recovery_cases();", "const bool recovery = true;"),
            ("const bool recovery = ::run_behavior_recovery_cases(); return actors && recovery;",
             "return actors && ::run_behavior_recovery_cases();"),
            ("return actors && recovery;", "return actors;"),
            ("return actors && recovery;", "return recovery;"),
            ("return actors && recovery;", "return actors || recovery;"),
        )


if __name__ == "__main__":
    unittest.main()
