"""Portable source controls for the opt-in Standalone hearing installer."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine"
WORLD = ENGINE / "core/egp_world"
OPT_IN = "standalone_hearing.cpp"
SEQUENCE = "standalone_sequence.cpp"
RUNTIME = "world_runtime.cpp"


class StandaloneHearingTests(unittest.TestCase):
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

    def test_installer_accepts_only_ready_live_sequence_players(self):
        def check(source):
            require_order(body(source, "Standalone::attach_hearing("), """
                if (!sequences || !runtime.running() || runtime.dispatch != WorldRuntime::DispatchState::Ready ||
                        listeners.size() > Hearing::max_listeners) {
                    return std::nullopt;
                }
                for (const auto &listener : listeners) {
                    const auto *player = sequence_owner(listener.id);
                    if (!player || player->actor() != listener.owner) { return std::nullopt; }
                }
                const auto &scene = *runtime.world();
                const auto &timer = *runtime.clock();
            """, """
                auto owner = HearingFeedOwner::bind(scene, timer, listeners, shared_budget);
                if (owner) {
                    auto feed = owner->feed();
                    if (install_hearing(std::make_unique<HearingStep>(scene, timer, std::move(*owner)))) {
                        return feed;
                    }
                }
            """, "return std::nullopt;")
            require_order(body(source, "class HearingStep"),
                          "world(scene), clock(timer), owner(std::move(batch))",
                          "bool tick() override { return owner.tick(world, clock); }",
                          "const World &world;", "const FixedStep &clock;", "HearingFeedOwner owner;")

        self.assert_controls(OPT_IN, check,
                             ("!sequences || ", ""),
                             ("runtime.dispatch != WorldRuntime::DispatchState::Ready", "runtime.clock()->completed() != 0"),
                             ("listeners.size() > Hearing::max_listeners", "false"),
                             ("sequence_owner(listener.id)", "sequence_owner(listener.owner.slot)"),
                             ("player->actor() != listener.owner", "false"),
                             ("HearingFeedOwner::bind(scene, timer, listeners, shared_budget)", "HearingFeedOwner::bind(scene, timer, {}, shared_budget)"),
                             ("if (install_hearing(std::make_unique<HearingStep>(scene, timer, std::move(*owner))))", "if (true)"),
                             ("HearingFeedOwner owner;", "HearingFeedOwner &owner;"))

    def test_sequence_batch_owns_one_step_and_hearing_failure_precedes_traversal(self):
        def check(source):
            require_order(body(source, "Standalone::sequence_owner("), """
                if (!sequences) { return nullptr; }
                const auto it = sequences->owners.find(id);
                return it == sequences->owners.end() ? nullptr : it->second.get();
            """)
            self.assertEqual(body(source, "Standalone::install_hearing("), compact("""
                if (!step || !sequences || sequences->hearing) { return false; }
                sequences->hearing = std::move(step);
                return true;
            """))
            batch = body(source, "struct Standalone::Sequences")
            require_order(batch, "std::unique_ptr<BehaviorBatch> hearing;",
                          "std::map<StableId, std::unique_ptr<BehaviorSequence>> owners;")
            require_order(body(batch, "~Sequences() override"), "observer = nullptr;", "(void)entry.second->cancel();")
            self.assertEqual(body(batch, "bool tick() override"), compact("""
                if (hearing && !hearing->tick()) { return false; }
                for (auto &entry : owners) {
                    auto &owner = *entry.second;
                    if (owner.status() == SequenceStatus::Succeeded || owner.status() == SequenceStatus::Cancelled) {
                        continue;
                    }
                    if (owner.tick() == SequenceStatus::Rejected) { return false; }
                }
                return true;
            """))

        self.assert_controls(SEQUENCE, check,
                             ("sequences->owners.find(id);\n\treturn it == sequences->owners.end() ? nullptr : it->second.get();",
                              "sequences->owners.begin();\n\treturn it == sequences->owners.end() ? nullptr : it->second.get();"),
                             ("!step || !sequences || sequences->hearing", "!step || !sequences"),
                             ("sequences->hearing = std::move(step);", "step.reset();"),
                             ("std::unique_ptr<BehaviorBatch> hearing;", "BehaviorBatch *hearing;"),
                             ("observer = nullptr;", ""),
                             ("if (hearing && !hearing->tick()) {\n\t\t\treturn false;",
                              "if (hearing && !hearing->tick()) {\n\t\t\treturn true;"),
                             ("if (hearing && !hearing->tick()) {\n\t\t\treturn false;\n\t\t}\n\t\tfor (auto &entry : owners) {",
                              "for (auto &entry : owners) { if (hearing && !hearing->tick()) { return false; }"))

    def test_runtime_marks_first_advance_and_unwinds_batch_before_providers(self):
        def check_runtime(source):
            require_order(body(source, "WorldRuntime::advance_impl("), """
                dispatch = DispatchState::Started;
                if (!timer->advance(elapsed)) { return false; }
            """, "while (const auto tick = timer->begin_tick())",
                          "graph->run(*scene, *pool)", "store->prune_stale();",
                          "if (!physics->commit(*scene, tick) || dispatch == DispatchState::StopRequested)",
                          "if (!behavior->tick() || dispatch == DispatchState::StopRequested) { services.stop(); return false; }",
                          "if (!timer->complete_tick(tick))")
            require_order(source, '{"world",{"schema"}', "scene.reset();", '{"clock",{"graph"}', "timer.reset();",
                          '{"scheduler",{"clock"}', "pool.reset(); physics.reset(); behavior.reset();")
            require_order(body(source, "WorldRuntime::stop()"), "services.stop();")

        self.assert_controls(RUNTIME, check_runtime,
                             ("dispatch = DispatchState::Started;\n\tif (!timer->advance(elapsed))",
                              "if (!timer->advance(elapsed))"),
                             ("!physics->commit(*scene, tick)", "false"),
                             ("!behavior->tick() || dispatch == DispatchState::StopRequested", "false"),
                             ("behavior.reset();", ""),
                             ('{ "scheduler", { "clock" }', '{ "scheduler", { "schema" }'))

        def check_lifecycle(source):
            require_order(body(source, "Lifecycle::stop()"), "else if (current == State::Running) { unwind(false); }")
            require_order(body(source, "Lifecycle::unwind("),
                          "while (completed != 0) {", "const std::size_t index = order[--completed];",
                          "services[index].shutdown();")

        self.assert_controls("lifecycle.cpp", check_lifecycle,
                             ("order[--completed]", "order[completed--]"),
                             ("services[index].shutdown();", ""))

    def test_concrete_hearing_headers_and_calls_stay_in_opt_in_closure(self):
        def closure(entry, source):
            pending = [WORLD / entry]
            seen = set()
            while pending:
                path = pending.pop()
                if path in seen:
                    continue
                seen.add(path)
                content = source if path == WORLD / entry else compact(path.read_text(encoding="utf-8"))
                for include in re.findall(r'#include"([^"]+)"', content):
                    child = next((candidate for candidate in (path.parent / include, ENGINE / include)
                                  if candidate.is_file()), None)
                    self.assertIsNotNone(child, include)
                    pending.append(child)
            return seen

        concrete = {WORLD / "hearing.h", WORLD / "hearing_feed.h"}

        def check_sequence(source):
            self.assertFalse(concrete.intersection(closure(SEQUENCE, source)))
            for symbol in ("HearingFeedOwner", "Hearing::bind(", "HearingFeed::stage(", "HearingFeed::completed("):
                self.assertNotIn(symbol, source)

        def check_opt_in(source):
            self.assertEqual(re.findall(r'#include"([^"]+)"', source),
                             ["standalone.h", "behavior_sequence.h", "hearing_feed.h"])
            self.assertTrue(concrete.issubset(closure(OPT_IN, source)))

        def check_header(source):
            self.assertFalse(concrete.intersection(closure("standalone.h", source)))
            require_order(source, "class HearingFeed;", "struct HearingListener;",
                          "std::optional<HearingFeed> attach_hearing(std::span<const HearingListener> listeners, "
                          "std::size_t shared_budget);",
                          "bool install_hearing(std::unique_ptr<BehaviorBatch> step);")

        self.assert_controls(SEQUENCE, check_sequence,
                             ('#include "standalone_sequence.h"', '#include "standalone_sequence.h"\n#include "hearing_feed.h"'),
                             ("if (hearing && !hearing->tick())", "if (hearing && !Hearing::bind())"))
        self.assert_controls(OPT_IN, check_opt_in,
                             ('#include "hearing_feed.h"', '#include "hearing.h"'))
        self.assert_controls("standalone.h", check_header,
                             ('#include "world_runtime.h"', '#include "world_runtime.h"\n#include "hearing_feed.h"'))


if __name__ == "__main__":
    unittest.main()
