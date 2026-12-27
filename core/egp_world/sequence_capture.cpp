#include "sequence_capture.h"

#include <algorithm>
#include <map>
#include <memory>
#include <utility>

namespace egp {

std::optional<SequenceCapture> Standalone::capture_sequences() const {
	const auto *data = cooked_scene();
	const auto *inputs = sequence_inputs();
	const auto *clock = runtime.clock();
	const auto *registry = runtime.registry();
	if (!data || !inputs || inputs->bindings.empty() || !inputs->max_ticks_per_batch ||
			!registry || !registry->frozen() || !clock || !clock->valid() || clock->paused() ||
			!clock->completed() || clock->begun() != clock->completed() ||
			clock->scheduled() != clock->completed() || clock->remainder()) {
		return std::nullopt;
	}

	auto checkpoint = capture_runtime_checkpoint(runtime);
	const auto *tags = runtime.tag_state();
	if (!checkpoint || checkpoint->tick != clock->completed() ||
			checkpoint->tags.has_value() != inputs->policy.has_value() ||
			(tags != nullptr) != inputs->policy.has_value() ||
			(tags && tags->store().capacity() != inputs->policy->capacity)) {
		return std::nullopt;
	}

	// Bind by the full cooked key, independently of the caller's limit order.
	std::map<StableId, const documents::Key *> keys;
	for (const auto &node : data->nodes) {
		if (node.binding.role == documents::SceneNodeRole::behavior_player &&
				!keys.emplace(node.id, &node.binding.key).second) {
			return std::nullopt;
		}
	}
	if (keys.size() != inputs->bindings.size()) {
		return std::nullopt;
	}

	using Image = BehaviorSequenceState::Image;
	const auto structure = std::make_shared<const Image>(
			Image{ checkpoint->records, checkpoint->retired_ids, checkpoint->generator });
	SequenceCapture result(*cooked);
	result.continuations.reserve(keys.size());
	for (const auto &[actor, target] : inputs->bindings) {
		const auto key = keys.find(actor);
		const auto *owner = sequence_owner(actor);
		if (key == keys.end() || !owner || owner->actor() != world()->find(actor)) {
			return std::nullopt;
		}
		auto state = BehaviorSequenceState::capture_bound(*owner, *world(), *clock, structure);
		if (!state || state->tick() != checkpoint->tick) {
			return std::nullopt;
		}
		result.continuations.push_back({ actor, *key->second, std::move(*state), target });
		keys.erase(key);
	}
	std::sort(result.continuations.begin(), result.continuations.end(),
			[](const auto &a, const auto &b) { return a.actor < b.actor; });

	const auto schema = registry->view();
	result.types.assign(schema.begin(), schema.end());
	result.snapshot = std::move(*checkpoint);
	result.tags = inputs->policy;
	result.step = clock->duration();
	result.limit = inputs->max_ticks_per_batch;
	return result;
}

} // namespace egp
