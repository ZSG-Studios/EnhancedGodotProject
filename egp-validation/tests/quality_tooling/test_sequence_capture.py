"""Source controls for the opt-in, owned sequence capture bundle."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class SequenceCaptureTests(unittest.TestCase):
    def reject_edits(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            before, after = compact(before), compact(after)
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def read(self, name):
        return compact((WORLD / name).read_text(encoding="utf-8"))

    def capture_body(self):
        return body(self.read("sequence_capture.cpp"), "Standalone::capture_sequences() const")

    def test_only_a_complete_unpaused_tick_can_be_captured(self):
        def verify(source):
            require_order(
                source,
                "const auto *data = cooked_scene(); const auto *inputs = sequence_inputs(); "
                "const auto *clock = runtime.clock(); const auto *registry = runtime.registry();",
                "if (!data || !inputs || inputs->bindings.empty() || !inputs->max_ticks_per_batch || "
                "!registry || !registry->frozen() || !clock || !clock->valid() || clock->paused() || "
                "!clock->completed() || clock->begun() != clock->completed() || "
                "clock->scheduled() != clock->completed() || clock->remainder()) { return std::nullopt; }",
                "auto checkpoint = capture_runtime_checkpoint(runtime);",
                "if (!checkpoint || checkpoint->tick != clock->completed() ||",
            )
            self.assertEqual(source.count("capture_runtime_checkpoint("), 1)
            for forbidden in ("cancel(", "advance(", "begin_tick(", "complete_tick(", "stop("):
                self.assertNotIn(forbidden, source)

        self.reject_edits(
            self.capture_body(), verify,
            ("!inputs || inputs->bindings.empty() ||", "!inputs ||"),
            ("!inputs->max_ticks_per_batch ||", ""),
            ("!registry->frozen() ||", ""),
            ("!clock->valid() ||", ""),
            ("clock->paused() ||", ""),
            ("!clock->completed() ||", ""),
            ("clock->begun() != clock->completed() ||", ""),
            ("clock->scheduled() != clock->completed() ||", ""),
            ("|| clock->remainder()", ""),
            ("checkpoint->tick != clock->completed() ||", ""),
            (
                "auto checkpoint = capture_runtime_checkpoint(runtime);",
                "runtime.stop(); auto checkpoint = capture_runtime_checkpoint(runtime);",
            ),
        )

    def test_all_cooked_players_are_captured_once_by_full_key_and_id(self):
        def verify(source):
            require_order(
                source,
                "std::map<StableId, const documents::Key *> keys;",
                "for (const auto &node : data->nodes) { "
                "if (node.binding.role == documents::SceneNodeRole::behavior_player && "
                "!keys.emplace(node.id, &node.binding.key).second) { return std::nullopt; } }",
                "if (keys.size() != inputs->bindings.size()) { return std::nullopt; }",
                "using Image = BehaviorSequenceState::Image; "
                "const auto structure = std::make_shared<const Image>(Image{ checkpoint->records, checkpoint->retired_ids, checkpoint->generator }); "
                "SequenceCapture result(*cooked); result.continuations.reserve(keys.size()); "
                "for (const auto &[actor, target] : inputs->bindings) { "
                "const auto key = keys.find(actor); const auto *owner = sequence_owner(actor); "
                "if (key == keys.end() || !owner || owner->actor() != world()->find(actor)) { return std::nullopt; }",
                "auto state = BehaviorSequenceState::capture_bound(*owner, *world(), *clock, structure); "
                "if (!state || state->tick() != checkpoint->tick) { return std::nullopt; }",
                "result.continuations.push_back({ actor, *key->second, std::move(*state), target }); keys.erase(key); }",
                "std::sort(result.continuations.begin(), result.continuations.end(), "
                "[](const auto &a, const auto &b) { return a.actor < b.actor; });",
                "return result;",
            )
            self.assertEqual(source.count("returnresult;"), 1)
            self.assertEqual(source.count("std::make_shared<constImage>("), 1)
            self.assertEqual(source.count("capture_runtime_checkpoint("), 1)
            self.assertEqual(source.count("BehaviorSequenceState::capture_bound("), 1)
            self.assertNotIn("BehaviorSequenceState::capture(", source)
            self.assertNotIn("->generator()", source)

        self.reject_edits(
            self.capture_body(), verify,
            ("if (keys.size() != inputs->bindings.size())", "if (keys.size() < inputs->bindings.size())"),
            ("|| owner->actor() != world()->find(actor)", ""),
            ("if (!state || state->tick() != checkpoint->tick) { return std::nullopt; }",
             "if (!state || state->tick() != checkpoint->tick) { continue; }"),
            ("std::move(*state), target", "std::move(*state), std::nullopt"),
            ("keys.erase(key);", ""),
            ("a.actor < b.actor", "a.actor > b.actor"),
            ("SequenceCapture result(*cooked);", "SequenceCapture result(*cooked); return result;"),
            ("checkpoint->records, checkpoint->retired_ids", "std::move(checkpoint->records), checkpoint->retired_ids"),
            ("checkpoint->retired_ids, checkpoint->generator", "checkpoint->retired_ids"),
            ("checkpoint->generator", "world()->generator()"),
            ("capture_bound(*owner, *world(), *clock, structure)", "capture(*owner)"),
            ("capture_bound(*owner, *world(), *clock, structure)",
             "capture_bound(*owner, *world(), *clock, std::make_shared<const Image>(*structure))"),
            ("keys.erase(key);", "keys.erase(key); auto copy = capture_runtime_checkpoint(runtime);"),
            ("keys.erase(key);", "keys.erase(key); auto identity = world()->generator();"),
            ("keys.erase(key);", "keys.erase(key); auto copy = std::make_shared<const Image>(*structure);"),
            ("keys.erase(key);", "keys.erase(key); auto copy = BehaviorSequenceState::capture(*owner);"),
        )

    def test_shared_state_is_bound_to_live_providers_and_owns_only_structure(self):
        def eligible(source):
            self.assertEqual(source, compact("""
                return player.state == SequenceStatus::Running && player.clock.begun() == player.last &&
                       player.clock.completed() == player.last && player.world.alive(player.owner) &&
                       (!player.target || player.world.alive(*player.target));
            """))

        def bound(source):
            self.assertEqual(source, compact("""
                if (!structure || &player.world != &world || &player.clock != &clock || !eligible(player)) {
                    return std::nullopt;
                }
                return BehaviorSequenceState(player, structure);
            """))

        def owned(source):
            self.assertEqual(body(source, "struct Image"), compact("""
                Snapshot records;
                std::vector<StableId> retired;
                std::optional<terrain::GeneratorIdentity> generator;
            """))
            require_order(source, "std::shared_ptr<const Saved> saved;")

        state = self.read("behavior_sequence_state.cpp")
        self.reject_edits(
            body(state, "BehaviorSequenceState::eligible("), eligible,
            ("player.state == SequenceStatus::Running &&", ""),
            ("player.clock.begun() == player.last &&", ""),
            ("player.clock.completed() == player.last &&", ""),
            ("player.world.alive(player.owner) &&", ""),
            ("(!player.target || player.world.alive(*player.target))", "true"),
        )
        self.reject_edits(
            body(state, "BehaviorSequenceState::capture_bound("), bound,
            ("!structure ||", ""),
            ("&player.world != &world", "player.world.epoch() != world.epoch()"),
            ("&player.clock != &clock", "player.clock.completed() != clock.completed()"),
            ("|| !eligible(player)", ""),
            ("BehaviorSequenceState(player, structure)", "BehaviorSequenceState(player, std::make_shared<const Image>(*structure))"),
        )
        self.reject_edits(
            self.read("behavior_sequence_state.h"), owned,
            ("Snapshot records;", "const Snapshot &records;"),
            ("std::vector<StableId> retired;", "std::span<const StableId> retired;"),
            ("std::optional<terrain::GeneratorIdentity> generator;", ""),
            ("Snapshot records;", "Snapshot records; std::shared_ptr<const WorldCheckpoint> payload;"),
            ("std::shared_ptr<const Saved> saved;", "std::weak_ptr<const Saved> saved;"),
        )

        def saved(source):
            self.assertEqual(body(source, "struct BehaviorSequenceState::Saved"), compact("""
                documents::CookedScene product;
                std::vector<SequenceTrace> events;
                std::shared_ptr<const Image> structure;
                std::uint64_t epoch;
                StableId actor;
                std::optional<StableId> target;
                FixedStep::Count duration;
                FixedStep::Count tick;
                std::size_t budget;
            """))
            require_order(source,
                          "saved(std::make_shared<const Saved>(Saved{ player.retained, player.events, std::move(structure),",
                          "return saved ? saved->structure : nullptr;")

        self.reject_edits(
            state, saved,
            ("std::shared_ptr<const Image> structure;", "std::weak_ptr<const Image> structure;"),
            ("std::shared_ptr<const Image> structure;", "const std::shared_ptr<const Image> &structure;"),
            ("std::move(structure),", "nullptr,"),
        )

    def test_registry_policy_and_world_checkpoint_are_complete(self):
        def verify(source):
            require_order(
                source, "const auto *tags = runtime.tag_state();",
                "checkpoint->tags.has_value() != inputs->policy.has_value() || "
                "(tags != nullptr) != inputs->policy.has_value() || "
                "(tags && tags->store().capacity() != inputs->policy->capacity)",
                "const auto schema = registry->view(); result.types.assign(schema.begin(), schema.end());",
                "result.snapshot = std::move(*checkpoint); result.tags = inputs->policy; "
                "result.step = clock->duration(); result.limit = inputs->max_ticks_per_batch; return result;",
            )

        self.reject_edits(
            self.capture_body(), verify,
            ("checkpoint->tags.has_value() != inputs->policy.has_value() ||", ""),
            ("(tags != nullptr) != inputs->policy.has_value() ||", ""),
            ("tags->store().capacity() != inputs->policy->capacity", "false"),
            ("schema.begin(), schema.end()", "schema.begin() + 2, schema.end()"),
            ("result.snapshot = std::move(*checkpoint);", ""),
            ("result.tags = inputs->policy;", "result.tags.reset();"),
            ("result.step = clock->duration();", "result.step = 1;"),
            ("result.limit = inputs->max_ticks_per_batch;", "result.limit = 1;"),
        )

    def test_capture_owns_the_value_and_copies_launch_inputs(self):
        def owned(source):
            require_order(
                body(source, "class SequenceCapture"),
                "const documents::CookedScene &product() const { return scene; }",
                "const WorldCheckpoint &checkpoint() const { return snapshot; }",
                "const std::vector<SequenceContinuation> &rows() const { return continuations; }",
                "const std::vector<TypeDescriptor> &schema() const { return types; }",
                "const std::optional<TagPolicy> &policy() const { return tags; }",
                "private:", "explicit SequenceCapture(const documents::CookedScene &product) : scene(product) {}",
                "documents::CookedScene scene; WorldCheckpoint snapshot; std::vector<SequenceContinuation> continuations; "
                "std::vector<TypeDescriptor> types; std::optional<TagPolicy> tags;",
            )

        self.reject_edits(
            self.read("sequence_capture.h"), owned,
            ("documents::CookedScene scene;", "const documents::CookedScene &scene;"),
            ("WorldCheckpoint snapshot;", "const WorldCheckpoint &snapshot;"),
            ("std::vector<SequenceContinuation> continuations;", "std::span<const SequenceContinuation> continuations;"),
            ("std::optional<TagPolicy> tags;", "const std::optional<TagPolicy> &tags;"),
        )

        def lifetime(source):
            require_order(body(source, "~Sequences() override"), "observer = nullptr;", "(void)entry.second->cancel();")
            require_order(body(source, "Standalone::sequence_inputs() const"),
                          "return sequences ? &sequences->inputs : nullptr;")
            require_order(body(source, "Standalone::attach_sequences("),
                          "batch->inputs.max_ticks_per_batch = launch.max_ticks_per_batch;",
                          "batch->inputs.policy = std::move(launch.policy);",
                          "batch->inputs.bindings.emplace_back(limit.actor, limit.target);",
                          "if (!runtime.attach_behavior(std::move(batch))) { return false; }", "sequences = view;")
            for entry, binding in (("start_cooked_with_sequences", "nullptr"),
                                   ("start_cooked_with_sequences_bound", "&destination")):
                self.assertEqual(body(source, f"Standalone::{entry}("), compact(
                    f"return start_sequences(product, std::move(config), players_requested, {binding});"
                ))
            require_order(body(source, "Standalone::start_sequences("),
                          "SequenceLimits limits{ players_requested, config.max_ticks_per_batch, std::nullopt };",
                          "if (config.tags) { limits.policy = config.tags->policy; }",
                          "if (!start_cooked(product, std::move(config), {}, destination)) { return false; }",
                          "if (attach_sequences(limits)) { return true; }",
                          "stop(); return false; }", "stop(); return false;")

        self.reject_edits(
            self.read("standalone_sequence.cpp"), lifetime,
            ("observer = nullptr;", ""),
            ("batch->inputs.bindings.emplace_back(limit.actor, limit.target);", ""),
            ("limits.policy = config.tags->policy;", ""),
            ("players_requested, &destination);", "players_requested, nullptr);"),
            ("start_cooked(product, std::move(config), {}, destination)", "start_cooked(product, std::move(config))"),
            ("sequences = view;", ""),
        )

    def test_metadata_providers_remain_free_of_capture_dependencies(self):
        def verify(source):
            for dependency in ("sequence_capture.h", "restored_sequence.h", "behavior_sequence_state.h",
                               "checkpoint.h", "capture_runtime_checkpoint(", "BehaviorSequenceState::capture("):
                self.assertNotIn(dependency, source)

        for filename, include in (
            ("standalone.h", '#include "world_runtime.h"'),
            ("standalone.cpp", '#include "standalone.h"'),
            ("standalone_sequence.cpp", '#include "standalone_sequence.h"'),
        ):
            with self.subTest(filename=filename):
                self.reject_edits(
                    self.read(filename), verify,
                    (include, include + '\n#include "sequence_capture.h"'),
                )
        require_order(self.read("standalone.h"), "class SequenceCapture;",
                      "std::optional<SequenceCapture> capture_sequences() const;")
