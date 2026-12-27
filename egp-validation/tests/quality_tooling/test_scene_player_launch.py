"""Source controls for the retained scene export to authored player launch."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
LAUNCH = "scene_player_launch.h"
STANDALONE = "standalone.cpp"
RUNTIME = "world_runtime.cpp"
PLAYER = "behavior_player.cpp"


class ScenePlayerLaunchTests(unittest.TestCase):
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

    def test_preflight_resolves_the_exact_pick_before_starting(self):
        def check(source):
            self.assertTrue(body(source, "launch_scene_player(").startswith(compact("""
                const auto *data = entry.get();
                if (session.running() || !data || !entry.matches(product, expected_roles)) {
                    return std::nullopt;
                }
                const auto picked = data->picked;
                const auto row = std::lower_bound(data->rows.begin(), data->rows.end(), picked,
                        [](const SceneExportRow &value, StableId id) { return value.id < id; });
                if (row == data->rows.end() || row->id != picked || row->key < expected_actor ||
                        expected_actor < row->key) {
                    return std::nullopt;
                }
                const auto *issued = data->product.get();
                const auto node = std::find_if(issued->nodes.begin(), issued->nodes.end(),
                        [picked](const CookedNode &value) { return value.id == picked; });
                if (node == issued->nodes.end() || node->binding.role != SceneNodeRole::behavior_player ||
                        node->binding.key < row->key || row->key < node->binding.key) {
                    return std::nullopt;
                }
                if (!session.start_cooked_with_players(data->product, std::move(config))) {
            """)))

        self.assert_controls(LAUNCH, check,
                             ("session.running() || ", ""),
                             ("!data || ", ""),
                             ("entry.matches(product, expected_roles)", "entry.matches(data->product, expected_roles)"),
                             ("row->id != picked", "false"),
                             ("row->key < expected_actor || expected_actor < row->key", "row->key < expected_actor"),
                             ("SceneNodeRole::behavior_player", "SceneNodeRole::scene_root"),
                             ("node->binding.key < row->key || row->key < node->binding.key", "false"),
                             ("start_cooked_with_players(data->product", "start_cooked(data->product"))

    def test_issuance_matches_immutable_storage_and_the_full_ordered_graph(self):
        def check_export(source):
            require_order(source, "std::shared_ptr<const Data> data;",
                          "data(std::make_shared<const Data>(std::move(value)))")
            self.assertEqual(body(source, "bool matches(const CookedScene"), compact("""
                const auto *issued = candidate.get();
                return data && issued && data->product.get() == issued && same_roles(*issued, expected);
            """))
            require_order(body(source, "static bool same_roles("),
                          "!(a.key < b.key) && !(b.key < a.key) && a.identity == b.identity",
                          "a.role == b.role && a.behavior_tree == b.behavior_tree",
                          "a.identity == b.identity && a.child_ids == b.child_ids && a.override_names == b.override_names",
                          "a.root_task == b.root_task && same_task(a, b)", """
                return std::equal(product.nodes.begin(), product.nodes.end(), expected.nodes.begin(), expected.nodes.end(), same_node) &&
                       std::equal(product.trees.begin(), product.trees.end(), expected.trees.begin(), expected.trees.end(), same_tree) &&
                       std::equal(product.sequences.begin(), product.sequences.end(), expected.sequences.begin(), expected.sequences.end(), same_task);
            """)

        self.assert_controls("scene_export_entry.h", check_export,
                             ("data->product.get() == issued", "data->product.get()->scene == issued->scene"),
                             ("same_roles(*issued, expected)", "true"),
                             ("a.root_task == b.root_task && ", ""),
                             ("expected.sequences.end(), same_task", "expected.sequences.end(), same_node"))

        def check_key(source):
            self.assertEqual(body(source, "bool operator<(const Key &other) const"), compact("""
                return std::tie(scene, path, object) < std::tie(other.scene, other.path, other.object);
            """))

        self.assert_controls("documents.h", check_key,
                             ("std::tie(scene, path, object) < std::tie(other.scene, other.path, other.object)",
                              "std::tie(scene, object) < std::tie(other.scene, other.object)"))

    def test_startup_observes_the_live_zero_tick_binding_or_stops(self):
        def check(source):
            self.assertEqual(body(source, "struct ScenePlayerLaunch"), compact("""
                StableId picked;
                BehaviorObservation player;
            """))
            self.assertTrue(body(source, "launch_scene_player(").endswith(compact("""
                if (!session.start_cooked_with_players(data->product, std::move(config))) {
                    return std::nullopt;
                }
                const auto player = session.player(picked);
                const auto *world = session.world();
                if (session.cooked_scene() != issued || session.role(picked) != &*node || !player ||
                        player->last_tick != 0 || !world || !world->alive(player->actor) ||
                        world->find(picked) != player->actor) {
                    session.stop();
                    return std::nullopt;
                }
                return ScenePlayerLaunch{ picked, *player };
            """)))

        self.assert_controls(LAUNCH, check,
                             ("BehaviorObservation player;", "const BehaviorObservation &player;"),
                             ("const auto player = session.player(picked);",
                              "session.advance(1); const auto player = session.player(picked);"),
                             ("session.cooked_scene() != issued", "false"),
                             ("session.role(picked) != &*node", "false"),
                             ("player->last_tick != 0", "false"),
                             ("!world->alive(player->actor)", "false"),
                             ("world->find(picked) != player->actor", "false"),
                             ("session.stop();", ""))

    def test_session_and_player_retain_product_after_caller_release(self):
        require_order(compact((WORLD / "standalone.h").read_text(encoding="utf-8")),
                      "return start_cooked(product, std::move(config), { &Player::bind, &Player::tick });",
                      "std::optional<documents::CookedScene> cooked;")

        def check_start(source):
            require_order(body(source, "bool Standalone::start_cooked(const documents::CookedScene &product,"
                                       " RuntimeConfig config, PlayerOps ops,"
                                       " const terrain::GeneratorBinding *destination)"),
                          "auto candidate = product;",
                          "config.scene = data.scene;",
                          "const bool started = destination ? runtime.start_bound(std::move(config), *destination)"
                          " : runtime.start(std::move(config));",
                          "if (!started) { return false; }",
                          "if (!attach_players(candidate, ops)) { stop(); return false; }",
                          "cooked.emplace(std::move(candidate));", "return true;")

        self.assert_controls(STANDALONE, check_start,
                             ("auto candidate = product;", "const auto &candidate = product;"),
                             ("runtime.start_bound(std::move(config), *destination)",
                              "runtime.start_bound(std::move(config), {})"),
                             ("if (!started) {\n\t\treturn false;", "if (!started) {\n\t\treturn true;"),
                             ("cooked.emplace(std::move(candidate));", ""))
        self.assert_controls("behavior_player.h",
                             lambda source: require_order(source, "const documents::CookedScene retained;",
                                                          "const documents::CookedNode &player_node;"),
                             ("const documents::CookedScene retained;", "const documents::CookedScene &retained;"))
        self.assert_controls(PLAYER,
                             lambda source: require_order(source, "owner(p_actor), retained(product), player_node(p_node)"),
                             ("retained(product)", "retained()"))

    def test_player_uses_the_runtime_world_and_clock(self):
        def check_standalone(source):
            require_order(body(source, "bool Standalone::attach_players("),
                          "const auto *live = runtime.world();", "const auto *clock = runtime.clock();",
                          "auto owner = ops.bind(*live, *clock, product, live->find(id), node->binding.key);",
                          "batch->owners.emplace(id, std::move(owner));",
                          "if (!runtime.attach_behavior(std::move(batch))) { return false; }", "players = view;")
            require_order(body(source, "Standalone::player("),
                          "if (!running() || !players) { return std::nullopt; }",
                          "if (it == players->owners.end() || it->second->retired()) { return std::nullopt; }",
                          "return BehaviorObservation{ it->second->actor(), it->second->last_tick() };")

        self.assert_controls(STANDALONE, check_standalone,
                             ("const auto *clock = runtime.clock();\n\tif (!live",
                              "const FixedStep local{1, 1}; const auto *clock = &local;\n\tif (!live"),
                             ("live->find(id), node->binding.key", "Handle{}, node->binding.key"),
                             ("it->second->actor(), it->second->last_tick()", "it->second->actor(), 0"))

        def check_runtime(source):
            require_order(body(source, "bool WorldRuntime::initialize_clock()"),
                          "std::make_unique<FixedStep>(pending->config.duration, pending->config.max_ticks_per_batch)",
                          "timer = std::move(candidate);")
            require_order(body(source, "bool WorldRuntime::advance_impl("),
                          "timer->advance(elapsed)", "timer->begin_tick()", "graph->run(*scene, *pool)",
                          "!behavior->tick()", "timer->complete_tick(tick)")

        self.assert_controls(RUNTIME, check_runtime,
                             ("std::make_unique<FixedStep>(pending->config.duration, pending->config.max_ticks_per_batch)",
                              "FixedStep::from_completed(pending->config.duration, pending->config.max_ticks_per_batch, 1)"),
                             ("!behavior->tick()", "false"))

        def check_player(source):
            require_order(body(source, "BehaviorPlayer::bind("),
                          "if (!data || !clock.valid() || clock.scheduled() || clock.remainder() || !world.alive(actor))",
                          "new BehaviorPlayer(world, clock, product, actor, *node, *tree, *task)")
            require_order(body(source, "BehaviorPlayer::tick()"),
                          "const auto current = clock.begun();",
                          "clock.completed() != last || current <= last || current > clock.scheduled()",
                          "last = current;")

        self.assert_controls(PLAYER, check_player,
                             ("clock.scheduled() || clock.remainder() || ", ""),
                             ("last = current;", "last = 0;"))


    def test_only_direct_bound_start_forwards_a_generator(self):
        def check(source):
            self.assertEqual(body(source, "bool WorldRuntime::start(RuntimeConfig config)"),
                             compact("return start_impl({ std::move(config), std::nullopt });"))
            self.assertEqual(body(source, "bool WorldRuntime::start_bound(RuntimeConfig config, "
                                          "terrain::GeneratorBinding binding)"),
                             compact("return start_impl({ std::move(config), std::move(binding) });"))
            self.assertEqual(body(source, "bool WorldRuntime::start_impl(Startup startup)"), compact("""
                if (services.state() != Lifecycle::State::Ready) { return false; }
                pending.emplace(std::move(startup));
                const bool started = services.start();
                pending.reset();
                return started;
            """))

        self.assert_controls(RUNTIME, check,
                             ("std::move(config), std::nullopt",
                              "std::move(config), terrain::GeneratorBinding::make(terrain::current_identity())"),
                             ("std::move(config), std::move(binding)", "std::move(config), std::nullopt"),
                             ("services.state() != Lifecycle::State::Ready", "false"),
                             ("pending.emplace(std::move(startup));", "pending.emplace();"),
                             ("const bool started = services.start();\n\tpending.reset();",
                              "pending.reset();\n\tconst bool started = services.start();"),
                             ("pending.reset();", ""),
                             ("return started;", "return true;"))

    def test_fresh_world_and_tick_state_refuse_stale_handles(self):
        def check_runtime(source):
            require_order(body(source, "bool WorldRuntime::initialize_world()"),
                          "auto candidate = pending->binding ? std::make_unique<World>(*pending->binding)"
                          " : std::make_unique<World>();",
                          "if (!candidate->epoch() || !candidate->spawn_batch(pending->config.scene)) { return false; }",
                          "scene = std::move(candidate);")

        self.assert_controls(RUNTIME, check_runtime,
                             ("pending->binding ?", "!pending->binding ?"),
                             ("std::make_unique<World>(*pending->binding)", "std::make_unique<World>()"),
                             ("!candidate->epoch() || ", ""),
                             ("!candidate->spawn_batch(pending->config.scene)", "false"))

        def check_world(source):
            require_order(source, "World::World(std::uint32_t limit) : current_epoch(allocate_epoch())")
            require_order(body(source, "bool World::alive(Handle h) const"),
                          "h.epoch == 0 || h.epoch != current_epoch || h.slot >= state.slots.size()",
                          "slot.id != 0 && slot.generation == h.generation")

        self.assert_controls("world.cpp", check_world,
                             ("current_epoch(allocate_epoch())", "current_epoch(1)"),
                             ("h.epoch == 0 || h.epoch != current_epoch || ", ""))

        self.assert_controls("fixed_step.h",
                             lambda source: require_order(source, "Count scheduled_count = 0;", "Count begun_count = 0;",
                                                          "Count completed_count = 0;", "Count partial = 0;"),
                             ("Count completed_count = 0;", "Count completed_count = 1;"))
        self.assert_controls("behavior_player.h",
                             lambda source: require_order(source, "FixedStep::Count last = 0;"),
                             ("FixedStep::Count last = 0;", "FixedStep::Count last = 1;"))


if __name__ == "__main__":
    unittest.main()
