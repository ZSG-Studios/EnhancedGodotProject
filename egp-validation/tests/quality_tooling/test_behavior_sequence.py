"""Portable controls for the isolated native sequence. No C++ is executed."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
IMPLEMENTATION = "behavior_sequence.cpp"
HEADER = "behavior_sequence.h"


def reference_slices(definitions, root, budget):
    """Schedule recursive entry and exit events by the number of charged entries."""
    if budget < 1:
        raise ValueError("positive entry budget required")
    entries = 0
    slices = {}

    def visit(task, ancestry):
        nonlocal entries
        if task in ancestry or task not in definitions:
            raise ValueError(task)
        entries += 1
        tick = (entries - 1) // budget + 1
        slices.setdefault(tick, []).append(("enter", task, len(ancestry)))
        for child in definitions[task]:
            visit(child, (*ancestry, task))
        tick = (entries - 1) // budget + 1
        slices[tick].append(("succeed", task, len(ancestry)))

    visit(root, ())
    return slices


class BehaviorSequenceTests(unittest.TestCase):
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

    def test_bind_uses_immutable_definition_owner_and_exact_live_keys(self):
        self.assert_controls(HEADER,
                             lambda source: require_order(source,
                                 "static constexpr std::size_t max_visits = 4096;",
                                 "static constexpr std::size_t max_depth = 64;",
                                 "const documents::CookedScene retained;", "const Handle owner;",
                                 "const std::size_t limit;", "const std::optional<Handle> target;"),
                             ("const documents::CookedScene retained;", "const documents::CookedScene &retained;"),
                             ("max_depth = 64", "max_depth = 4096"))

        def check(source):
            require_order(source, "retained(product), owner(actor), limit(budget), target(p_target)")
            require_order(body(source, "BehaviorSequence::bind("), """
                const auto *data = product.get();
                if (!data || !budget || budget > max_visits || !clock.valid() || clock.scheduled() || clock.remainder() ||
                        !world.alive(actor) || (target && !world.alive(*target))) {
                    return nullptr;
                }
                const auto id = world.id(actor);
                const auto node = std::find_if(data->nodes.begin(), data->nodes.end(),
                        [id](const auto &entry) { return entry.id == id; });
                if (node == data->nodes.end() || node->binding.role != documents::SceneNodeRole::behavior_player ||
                        !node->binding.behavior_tree || key < node->binding.key || node->binding.key < key ||
                        node->member.owner != data->instance || node->member.placed_root != data->root) {
                    return nullptr;
                }
                const auto tree = std::find_if(data->trees.begin(), data->trees.end(),
                        [&](const auto &entry) { return entry.identity == *node->binding.behavior_tree; });
                if (tree == data->trees.end() || !tree->child_ids.empty() || !tree->override_names.empty() ||
                        world.snapshot() != data->scene) {
                    return nullptr;
                }
            """, "if (!player->compile(*tree)) { return nullptr; }", "return player;")

        self.assert_controls(IMPLEMENTATION, check,
                             ("retained(product)", "retained()"),
                             ("!budget || budget > max_visits || ", ""),
                             ("clock.scheduled() || clock.remainder() ||", ""),
                             ("!world.alive(actor) || (target && !world.alive(*target))", "false"),
                             ("key < node->binding.key || node->binding.key < key", "key < node->binding.key"),
                             ("node->member.owner != data->instance", "false"),
                             ("world.snapshot() != data->scene", "false"),
                             ("!player->compile(*tree)", "false"))

    def test_expansion_has_stable_occurrences_and_exclusive_subtree_ends(self):
        def check(source):
            compile_body = body(source, "BehaviorSequence::compile(")
            require_order(compile_body, """
                const auto &definitions = retained.get()->sequences;
                if (definitions.size() > max_visits) { return false; }
                std::map<std::string_view, const documents::SceneSequence *> tasks;
                for (const auto &definition : definitions) {
                    if (!tasks.emplace(definition.identity.value, &definition).second) { return false; }
                }
            """, """
                if (open.size() >= max_depth || visits.size() >= max_visits) { return false; }
                const auto task = tasks.find(name);
                if (task == tasks.end() || !task->second->override_names.empty() ||
                        std::any_of(open.begin(), open.end(), [&](std::size_t i) { return visits[i].task == name; })) {
                    return false;
                }
                const auto index = visits.size();
                visits.push_back({ task->first, 0 });
                open.push_back(index);
                for (const auto &child : task->second->child_ids) {
                    if (!self(self, child)) { return false; }
                }
                visits[index].end = visits.size();
                open.pop_back();
                return true;
            """, "if (!expand(expand, tree.root_task.value)) { return false; }", "events.reserve(2 * visits.size());")

        self.assert_controls(IMPLEMENTATION, check,
                             ("definitions.size() > max_visits", "false"),
                             ("!tasks.emplace(definition.identity.value, &definition).second", "false"),
                             ("open.size() >= max_depth || visits.size() >= max_visits", "open.size() >= max_depth"),
                             ("task == tasks.end() || !task->second->override_names.empty()", "task == tasks.end()"),
                             ("std::any_of(open.begin(), open.end()", "std::any_of(visits.begin(), visits.end()"),
                             ("visits[index].end = visits.size();", "visits[index].end = visits.size() - 1;"),
                             ("expand(expand, tree.root_task.value)", "expand(expand, definitions[0].identity.value)"),
                             ("events.reserve(2 * visits.size());", "events.reserve(visits.size());"))

    def test_real_tick_charges_entries_and_preserves_cursor_when_rejected(self):
        def check(source):
            self.assertEqual(body(source, "BehaviorSequence::tick()"), compact("""
                const auto current = clock.begun();
                if ((state != SequenceStatus::Ready && state != SequenceStatus::Running) ||
                        clock.completed() != last || current <= last || current > clock.scheduled()) {
                    return SequenceStatus::Rejected;
                }
                last = current;
                if (!world.alive(owner) || (target && !world.alive(*target))) {
                    (void)cancel();
                    return state;
                }
                for (std::size_t used = 0; used < limit && next < visits.size(); ++used) {
                    events.push_back({ current, SequenceEvent::Entered, visits[next].task, open.size() });
                    open.push_back(next++);
                    while (!open.empty() && visits[open.back()].end == next) {
                        events.push_back({ current, SequenceEvent::Succeeded, visits[open.back()].task, open.size() - 1 });
                        open.pop_back();
                    }
                }
                state = open.empty() ? SequenceStatus::Succeeded : SequenceStatus::Running;
                return state;
            """))

        self.assert_controls(IMPLEMENTATION, check,
                             ("const auto current = clock.begun();", "const auto current = last + 1;"),
                             ("clock.completed() != last || ", ""),
                             ("current <= last || ", ""),
                             ("return SequenceStatus::Rejected;", "return state = SequenceStatus::Rejected;"),
                             ("!world.alive(owner) || (target && !world.alive(*target))", "!world.alive(owner)"),
                             ("used < limit && next < visits.size()", "next < visits.size()"),
                             ("visits[open.back()].end == next", "visits[open.back()].end == next + 1"),
                             ("open.push_back(next++);", "open.push_back(next);"))

    def test_cancel_emits_one_event_and_terminal_calls_refuse(self):
        def check(source):
            self.assertEqual(body(source, "BehaviorSequence::cancel()"), compact("""
                if (state != SequenceStatus::Ready && state != SequenceStatus::Running) {
                    return false;
                }
                const auto index = open.empty() ? 0 : open.back();
                events.push_back({ clock.begun(), SequenceEvent::Cancelled, visits[index].task,
                                   open.empty() ? 0 : open.size() - 1 });
                open.clear();
                state = SequenceStatus::Cancelled;
                return true;
            """))

        self.assert_controls(IMPLEMENTATION, check,
                             ("const auto index = open.empty() ? 0 : open.back();", "const auto index = 0;"),
                             ("state = SequenceStatus::Cancelled;", "state = SequenceStatus::Ready;"),
                             ("open.clear();", ""),
                             ("if (state != SequenceStatus::Ready && state != SequenceStatus::Running) {", "if (false) {"))

    def test_reference_slices_resume_ordered_shared_descendants(self):
        definitions = {"leaf": (), "left": ("leaf",), "start": ("right", "left"), "right": ("leaf",)}
        slices = reference_slices(definitions, "start", 2)
        self.assertEqual(slices, {
            1: [("enter", "start", 0), ("enter", "right", 1)],
            2: [("enter", "leaf", 2), ("succeed", "leaf", 2),
                ("succeed", "right", 1), ("enter", "left", 1)],
            3: [("enter", "leaf", 2), ("succeed", "leaf", 2),
                ("succeed", "left", 1), ("succeed", "start", 0)],
        })
        serial = reference_slices(definitions, "start", 1)
        self.assertEqual([len(batch) for batch in serial.values()], [1, 1, 3, 1, 4])
        self.assertEqual(sum(slices.values(), []), sum(serial.values(), []))
        for bad, budget in ((definitions, 0), (dict(definitions, leaf=("start",)), 2),
                            (dict(definitions, leaf=("absent",)), 2)):
            with self.subTest(definitions=bad, budget=budget), self.assertRaises(ValueError):
                reference_slices(bad, "start", budget)


if __name__ == "__main__":
    unittest.main()
