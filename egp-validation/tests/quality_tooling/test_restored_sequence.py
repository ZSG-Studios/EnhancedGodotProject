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
            restore = body(source, "bool restore(")
            self.assertEqual(source.count("BehaviorSequenceState::Validation"), 1)
            require_order(restore, """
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
                BehaviorSequenceState::Validation validation(world);
                for (const auto &[id, row] : ordered) {
                    std::optional<Handle> target;
                    if (row->target) { target = world.find(*row->target); }
                    auto player = row->state.resume_checked(validation, clock, product, world.find(id), row->key, target);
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
                             ("row->state.resume_checked", "BehaviorSequence::bind"),
                             ("player->status() != SequenceStatus::Running", "false"),
                             ("BehaviorSequenceState::Validation validation(world);",
                              "static BehaviorSequenceState::Validation validation(world);"),
                             ("BehaviorSequenceState::Validation validation(world);\n\t\tfor (const auto &[id, row] : ordered) {",
                              "for (const auto &[id, row] : ordered) {\n\t\t\tBehaviorSequenceState::Validation validation(world);"),
                             ("resume_checked(validation, clock, product,", "resume(world, clock, product,"),
                             ("resume_checked(validation, clock, product,", "resume_checked(other_validation, clock, product,"),
                             ("if (!player || player->status() != SequenceStatus::Running) {\n\t\t\t\treturn false;",
                              "if (!player || player->status() != SequenceStatus::Running) {\n\t\t\t\tcontinue;"))

    def test_validation_type_is_private_noncopyable_and_not_saved(self):
        def check(source):
            public, separator, private = body(source, "class BehaviorSequenceState").partition("private:")
            self.assertEqual(separator, "private:")
            self.assertNotIn("Validation", public)
            self.assertEqual(body(private, "struct Validation"), compact("""
                explicit Validation(const World &source) : world(source) {}
                Validation(const Validation &) = delete;
                Validation &operator=(const Validation &) = delete;
                bool matches(const std::shared_ptr<const Image> &candidate);

                const World &world;
                std::optional<Image> actual;
                std::set<std::shared_ptr<const Image>, std::owner_less<>> checked;
            """))
            self.assertTrue(private.endswith(compact("""
                std::unique_ptr<BehaviorSequence> resume_checked(Validation &validation, const FixedStep &clock,
                    const documents::CookedScene &product, Handle actor, const documents::Key &key,
                    std::optional<Handle> target) const;
                std::shared_ptr<const Saved> saved;
            """)))

        self.assert_controls(
            "behavior_sequence_state.h", check,
            ("private:", "public:"),
            ("Validation(const Validation &) = delete;", "Validation(const Validation &) = default;"),
            ("std::optional<Image> actual;", "static std::optional<Image> actual;"),
            ("std::owner_less<>", "std::less<>"),
            ("resume_checked(Validation &validation", "resume_checked(Validation validation"),
            ("std::shared_ptr<const Saved> saved;", "std::optional<Validation> cached; std::shared_ptr<const Saved> saved;"),
        )

    def test_only_exact_structural_matches_are_cached_and_each_row_rechecks_identity(self):
        def check(source):
            self.assertEqual(body(source, "BehaviorSequenceState::Validation::matches("), compact("""
                if (!candidate) { return false; }
                if (checked.contains(candidate)) { return true; }
                if (!actual) { actual.emplace(Image{ world.snapshot(), world.retired_ids(), world.generator() }); }
                if (actual->records != candidate->records || actual->retired != candidate->retired ||
                        actual->generator != candidate->generator) { return false; }
                checked.insert(candidate);
                return true;
            """))
            self.assertEqual(body(source, "BehaviorSequenceState::resume("), compact("""
                Validation validation(world);
                return resume_checked(validation, clock, product, actor, key, target);
            """))
            require_order(body(source, "BehaviorSequenceState::resume_checked("), """
                const World &world = validation.world;
                if (!saved || !product.get() || !clock.valid() || clock.duration() != saved->duration ||
                    clock.completed() != saved->tick || clock.begun() != saved->tick ||
                    clock.scheduled() != saved->tick || clock.remainder() || clock.paused()) {
                    return nullptr;
                }
                const auto &history = world.events();
                if (world.epoch() <= saved->epoch || history.empty() || history.back().kind != EventKind::Restored ||
                    !world.alive(actor) || world.id(actor) != saved->actor || target.has_value() != saved->target.has_value() ||
                    (target && (!world.alive(*target) || world.id(*target) != *saved->target)) ||
                    !validation.matches(image())) { return nullptr; }
                const auto &data = *saved->product.get();
                if (!same_product(data, *product.get())) { return nullptr; }
            """)
            self.assertNotIn("Validation", body(source, "struct BehaviorSequenceState::Saved"))

        self.assert_controls(
            "behavior_sequence_state.cpp", check,
            ("checked.contains(candidate)", "!checked.empty()"),
            ("if (!actual) {", "if (true) {"),
            (" || actual->retired != candidate->retired", ""),
            ("world.retired_ids(), world.generator()", "world.retired_ids()"),
            ("actual->generator != candidate->generator", "false"),
            ("actual->records != candidate->records || ", ""),
            ("checked.insert(candidate);", ""),
            ("if (!actual) {", "checked.insert(candidate); if (!actual) {"),
            ("!validation.matches(image())", "false"),
            ("world.id(actor) != saved->actor", "false"),
            ("if (!same_product(data, *product.get())) {", "if (false) {"),
        )

    def test_capture_shares_only_structural_image_with_the_attachment_rows(self):
        def check(source):
            capture = body(source, "Standalone::capture_sequences() const")
            self.assertEqual(capture.count("std::make_shared<constImage>"), 1)
            require_order(capture, """
                using Image = BehaviorSequenceState::Image;
                const auto structure = std::make_shared<const Image>(Image{ checkpoint->records, checkpoint->retired_ids, checkpoint->generator });
                SequenceCapture result(*cooked);
                result.continuations.reserve(keys.size());
                for (const auto &[actor, target] : inputs->bindings) {
                    const auto key = keys.find(actor);
                    const auto *owner = sequence_owner(actor);
                    if (key == keys.end() || !owner || owner->actor() != world()->find(actor)) {
                        return std::nullopt;
                    }
                    auto state = BehaviorSequenceState::capture_bound(*owner, *world(), *clock, structure);
                    if (!state || state->tick() != checkpoint->tick) { return std::nullopt; }
                    result.continuations.push_back({ actor, *key->second, std::move(*state), target });
                    keys.erase(key);
                }
            """, "result.snapshot = std::move(*checkpoint);")

        self.assert_controls(
            "sequence_capture.cpp", check,
            ("const auto structure = std::make_shared<const Image>",
             "static const auto structure = std::make_shared<const Image>"),
            ("Image{ checkpoint->records, checkpoint->retired_ids, checkpoint->generator }", "Image{ checkpoint->records, {}, checkpoint->generator }"),
            ("checkpoint->retired_ids, checkpoint->generator", "checkpoint->retired_ids"),
            ("BehaviorSequenceState::capture_bound(*owner, *world(), *clock, structure)",
             "BehaviorSequenceState::capture(*owner)"),
            ("state->tick() != checkpoint->tick", "false"),
            ("result.snapshot = std::move(*checkpoint);", ""),
        )

    def test_optional_facade_transfers_abstract_child_without_default_hearing_dependencies(self):
        def check_isolation(source):
            self.assertNotRegex(source, r'#include[<"][^">]*hearing[^">]*[">]')
            for concrete in ("HearingFeedOwner", "RestoredHearingStep", "Hearing::bind"):
                self.assertNotIn(concrete, source)

        def check_header(source):
            check_isolation(source)
            require_order(source, "#include <cstddef>", "#include <span>",
                          "struct HearingListener;", "struct RestoredHearing;")
            public, separator, private = body(source, "class RestoredSequence").partition("private:")
            self.assertEqual(separator, "private:")
            require_order(public, """
                [[nodiscard]] static std::optional<RestoredSequence> attach(RestoredRuntime &runtime,
                    const documents::CookedScene &product, const std::vector<SequenceContinuation> &rows);
                [[nodiscard]] static std::optional<RestoredHearing> attach_with_hearing(RestoredRuntime &runtime,
                    const documents::CookedScene &product, const std::vector<SequenceContinuation> &rows,
                    std::span<const HearingListener> listeners, std::size_t shared_budget);
            """)
            self.assertNotIn("attach_impl(", public)
            require_order(private, """
                [[nodiscard]] static std::optional<RestoredSequence> attach_impl(RestoredRuntime &runtime,
                    const documents::CookedScene &product, const std::vector<SequenceContinuation> &rows,
                    std::unique_ptr<BehaviorBatch> child);
            """)

        def check_default(source):
            check_isolation(source)
            self.assertEqual(body(source, "RestoredSequence::attach("),
                             compact("return attach_impl(runtime, product, rows, nullptr);"))
            require_order(source, """
                std::optional<RestoredSequence> RestoredSequence::attach_impl(RestoredRuntime &runtime,
                    const documents::CookedScene &product, const std::vector<SequenceContinuation> &rows,
                    std::unique_ptr<BehaviorBatch> child)
            """)

        def check_opt_in(source):
            require_order(body(source, "RestoredSequence::attach_with_hearing("),
                          "auto feed = owner->feed();",
                          "auto step = std::make_unique<RestoredHearingStep>(world, clock, std::move(*owner));",
                          "auto sequences = attach_impl(runtime, product, rows, std::move(step));",
                          "if (sequences) { return RestoredHearing{ std::move(*sequences), std::move(feed) }; }")

        self.assert_controls(
            "restored_sequence.h", check_header,
            ('#include "runtime_restore.h"', '#include "runtime_restore.h"\n#include "restored_hearing.h"'),
            ("struct HearingListener;", ""),
            ("std::span<const HearingListener> listeners", "std::span<HearingListener> listeners"),
            ("private:", "public:"),
            ("std::unique_ptr<BehaviorBatch> child", "BehaviorBatch *child"),
        )
        self.assert_controls(
            OWNER, check_default,
            ('#include "restored_sequence.h"', '#include "restored_sequence.h"\n#include "hearing_feed.h"'),
            ("return attach_impl(runtime, product, rows, nullptr);",
             "return attach_impl(runtime, product, rows, HearingFeedOwner{});"),
            ("return attach_impl(runtime, product, rows, nullptr);", "return std::nullopt;"),
            ("std::unique_ptr<BehaviorBatch> child", "std::shared_ptr<BehaviorBatch> child"),
        )
        self.assert_controls(
            "restored_hearing.cpp", check_opt_in,
            ("attach_impl(runtime, product, rows, std::move(step))", "attach(runtime, product, rows)"),
            ("attach_impl(runtime, product, rows, std::move(step))", "attach_impl(runtime, product, rows, nullptr)"),
            ("if (sequences) {", "if (true) {"),
        )

    def test_private_attach_transfers_all_or_closes_fresh_runtime(self):
        def check(source):
            self.assertEqual(body(source, "RestoredSequence::attach_impl("), compact("""
                if (!runtime.running() || runtime.behavior || runtime.dispatch != RestoredRuntime::DispatchState::Ready) {
                    return std::nullopt;
                }
                #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                try
                #endif
                {
                    auto batch = std::make_unique<Batch>();
                    if (batch->restore(*runtime.world(), runtime.clock(), product, rows)) {
                        batch->hearing = std::move(child);
                        RestoredSequence observer(batch->owners);
                        if (runtime.attach_behavior(std::move(batch))) {
                            return observer;
                        }
                    }
                }
                #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                catch (...) {}
                #endif
                child.reset();
                runtime.fail();
                return std::nullopt;
            """))

        self.assert_controls(OWNER, check,
                             (" || runtime.behavior", ""),
                             ("runtime.dispatch != RestoredRuntime::DispatchState::Ready", "false"),
                             ("return std::nullopt;\n\t}\n#if", "runtime.fail(); return std::nullopt;\n\t}\n#if"),
                             ("batch->restore(*runtime.world(), runtime.clock(), product, rows)", "true"),
                             ("if (runtime.attach_behavior(std::move(batch))) {", "if (true) {"),
                             ("batch->hearing = std::move(child);", ""),
                             ("if (batch->restore(*runtime.world(), runtime.clock(), product, rows)) {\n\t\t\t"
                              "batch->hearing = std::move(child);",
                              "batch->hearing = std::move(child);\n\t\t"
                              "if (batch->restore(*runtime.world(), runtime.clock(), product, rows)) {"),
                             ("child.reset();", ""),
                             ("child.reset();\n\truntime.fail();", "runtime.fail();\n\tchild.reset();"),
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
            batch = body(source, "struct RestoredSequence::Batch")
            self.assertEqual(batch.count("std::unique_ptr<BehaviorBatch>hearing;"), 1)
            self.assertEqual(body(batch, "bool tick() override"), compact("""
                if (hearing && !hearing->tick()) { return false; }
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
                             ("std::unique_ptr<BehaviorBatch> hearing;", "std::shared_ptr<BehaviorBatch> hearing;"),
                             ("if (hearing && !hearing->tick()) {\n\t\t\treturn false;\n\t\t}", ""),
                             ("if (hearing && !hearing->tick()) {\n\t\t\treturn false;",
                              "if (hearing && !hearing->tick()) {\n\t\t\treturn true;"),
                             ("if (hearing && !hearing->tick()) {\n\t\t\treturn false;\n\t\t}\n"
                              "\t\tfor (auto &entry : owners->players) {",
                              "for (auto &entry : owners->players) {\n\t\t\t"
                              "if (hearing && !hearing->tick()) { return false; }"),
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
