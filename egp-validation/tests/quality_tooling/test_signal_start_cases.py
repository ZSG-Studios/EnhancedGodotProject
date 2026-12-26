"""Source controls for the typed Signal Recovery Standalone startup fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"
AUTHORED = FIXTURES / "signal_scene_fixture.h"
START = FIXTURES / "signal_start_cases.h"


class SignalStartCasesTests(unittest.TestCase):
    def assert_controls(self, path, check, *mutations):
        source = path.read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_six_authored_rows_survive_typed_reopen(self):
        def check(source):
            self.assertEqual(body(source, "inline Snapshot expected_rows()"), compact("""
                return {
                    {100, 0, {0, 0, 0}},
                    {101, 0, {0, 0, 22}},
                    {102, 100, {0, 0, 22}},
                    {103, 100, {-16, 0, 10}},
                    {104, 100, {16, 0, -5}},
                    {105, 100, {-12, 0, -22}},
                };
            """))
            require_order(body(source, "inline std::unique_ptr<History> make_history()"), """
                Scene scene{entry, instance, {
                    {entry, {
                        {Object{1}, {}, {0, 0, 0}, "SignalRecovery"},
                        {Object{2}, {}, {0, 0, 22}, "Rover"},
                        {Object{3}, Object{1}, {0, 0, 22}, "Landing Pad"},
                        {Object{4}, Object{1}, {-16, 0, 10}, "West Array"},
                        {Object{5}, Object{1}, {16, 0, -5}, "Survey Lab"},
                        {Object{6}, Object{1}, {-12, 0, -22}, "North Mast"},
                    }, {}},
                }, SceneRoles{{{root_key, "SignalRecovery", SceneNodeRole::scene_root, {}}}, {}, {}}};
                auto draft = Draft::rehydrate(std::move(scene),
                    {{root_key, root_id}, {rover_key, rover_id}, {pad_key, pad_id},
                     {relay_keys[0], relay_ids[0]}, {relay_keys[1], relay_ids[1]}, {relay_keys[2], relay_ids[2]}}, {}, 105);
                if (!draft) { return {}; }
                return std::make_unique<History>(std::move(*draft));
            """)
            require_order(body(source, "inline std::unique_ptr<History> reopen()"), """
                auto original = make_history();
                if (!original || !matches(*original)) { return {}; }
                const auto image = encode_authoring(*original);
                original.reset();
                if (!image || !exact_bindings(*image)) { return {}; }
                auto restored = decode_authoring(*image);
                if (!restored || !matches(*restored)) { return {}; }
                const auto roundtrip = encode_authoring(*restored);
                if (!roundtrip || !exact_bindings(*roundtrip)) { return {}; }
                return restored;
            """)

        self.assert_controls(AUTHORED, check,
                             ("{ 101, 0, { 0, 0, 22 } }", "{ 101, 100, { 0, 0, 22 } }"),
                             ("{ 104, 100, { 16, 0, -5 } },", ""),
                             ("Object{ 6 }, Object{ 1 }, { -12, 0, -22 }", "Object{ 6 }, {}, { -12, 0, -22 }"),
                             ('root_key, "SignalRecovery", SceneNodeRole::scene_root', 'rover_key, "SignalRecovery", SceneNodeRole::scene_root'),
                             ("{ relay_keys[2], relay_ids[2] }", "{ relay_keys[1], relay_ids[2] }"),
                             ("original.reset();", ""), ("!matches(*restored)", "false"))

    def test_named_product_uses_confirmed_reopened_scene_and_only_root_role(self):
        def check(source):
            self.assertEqual(body(source, "inline bool matches_named_product("), compact("""
                if (data.entry.doc != f::entry.doc || data.entry.revision != f::entry.revision ||
                    data.instance != f::instance || data.root != f::root_id || data.scene != rows ||
                    data.nodes.size() != 1 || !data.trees.empty() || !data.sequences.empty()) { return false; }
                const auto &root = data.nodes.front();
                const auto &binding = root.binding;
                return root.id == f::root_id && binding.identity == "SignalRecovery" &&
                    binding.key.scene == f::instance && binding.key.path.empty() &&
                    binding.key.object == f::root_key.object && binding.role == SceneNodeRole::scene_root &&
                    !binding.behavior_tree && root.member.owner == f::instance &&
                    root.member.placed_root == f::root_id && root.member.cell == f::cell && root.member.order == 0;
            """))
            self.assertEqual(body(source, "inline std::optional<CookedScene> cook_signal("), compact("""
                const auto history = f::reopen();
                if (!history || history->current().activation_snapshot() != rows) { return {}; }
                const auto revision = history->revision();
                const CookSelection wrong_root(*history, revision, f::entry, f::instance, f::root_key,
                    f::rover_id, {{f::root_key, f::root_id}});
                const CookSelection missing_role(*history, revision, f::entry, f::instance, f::root_key, f::root_id, {});
                if (cook_entry(*history, wrong_root) || cook_entry(*history, missing_role)) { return {}; }
                const CookSelection selection(*history, revision, f::entry, f::instance, f::root_key,
                    f::root_id, {{f::root_key, f::root_id}});
                auto product = cook_entry(*history, selection);
                if (!product || !product->get() || !matches_named_product(*product->get(), rows)) { return {}; }
                return product;
            """))

        self.assert_controls(START, check, ("const auto history = f::reopen();", "const auto history = f::make_history();"),
                             ("cook_entry(*history, wrong_root) || cook_entry(*history, missing_role)", "false"),
                             ("auto product = cook_entry(*history, selection);", "auto product = cook_entry(*history, wrong_root);"),
                             ('binding.identity == "SignalRecovery"', "true"),
                             ("data.nodes.size() != 1", "false"),
                             ("!binding.behavior_tree", "true"),
                             ("root.member.placed_root == f::root_id", "true"))

    def test_fresh_live_hierarchy_handles_transforms_and_unassigned_roles(self):
        def check(source):
            self.assertIn("usingSceneHandles=std::array<Handle,6>;", source)
            self.assertEqual(body(source, "inline std::optional<SceneHandles> live_handles("), compact("""
                const auto *world = session.world();
                const auto *data = session.cooked_scene();
                const auto outcome = session.outcome();
                SceneHandles handles{};
                if (!session.running() || !world || !world->epoch() || !data || !matches_named_product(*data, rows) ||
                    rows.size() != handles.size() || world->size() != handles.size() || world->snapshot() != rows ||
                    !outcome || outcome->scheduled || outcome->completed || outcome->outstanding || outcome->remainder ||
                    outcome->state_hash != world->state_hash()) { return {}; }
                const auto root = world->find(f::root_id);
                for (std::size_t i = 0; i < rows.size(); ++i) {
                    const auto &row = rows[i];
                    const auto handle = world->find(row.id);
                    if (!world->alive(handle) || handle.epoch != world->epoch() ||
                        world->parent(handle) != (row.parent ? root : Handle{}) ||
                        world->world_position(handle) != row.local ||
                        session.role(row.id) != (row.id == f::root_id ? &data->nodes.front() : nullptr)) { return {}; }
                    handles[i] = handle;
                }
                return handles;
            """))

        self.assert_controls(START, check, ("std::array<Handle, 6>", "std::array<Handle, 5>"),
                             ("world->snapshot() != rows", "false"),
                             ("outcome->scheduled || outcome->completed", "false"),
                             ("handle.epoch != world->epoch()", "false"),
                             ("world->parent(handle) != (row.parent ? root : Handle{})", "false"),
                             ("world->world_position(handle) != row.local", "false"),
                             ("row.id == f::root_id ? &data->nodes.front() : nullptr", "&data->nodes.front()"),
                             ("handles[i] = handle;", "return handles;"))

    def test_duplicate_refusal_caller_release_and_shutdown_are_mandatory(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run()"), compact("""
                const auto rows = f::expected_rows();
                Standalone session;
                std::optional<SceneHandles> first;
                {
                    const auto product = cook_signal(rows);
                    if (!product || !session.start_cooked(*product, RuntimeConfig{}) ||
                        session.cooked_scene() != product->get()) { return false; }
                    first = live_handles(session, rows);
                    if (!first || session.start_cooked(*product, RuntimeConfig{}) ||
                        session.cooked_scene() != product->get() || live_handles(session, rows) != first) { return false; }
                }
                if (live_handles(session, rows) != first) { return false; }
                session.stop();
                if (session.running() || session.world() || session.cooked_scene() || session.outcome()) { return false; }
                for (const auto &row : rows) {
                    if (session.role(row.id)) { return false; }
                }
                return true;
            """))
            require_order(body(source, "inline bool run_signal_start_cases()"),
                          "if (!egp::native_world_test::signal_start_cases::run()) {",
                          "return false; } return true;")

        self.assert_controls(START, check, ("!product || !session.start_cooked(*product, RuntimeConfig{})", "!product"),
                             ("!first || session.start_cooked(*product, RuntimeConfig{})", "!first"),
                             ("|| live_handles(session, rows) != first", ""),
                             ("\n\t}\n\tif (live_handles(session, rows) != first)", "\n\tif (live_handles(session, rows) != first)"),
                             ("if (live_handles(session, rows) != first)", "if (false)"),
                             ("session.stop();", ""),
                             ("session.running() || session.world() || session.cooked_scene() || session.outcome()", "session.running()"),
                             ("if (session.role(row.id))", "if (false)"),
                             ("if (!egp::native_world_test::signal_start_cases::run())", "if (false)"))


if __name__ == "__main__":
    unittest.main()
