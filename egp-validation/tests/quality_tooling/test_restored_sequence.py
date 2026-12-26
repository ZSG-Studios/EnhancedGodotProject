"""Portable source controls for attaching restored sequences to their runtime."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
OWNER = "restored_sequence.cpp"
RUNTIME = "runtime_restore.cpp"


class RestoredSequenceTests(unittest.TestCase):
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

    def test_observer_is_weak_and_its_results_own_trace_strings(self):
        self.assert_controls("restored_sequence.h",
                             lambda source: require_order(source, "std::weak_ptr<const Owners> view;"),
                             ("std::weak_ptr<const Owners> view;", "std::shared_ptr<const Owners> view;"))

        def check(source):
            require_order(body(source, "struct RestoredSequence::Batch"),
                          "std::shared_ptr<Owners> owners = std::make_shared<Owners>();")
            self.assertEqual(body(source, "RestoredSequence::sequence("), compact("""
                const auto owners = view.lock();
                if (!owners) { return std::nullopt; }
                const auto it = owners->players.find(id);
                if (it == owners->players.end()) { return std::nullopt; }
                const auto &player = *it->second;
                SequenceObservation result{ player.actor(), player.status(), player.last_tick(), {} };
                result.trace.reserve(player.trace().size());
                for (const auto &event : player.trace()) {
                    result.trace.push_back({ event.tick, event.event, std::string(event.task), event.depth });
                }
                return result;
            """))

        self.assert_controls(OWNER, check,
                             ("const auto owners = view.lock();", "static const auto owners = view.lock();"),
                             ("if (!owners) {", "if (false) {"),
                             ("owners->players.find(id)", "owners->players.begin()"),
                             ("std::string(event.task)", 'std::string("")'))
        self.assert_controls("standalone_sequence.h",
                             lambda source: require_order(body(source, "struct SequenceObservationEvent"),
                                                          "std::string task;"),
                             ("std::string task;", "std::string_view task;"))

    def test_batch_matches_the_complete_actor_set_before_resuming(self):
        def check(source):
            require_order(body(source, "bool restore("), """
                const auto *data = product.get();
                if (!data || rows.empty() || rows.size() > data->nodes.size()) { return false; }
                std::map<StableId, const SequenceContinuation *> ordered;
                for (const auto &row : rows) {
                    if (!ordered.emplace(row.actor, &row).second) { return false; }
                }
                std::size_t required = 0;
                for (const auto &node : data->nodes) {
                    if (node.binding.role == documents::SceneNodeRole::behavior_player) {
                        if (!ordered.contains(node.id)) { return false; }
                        ++required;
                    }
                }
                if (required != rows.size()) { return false; }
                for (const auto &[id, row] : ordered) {
                    std::optional<Handle> target;
                    if (row->target) { target = world.find(*row->target); }
                    auto player = row->state.resume(world, clock, product, world.find(id), row->key, target);
                    if (!player || player->status() != SequenceStatus::Running) { return false; }
                    owners->players.emplace(id, std::move(player));
                }
                return true;
            """)

        self.assert_controls(OWNER, check,
                             ("!data || rows.empty() || rows.size() > data->nodes.size()", "!data"),
                             ("!ordered.emplace(row.actor, &row).second", "false"),
                             ("!ordered.contains(node.id)", "false"),
                             ("required != rows.size()", "required > rows.size()"),
                             ("for (const auto &[id, row] : ordered)", "for (const auto &[id, row] : unordered)"),
                             ("target = world.find(*row->target);",
                              "if (world.alive(world.find(*row->target))) { target = world.find(*row->target); }"),
                             ("world.find(id), row->key, target", "world.find(*row->target), row->key, target"),
                             ("row->state.resume", "BehaviorSequence::bind"),
                             ("player->status() != SequenceStatus::Running", "false"))

    def test_private_attach_transfers_all_or_closes_fresh_runtime(self):
        def check(source):
            self.assertEqual(body(source, "RestoredSequence::attach("), compact("""
                if (!runtime.running() || runtime.behavior || runtime.dispatch != RestoredRuntime::DispatchState::Ready) {
                    return std::nullopt;
                }
                #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                try
                #endif
                {
                    auto batch = std::make_unique<Batch>();
                    if (batch->restore(*runtime.world(), runtime.clock(), product, rows)) {
                        RestoredSequence observer(batch->owners);
                        if (runtime.attach_behavior(std::move(batch))) {
                            return observer;
                        }
                    }
                }
                #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                catch (...) {}
                #endif
                runtime.fail();
                return std::nullopt;
            """))

        self.assert_controls(OWNER, check,
                             (" || runtime.behavior", ""),
                             ("runtime.dispatch != RestoredRuntime::DispatchState::Ready", "false"),
                             ("return std::nullopt;\n\t}\n#if", "runtime.fail(); return std::nullopt;\n\t}\n#if"),
                             ("batch->restore(*runtime.world(), runtime.clock(), product, rows)", "true"),
                             ("if (runtime.attach_behavior(std::move(batch))) {", "if (true) {"),
                             ("runtime.fail();", ""),
                             ("catch (...) {", "catch (...) { return std::nullopt;"))

    def test_runtime_attaches_once_and_dispatches_before_ack(self):
        def check(source):
            self.assertEqual(body(source, "RestoredRuntime::attach_behavior("), compact("""
                if (!batch || !running() || behavior || dispatch != DispatchState::Ready || timer->begun() != timer->completed()) {
                    return false;
                }
                behavior = std::move(batch);
                return true;
            """))
            require_order(body(source, "RestoredRuntime::advance("),
                          "dispatch = DispatchState::Started;", "timer->advance(elapsed)", "timer->begin_tick()",
                          "graph->run(scene.world(), *pool)", "physics->commit(scene.world(), tick)",
                          "if (behavior && !behavior->tick()) { fail(); return false; }",
                          "if (!timer->complete_tick(tick)) { fail(); return false; }")

        self.assert_controls(RUNTIME, check,
                             ("!batch || !running() || behavior || ", "!batch || !running() || "),
                             (" || timer->begun() != timer->completed()) {\n\t\treturn false;\n\t}\n\tbehavior", ") {\n\t\treturn false;\n\t}\n\tbehavior"),
                             ("behavior = std::move(batch);", "batch.reset();"),
                             ("if (behavior && !behavior->tick()) {", "if (false) {"),
                             ("if (!timer->complete_tick(tick)) {", "if (false) {"))

    def test_shutdown_expires_observers_and_cancels_running_players(self):
        def check_owner(source):
            self.assertEqual(body(source, "~Owners()"), compact("""
                for (auto &entry : players) {
                    if (entry.second->status() == SequenceStatus::Running) { (void)entry.second->cancel(); }
                }
            """))
            self.assertEqual(body(source, "bool tick() override"), compact("""
                for (auto &entry : owners->players) {
                    auto &player = *entry.second;
                    if (player.status() == SequenceStatus::Succeeded || player.status() == SequenceStatus::Cancelled) {
                        continue;
                    }
                    if (player.tick() == SequenceStatus::Rejected) { return false; }
                }
                return true;
            """))

        self.assert_controls(OWNER, check_owner,
                             ("(void)entry.second->cancel();", ""),
                             ("entry.second->status() == SequenceStatus::Running", "true"),
                             (" || player.status() == SequenceStatus::Cancelled", ""),
                             ("if (player.tick() == SequenceStatus::Rejected) {\n\t\t\t\treturn false;", "if (player.tick() == SequenceStatus::Rejected) {\n\t\t\t\treturn true;"))
        self.assert_controls(RUNTIME,
                             lambda source: require_order(body(source, "RestoredRuntime::fail()"),
                                                          "pool.reset();", "physics.reset();", "behavior.reset();"),
                             ("behavior.reset();", ""), ("pool.reset();", ""))
        self.assert_controls("runtime_restore.h",
                             lambda source: require_order(source, "std::unique_ptr<FixedStep> timer;",
                                                          "mutable CheckpointScene scene;", "std::unique_ptr<BehaviorBatch> behavior;",
                                                          "std::unique_ptr<Scheduler> pool;"),
                             ("std::unique_ptr<BehaviorBatch> behavior;\n\tstd::unique_ptr<PhysicsParticipant> physics;\n\tstd::unique_ptr<Scheduler> pool;",
                              "std::unique_ptr<Scheduler> pool;\n\tstd::unique_ptr<PhysicsParticipant> physics;\n\tstd::unique_ptr<BehaviorBatch> behavior;"))


if __name__ == "__main__":
    unittest.main()
