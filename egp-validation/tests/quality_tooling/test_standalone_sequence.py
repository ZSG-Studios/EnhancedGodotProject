"""Source controls for the opt-in Standalone sequence batch and its fixture."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


ROOT = Path(__file__).resolve().parents[3]
WORLD = ROOT / "egp-engine/core/egp_world"
FIXTURE = ROOT / "egp-validation/tests/native_world/standalone_sequence_cases.h"
GRAPHS = ROOT / "egp-tools/xmake"
SEQUENCE_UNITS = ("behavior_sequence.cpp", "behavior_sequence_state.cpp", "standalone_sequence.cpp")


def load(path):
    return compact(path.read_text(encoding="utf-8"))


def load_graph(target):
    text = (GRAPHS / f"native_world_{target}.lua").read_text(encoding="utf-8")
    return compact(re.sub(r"--[^\n]*", "", text))


def check_session_providers(graph):
    entries = re.findall(r'add_files\(((?:path\.join\((?:world|root),"[^"]+"\),?)+)\)', graph)
    sources = re.findall(r'path\.join\((?:world|root),"([^"]+)"\)', ",".join(entries))
    expected = ("behavior_player.cpp", *SEQUENCE_UNITS, "egp-validation/tests/native_world/session.cpp")
    if tuple(source for source in sources if source in expected) != expected:
        raise AssertionError("Session must register the player, sequence providers and driver once in order")


def check_attachment(source):
    require_order(
        body(source, "bool Standalone::attach_sequences("),
        "const auto *live = runtime.world(); const auto *clock = runtime.clock();",
        "if (!data || !live || !clock || limits.empty() || limits.size() > data->nodes.size()) { return false; }",
        "node.binding.role == documents::SceneNodeRole::behavior_player && !players_by_id.emplace(node.id, &node).second",
        "if (players_by_id.size() != limits.size()) { return false; }",
        "auto batch = std::make_unique<Sequences>(sequences);",
        "if (it == players_by_id.end()) { return false; }",
        "if (limit.target) { target = live->find(*limit.target); }",
        """
        auto owner = BehaviorSequence::bind(*live, *clock, *cooked, live->find(limit.actor),
                it->second->binding.key, limit.budget, target);
        if (!owner) { return false; }
        batch->owners.emplace(limit.actor, std::move(owner));
        players_by_id.erase(it);
        """,
        """
        auto *view = batch.get();
        if (!runtime.attach_behavior(std::move(batch))) { return false; }
        sequences = view;
        return true;
        """,
    )
    require_order(
        body(source, "bool Standalone::start_cooked_with_sequences("),
        "if (!start_cooked(product, std::move(config))) { return false; }",
        "if (attach_sequences(limits)) { return true; }",
        "stop(); return false; }",
        "stop(); return false;",
    )


def check_batch(source):
    batch = body(source, "struct Standalone::Sequences final : BehaviorBatch")
    require_order(
        body(batch, "~Sequences() override"),
        "observer = nullptr; for (auto &entry : owners) { (void)entry.second->cancel(); }",
    )
    require_order(
        body(batch, "bool tick() override"),
        """
        for (auto &entry : owners) {
            auto &owner = *entry.second;
            if (owner.status() == SequenceStatus::Succeeded || owner.status() == SequenceStatus::Cancelled) {
                continue;
            }
            if (owner.tick() == SequenceStatus::Rejected) { return false; }
        }
        return true;
        """,
    )
    require_order(batch, "std::map<StableId, std::unique_ptr<BehaviorSequence>> owners;")
    require_order(
        body(source, "bool Standalone::cancel_sequence("),
        "if (!running() || !sequences) { return false; }",
        "const auto it = sequences->owners.find(id);",
        "return it != sequences->owners.end() && it->second->cancel();",
    )
    require_order(
        body(source, "Standalone::sequence(StableId id) const"),
        "if (!running() || !sequences) { return {}; }",
        "const auto it = sequences->owners.find(id); if (it == sequences->owners.end()) { return {}; }",
        """
        const auto &owner = *it->second;
        SequenceObservation result{ owner.actor(), owner.status(), owner.last_tick(), {} };
        result.trace.reserve(owner.trace().size());
        for (const auto &event : owner.trace()) {
            result.trace.push_back({ event.tick, event.event, std::string(event.task), event.depth });
        }
        return result;
        """,
    )


def check_cancel(source):
    require_order(
        body(source, "bool BehaviorSequence::cancel()"),
        "if (state != SequenceStatus::Ready && state != SequenceStatus::Running) { return false; }",
        "events.push_back({ clock.begun(), SequenceEvent::Cancelled, visits[index].task, open.empty() ? 0 : open.size() - 1 });",
        "open.clear(); state = SequenceStatus::Cancelled; return true;",
    )


def check_runtime(source):
    require_order(
        source,
        '{ "clock", { "graph" }, [this] { return initialize_clock(); }, [this] { timer.reset(); } }',
        '{ "scheduler", { "clock" }, [this] { return initialize_scheduler(); }, [this] {',
        "pool.reset(); physics.reset(); behavior.reset();",
    )
    require_order(
        body(source, "bool WorldRuntime::advance("),
        "graph->run(*scene, *pool)", "physics->commit(*scene, tick)",
        """
        if (behavior) {
            dispatch = DispatchState::Callback;
            if (!behavior->tick() || dispatch == DispatchState::StopRequested) {
                services.stop(); return false;
            }
            dispatch = DispatchState::Started;
        }
        if (!timer->complete_tick(tick)) { stop(); return false; }
        """,
    )


def check_metadata_source(header, implementation):
    for token in ("standalone_sequence.h", "behavior_sequence.h", "BehaviorSequence::"):
        if token in header or token in implementation:
            raise AssertionError(f"ordinary Standalone pulls in {token}")
    if any(name in implementation for name in ("attach_sequences(", "start_cooked_with_sequences(", "cancel_sequence(")):
        raise AssertionError("ordinary Standalone refers to optional sequence entry points")
    require_order(header, "struct Sequences;", "Sequences *sequences = nullptr;", "WorldRuntime runtime;")
    require_order(
        body(implementation, "bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config)"),
        "return start_cooked(product, std::move(config), {});",
    )
    require_order(
        body(implementation, "bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config, PlayerOps ops)"),
        "if (running() || !config.scene.empty() || !product.get()) { return false; }",
        "if (!runtime.start(std::move(config))) { return false; }",
        "if (ops.bind)", "attach_players(candidate, ops)", "cooked.emplace(std::move(candidate));",
    )


class StandaloneSequence(unittest.TestCase):
    def check_mutations(self, source, check, mutations):
        check(source)
        for original, replacement in mutations:
            with self.subTest(original=original):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    check(source.replace(needle, compact(replacement), 1))

    def test_opt_in_binds_once_to_the_live_clock_and_identity(self):
        self.check_mutations(load(WORLD / "standalone_sequence.cpp"), check_attachment, (
            ("BehaviorSequence::bind(*live, *clock,", "BehaviorSequence::bind(*live, alternate_clock,"),
            ("live->find(limit.actor),", "Handle{},"),
            ("players_by_id.erase(it);", ""),
            ("target = live->find(*limit.target);", ""),
            ("if (!runtime.attach_behavior(std::move(batch))) { return false; } sequences = view;",
             "sequences = view; if (!runtime.attach_behavior(std::move(batch))) { return false; }"),
            ("if (!start_cooked(product, std::move(config))) { return false; }",
             "if (!start_cooked(product, std::move(config))) { stop(); return false; }"),
        ))

    def test_batch_preserves_historical_identity_and_owns_trace_copies(self):
        self.check_mutations(load(WORLD / "standalone_sequence.cpp"), check_batch, (
            ("std::map<StableId, std::unique_ptr<BehaviorSequence>> owners;",
             "std::unordered_map<StableId, std::unique_ptr<BehaviorSequence>> owners;"),
            ("SequenceObservation result{ owner.actor(),", "SequenceObservation result{ Handle{},"),
            ("std::string(event.task)", 'std::string("lost")'),
            (" || owner.status() == SequenceStatus::Cancelled", ""),
            ("observer = nullptr;", ""),
            ("(void)entry.second->cancel();", ""),
            ("return it != sequences->owners.end() && it->second->cancel();", "return true;"),
        ))
        require_order(load(WORLD / "standalone_sequence.h"), "std::string task;", "std::vector<SequenceObservationEvent> trace;")

    def test_cancellation_is_single_and_teardown_precedes_clock_release(self):
        self.check_mutations(load(WORLD / "behavior_sequence.cpp"), check_cancel, (
            ("bool BehaviorSequence::cancel() { if (state != SequenceStatus::Ready && state != SequenceStatus::Running)",
             "bool BehaviorSequence::cancel() { if (state != SequenceStatus::Ready)"),
            ("open.clear(); state = SequenceStatus::Cancelled;", "open.clear();"),
            ("clock.begun(), SequenceEvent::Cancelled, visits[index].task", "0, SequenceEvent::Cancelled, visits[index].task"),
        ))
        self.check_mutations(load(WORLD / "world_runtime.cpp"), check_runtime, (
            ('"scheduler", { "clock" }', '"scheduler", { "graph" }'),
            ("behavior.reset();", ""),
            ("!behavior->tick() || dispatch == DispatchState::StopRequested", "dispatch == DispatchState::StopRequested"),
        ))
        fixture = load(FIXTURE)
        require_order(
            body(fixture, "inline bool interruption("),
            "const auto saved = session.sequence(70);",
            "!session.cancel_sequence(70) || session.cancel_sequence(70) || !committed(session, 1)",
            "!at(session, 70, a, Status::Cancelled, 1, cancelled)",
            "session.stop();",
            "return closed(session) && saved && saved->status == Status::Running && saved->trace ==",
        )

    def test_legacy_and_metadata_only_paths_do_not_pull_sequence_provider(self):
        header = load(WORLD / "standalone.h")
        implementation = load(WORLD / "standalone.cpp")
        check_metadata_source(header, implementation)
        with self.assertRaises(AssertionError):
            check_metadata_source(header + '#include"standalone_sequence.h"', implementation)
        with self.assertRaises(AssertionError):
            check_metadata_source(header, implementation + "BehaviorSequence::bind")
        for target in ("dedicated", "dedicated_lifecycle", "editor_input"):
            with self.subTest(target=target):
                graph = load_graph(target)
                self.assertIn('"standalone.cpp"', graph)
                for unit in SEQUENCE_UNITS:
                    self.assertNotIn(f'"{unit}"', graph)
        require_order(
            body(load(FIXTURE), "inline bool policies()"),
            "legacy.start_cooked_with_players(*product, settings(1, Route::Normal)) || !closed(legacy)",
            "!metadata.start_cooked(*product, settings(1, Route::Normal)) || !metadata.advance(10)",
            "!committed(metadata, 1) || metadata.sequence(70) || metadata.sequence(20) || metadata.cancel_sequence(70)",
        )

    def test_session_registers_each_opt_in_provider_once_in_order(self):
        calls = tuple(f'path.join(world, "{unit}"),' for unit in SEQUENCE_UNITS)
        self.check_mutations(load_graph("session"), check_session_providers, (
            *((call, "") for call in calls),
            *((call, call + call) for call in calls),
            (calls[0] + calls[1], calls[1] + calls[0]),
            (calls[1] + calls[2], calls[2] + calls[1]),
        ))


if __name__ == "__main__":
    unittest.main()
