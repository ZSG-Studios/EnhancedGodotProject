"""Portable controls for the opt-in Standalone native player producer."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
STANDALONE = WORLD / "standalone.cpp"
HEADER = WORLD / "standalone.h"
RUNTIME = WORLD / "world_runtime.cpp"
RUNTIME_HEADER = WORLD / "world_runtime.h"
COOKED_START = "bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config"
PRIVATE_COOKED_START = COOKED_START + ", PlayerOps ops, const terrain::GeneratorBinding *destination)"
START_ROUTE = (
    "const bool started = destination ? runtime.start_bound(std::move(config), *destination)"
    " : runtime.start(std::move(config));"
)
OPT_IN = "bool start_cooked_with_players(const documents::CookedScene &product, RuntimeConfig config)"


class StandalonePlayerTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(file=path.name, mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_cooked_launch_validates_every_binding_before_publication(self):
        def verify(source):
            cooked_start = body(source, PRIVATE_COOKED_START)
            for token in ("runtime.start(", "runtime.start_bound(", "config.scene=", "returntrue;"):
                self.assertEqual(cooked_start.count(token), 1, token)
            self.assertEqual(cooked_start.count("destination"), 2)
            self.assertNotIn("snapshot", cooked_start)
            require_order(
                cooked_start,
                "if (running() || !config.scene.empty() || !product.get()) { return false; }",
                """auto candidate = product; const auto &data = *candidate.get();
                bool found_root = false;
                for (const auto &node : data.nodes) {
                    const auto row = std::lower_bound(data.scene.begin(), data.scene.end(), node.id,
                            [](const Record &record, StableId id) { return record.id < id; });
                    if (row == data.scene.end() || row->id != node.id || node.member.owner != data.instance ||
                        node.member.placed_root != data.root) { return false; }
                    if (node.binding.role == documents::SceneNodeRole::scene_root) {
                        if (found_root || node.id != data.root || row->parent) { return false; }
                        found_root = true;
                    }
                }
                if (!found_root) { return false; }""",
                "config.scene = data.scene;" + START_ROUTE + "if (!started) { return false; }",
                """const World *live = runtime.world();
                for (const auto &node : data.nodes) {
                    if (!live || !live->alive(live->find(node.id))) { stop(); return false; }
                }""",
                "if (ops.bind) {",
                "if (!attach_players(candidate, ops)) { stop(); return false; }",
                "} catch (...) { stop(); return false; }",
                "cooked.emplace(std::move(candidate)); return true;",
            )

        self.check_mutations(
            STANDALONE, verify,
            ("running() || !config.scene.empty() || !product.get()", "running() || !product.get()"),
            ("|| node.member.owner != data.instance", ""),
            ("|| node.member.placed_root != data.root", ""),
            ("|| row->parent", ""),
            ("if (!found_root) { return false; }", ""),
            (START_ROUTE, "const bool started = runtime.start(std::move(config));"),
            (START_ROUTE, START_ROUTE.replace("*destination", "{}")),
            (START_ROUTE, START_ROUTE.replace(
                "destination ?", "destination == nullptr ?")),
            ("if (!started) { return false; }",
             "if (!started && !runtime.start(std::move(config))) { return false; }"),
            ("if (!started) { return false; }", "if (!started) { return true; }"),
            (START_ROUTE, START_ROUTE + "saved_destination = destination;"),
            (START_ROUTE, START_ROUTE + "const auto snapshot = runtime.world()->snapshot();"),
            ("!live || !live->alive(live->find(node.id))", "!live"),
            ("if (ops.bind) {", "if (true) {"),
            ("if (!attach_players(candidate, ops)) { stop(); return false; }",
             "if (!attach_players(candidate, ops)) { return false; }"),
            ("} catch (...) { stop(); return false; }", "} catch (...) { return false; }"),
            ("cooked.emplace(std::move(candidate)); return true;", "return true;"),
        )

    def test_players_have_independent_owners_and_attachment_is_atomic(self):
        def verify(source):
            require_order(
                body(source, "bool Standalone::attach_players("),
                """const auto *live = runtime.world(); const auto *clock = runtime.clock();
                if (!live || !clock || !ops.bind || !ops.step) { return false; }""",
                """std::map<StableId, const documents::CookedNode *> ordered;
                for (const auto &node : product.get()->nodes) {
                    if (node.binding.role == documents::SceneNodeRole::behavior_player &&
                        !ordered.emplace(node.id, &node).second) { return false; }
                }
                if (ordered.empty()) { return false; }""",
                """auto batch = std::make_unique<Players>(players, ops);
                for (const auto &[id, node] : ordered) {
                    auto owner = ops.bind(*live, *clock, product, live->find(id), node->binding.key);
                    if (!owner) { return false; }
                    batch->owners.emplace(id, std::move(owner));
                }
                const auto *view = batch.get();
                if (!runtime.attach_behavior(std::move(batch))) { return false; }
                players = view; return true;""",
            )
            batch = body(source, "struct Standalone::Players final : BehaviorBatch")
            self.assertIn(compact("std::map<StableId, std::unique_ptr<BehaviorPlayer>> owners;"), batch)
            require_order(
                body(batch, "bool tick() override"),
                """for (auto it = owners.begin(); it != owners.end();) {
                    switch (std::invoke(ops.step, *it->second)) {
                        case BehaviorTick::Rejected: return false;
                        case BehaviorTick::Retired: it = owners.erase(it); break;
                        case BehaviorTick::Succeeded: ++it; break;
                    }
                }
                return true;""",
            )

        self.check_mutations(
            STANDALONE, verify,
            ("|| !ops.step", ""),
            ("!ordered.emplace(node.id, &node).second", "(ordered.emplace(node.id, &node), false)"),
            ("if (ordered.empty()) { return false; }", ""),
            ("live->find(id), node->binding.key", "live->find(product.get()->root), node->binding.key"),
            ("live->find(id), node->binding.key", "live->find(id), {}"),
            ("if (!owner) { return false; }", "if (!owner) { continue; }"),
            ("batch->owners.emplace(id, std::move(owner));", "batch->owners.clear(); batch->owners.emplace(id, std::move(owner));"),
            ("if (!runtime.attach_behavior(std::move(batch))) { return false; } players = view;",
             "players = view; if (!runtime.attach_behavior(std::move(batch))) { return false; }"),
            ("case BehaviorTick::Rejected: return false;", "case BehaviorTick::Rejected: return true;"),
            ("it = owners.erase(it);", "++it;"),
        )

        def verify_runtime(source):
            self.assertEqual(body(source, "bool WorldRuntime::attach_behavior("), compact("""
                if (!batch || !running() || behavior || dispatch != DispatchState::Ready ||
                    timer->begun() != timer->completed()) { return false; }
                behavior = std::move(batch); return true;
            """))

        self.check_mutations(
            RUNTIME, verify_runtime,
            ("|| behavior || dispatch != DispatchState::Ready", "|| dispatch != DispatchState::Ready"),
            ("dispatch != DispatchState::Ready || timer->begun() != timer->completed()) { return false; } behavior = std::move(batch);", "dispatch != DispatchState::Ready) { return false; } behavior = std::move(batch);"),
        )

    def test_metadata_route_never_names_concrete_player_functions(self):
        def verify_header(source):
            declaration = "template <typename Player = BehaviorPlayer> requires std::is_same_v<Player, BehaviorPlayer>"
            self.assertIn(compact(declaration + " [[nodiscard]] " + OPT_IN), source)
            standalone = body(source, "class Standalone")
            private_cooked = compact(
                "[[nodiscard]] bool start_cooked(const documents::CookedScene &product, RuntimeConfig config,"
                " PlayerOps ops, const terrain::GeneratorBinding *destination = nullptr);"
            )
            self.assertEqual(standalone.count(private_cooked), 1)
            before_cooked = standalone.partition(private_cooked)[0]
            self.assertRegex(before_cooked, r"private:(?:(?!public:|protected:).)*$")
            opt_in = body(source, OPT_IN)
            self.assertEqual(opt_in, compact(
                "return start_cooked(product, std::move(config), { &Player::bind, &Player::tick });"))
            self.assertNotRegex(source, r"BehaviorPlayer::(?:bind|tick)\b")
            outside_opt_in = source.replace(opt_in, "", 1)
            self.assertNotRegex(outside_opt_in, r"Player::(?:bind|tick)\b")

        self.check_mutations(
            HEADER, verify_header,
            ("{ &Player::bind, &Player::tick }", "{}"),
            ("{ &Player::bind, &Player::tick }", "{ &BehaviorPlayer::bind, &BehaviorPlayer::tick }"),
            ("requires std::is_same_v<Player, BehaviorPlayer>", ""),
            ("const terrain::GeneratorBinding *destination = nullptr);",
             "const terrain::GeneratorBinding *destination);"),
            ("private: friend class RuntimeTimers;", "public: friend class RuntimeTimers;"),
            ("return runtime.advance(elapsed);", "auto step = &BehaviorPlayer::tick; return runtime.advance(elapsed);"),
            ("void stop() noexcept { runtime.stop(); }",
             "void stop() noexcept { auto bind = &BehaviorPlayer::bind; runtime.stop(); }"),
        )

        def verify_standalone(source):
            self.assertEqual(body(source, COOKED_START + ")"), compact(
                "return start_cooked(product, std::move(config), {});"))
            self.assertNotIn("BehaviorPlayer::", source)
            self.assertNotIn("->tick()", source)
            self.assertNotIn('behavior_player.cpp', source)
            self.assertNotRegex(source, r"start_sequences|start_cooked_with_sequences|attach_sequences|BehaviorSequence")

        self.check_mutations(
            STANDALONE, verify_standalone,
            ("return start_cooked(product, std::move(config), {});",
             "return start_cooked_with_players(product, std::move(config));"),
            ("std::invoke(ops.step, *it->second)", "it->second->tick()"),
            (START_ROUTE, START_ROUTE + "if (!attach_sequences(limits)) { return false; }"),
            ("ops.bind(*live, *clock, product,", "BehaviorPlayer::bind(*live, *clock, product,"),
        )

        for path in (RUNTIME, RUNTIME_HEADER):
            with self.subTest(path=path.name):
                self.assertNotIn("BehaviorPlayer", compact(path.read_text(encoding="utf-8")))

    def test_observer_clears_before_services_and_dispatch_uses_runtime_clock(self):
        def verify_header(source):
            require_order(body(source, "class Standalone"), "const Players *players = nullptr;",
                          "std::optional<documents::CookedScene> cooked;", "WorldRuntime runtime;")
            self.assertEqual(body(source, "bool advance(FixedStep::Count elapsed)"), "returnruntime.advance(elapsed);")
            self.assertEqual(body(source, "void stop() noexcept"), "runtime.stop();")
            self.assertNotRegex(source, r"\bFixedStep\w*\{|make_unique<FixedStep>|newFixedStep")

        self.check_mutations(
            HEADER, verify_header,
            ("const Players *players = nullptr; std::optional<documents::CookedScene> cooked; WorldRuntime runtime;",
             "WorldRuntime runtime; const Players *players = nullptr; std::optional<documents::CookedScene> cooked;"),
            ("return runtime.advance(elapsed);", "return extra_clock.advance(elapsed);"),
        )

        def verify_observer(source):
            self.assertNotRegex(source, r"make_unique<FixedStep>|newFixedStep|FixedStep\w+\(")
            self.assertEqual(body(source, "~Players() override"), "observer=nullptr;")
            self.assertEqual(body(source, "std::optional<BehaviorObservation> Standalone::player("), compact("""
                if (!running() || !players) { return std::nullopt; }
                const auto it = players->owners.find(id);
                if (it == players->owners.end() || it->second->retired()) { return std::nullopt; }
                return BehaviorObservation{ it->second->actor(), it->second->last_tick() };
            """))

        self.check_mutations(
            STANDALONE, verify_observer,
            ("~Players() override { observer = nullptr; }", "~Players() override {}"),
            ("!running() || !players", "!players"),
            ("|| it->second->retired()", ""),
            ("it->second->last_tick()", "runtime.clock()->scheduled()"),
            ("const auto *clock = runtime.clock();", "const auto clock = std::make_unique<FixedStep>(10, 1);"),
        )

        def verify_runtime(source):
            self.assertEqual(source.count("std::make_unique<FixedStep>"), 1)
            require_order(
                source,
                '{"world", {"schema"}, [this] { return initialize_world(); }, [this] { scene.reset(); }}',
                '{"clock", {"graph"}, [this] { return initialize_clock(); }, [this] { timer.reset(); }}',
                '{"scheduler", {"clock"}, [this] { return initialize_scheduler(); }, [this] { pool.reset(); physics.reset(); behavior.reset(); completion.reset(); }}',
            )
            advance = body(source, "bool WorldRuntime::advance_impl(")
            self.assertEqual(advance.count("behavior->tick()"), 1)
            self.assertEqual(advance.count("completion->completed("), 1)
            require_order(
                advance,
                "if (!timer->advance(elapsed)) { return false; }",
                "const auto epoch = completion ? scene->epoch() : 0;",
                "while (const auto tick = timer->begin_tick()) {",
            )
            require_order(
                body(advance, "while (const auto tick = timer->begin_tick())"),
                "if (!graph->run(*scene, *pool) || (completion && scene->epoch() != epoch)) { stop(); return false; }",
                "store->prune_stale();",
                "if (!physics->commit(*scene, tick) || dispatch == DispatchState::StopRequested)",
                """if (behavior) {
                    dispatch = DispatchState::Callback;
                    if (!behavior->tick() || dispatch == DispatchState::StopRequested) { services.stop(); return false; }
                    dispatch = DispatchState::Started;
                }
                if (!timer->complete_tick(tick)) { stop(); return false; }
                if (completion) {
                    dispatch = DispatchState::Callback;
                    if (!completion->completed(*scene, *timer, tick) || dispatch == DispatchState::StopRequested) {
                        services.stop(); return false;
                    }
                    dispatch = DispatchState::Started;
                }""",
            )

        self.check_mutations(
            RUNTIME, verify_runtime,
            ("pool.reset(); physics.reset(); behavior.reset();", "pool.reset(); physics.reset();"),
            ("behavior.reset(); completion.reset();", "completion.reset(); behavior.reset();"),
            ("behavior.reset(); completion.reset();", "behavior.reset();"),
            ('{ "scheduler", { "clock" }', '{ "scheduler", { "graph" }'),
            ("while (const auto tick = timer->begin_tick())", "while (const auto tick = behavior_clock->begin_tick())"),
            ("!behavior->tick() || dispatch == DispatchState::StopRequested", "!behavior->tick()"),
            ("if (behavior) {", "if (behavior) { behavior->tick();"),
            ("(completion && scene->epoch() != epoch)", "(scene->epoch() != epoch)"),
            ("if (!timer->complete_tick(tick)) {", "if (completion) { completion->completed(*scene, *timer, tick); } "
             "if (!timer->complete_tick(tick)) {"),
            ("!completion->completed(*scene, *timer, tick) || dispatch == DispatchState::StopRequested",
             "!completion->completed(*scene, *timer, tick)"),
            ("!completion->completed(*scene, *timer, tick)", "(completion->completed(*scene, *timer, tick), false)"),
        )


    def test_ordinary_and_observed_advance_each_forward_once(self):
        def runtime_routes(source):
            self.assertEqual(body(source, "bool WorldRuntime::advance("),
                             "returnadvance_impl(elapsed,nullptr);")
            self.assertEqual(body(source, "bool WorldRuntime::advance_observed("),
                             "returnadvance_impl(elapsed,&sink);")
            self.assertEqual(source.count("advance_impl("), 3)

        self.check_mutations(RUNTIME, runtime_routes, *(
            ("return advance_impl(elapsed, nullptr);", "return true;"),
            ("return advance_impl(elapsed, nullptr);",
             "advance_impl(elapsed, nullptr); return advance_impl(elapsed, nullptr);"),
            ("return advance_impl(elapsed, &sink);", "return advance_impl(elapsed, nullptr);"),
            ("return advance_impl(elapsed, &sink);", "return true;"),
            ("return advance_impl(elapsed, &sink);",
             "advance_impl(elapsed, &sink); return advance_impl(elapsed, &sink);"),
        ))

        def standalone_routes(source):
            owner = body(source, "class Standalone")
            self.assertEqual(body(owner, "bool advance(FixedStep::Count elapsed)"),
                             "returnruntime.advance(elapsed);")
            self.assertEqual(body(owner, "bool advance_observed(FixedStep::Count elapsed, CompletedTickSink &sink)"),
                             "returnruntime.advance_observed(elapsed,sink);")

        self.check_mutations(HEADER, standalone_routes, *(
            ("return runtime.advance(elapsed);", "return true;"),
            ("return runtime.advance(elapsed);",
             "runtime.advance(elapsed); return runtime.advance(elapsed);"),
            ("return runtime.advance_observed(elapsed, sink);", "return runtime.advance(elapsed);"),
            ("return runtime.advance_observed(elapsed, sink);",
             "runtime.advance_observed(elapsed, sink); return runtime.advance_observed(elapsed, sink);"),
        ))

    def test_observation_follows_ack_and_completion_inside_the_tick_loop(self):
        observer = """if (sink) {
            dispatch = DispatchState::Callback;
            if (!sink->observe(*scene, *timer, tick) || dispatch == DispatchState::StopRequested) {
                services.stop(); return false;
            }
            dispatch = DispatchState::Started;
        }"""

        completion = """if (completion) {
            dispatch = DispatchState::Callback;
            if (!completion->completed(*scene, *timer, tick) || dispatch == DispatchState::StopRequested) {
                services.stop(); return false;
            }
            dispatch = DispatchState::Started;
        }"""

        def verify(source):
            loop = body(body(source, "bool WorldRuntime::advance_impl("),
                        "while (const auto tick = timer->begin_tick())")
            self.assertEqual(source.count("sink->observe("), 1)
            require_order(loop, "if (!timer->complete_tick(tick)) { stop(); return false; }",
                          "if (completion) {", "!completion->completed(*scene, *timer, tick)", observer)
            self.assertTrue(loop.endswith(compact(observer)))

        self.check_mutations(RUNTIME, verify, *(
            (observer, ""),
            (observer, observer + observer),
            ("if (sink) {", "if (sink && completion) {"),
            ("sink->observe(*scene, *timer, tick)", "sink->observe(*scene, *timer, 0)"),
            (observer, observer.replace(" || dispatch == DispatchState::StopRequested", "")),
            (observer, observer.replace("services.stop();", "")),
            (observer, observer.replace("dispatch = DispatchState::Callback;", "")),
            (observer, observer.replace("dispatch = DispatchState::Started;", "")),
            (completion + observer, observer + completion),
        ))


if __name__ == "__main__":
    unittest.main()
