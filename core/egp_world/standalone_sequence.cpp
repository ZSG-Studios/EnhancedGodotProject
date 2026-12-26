#include "standalone_sequence.h"

#include <map>
#include <memory>
#include <utility>

namespace egp {

struct Standalone::Sequences final : BehaviorBatch {
	explicit Sequences(Sequences *&view) : observer(view) {}

	~Sequences() override {
		observer = nullptr;
		for (auto &entry : owners) {
			// Terminal invocations ignore cancellation. The clock is still live.
			(void)entry.second->cancel();
		}
	}

	bool tick() override {
		for (auto &entry : owners) {
			auto &owner = *entry.second;
			if (owner.status() == SequenceStatus::Succeeded || owner.status() == SequenceStatus::Cancelled) {
				continue;
			}
			if (owner.tick() == SequenceStatus::Rejected) {
				return false;
			}
		}
		return true;
	}

	Sequences *&observer;
	std::map<StableId, std::unique_ptr<BehaviorSequence>> owners;
};

bool Standalone::attach_sequences(const std::vector<SequenceLimit> &limits) {
	const auto *data = cooked_scene();
	const auto *live = runtime.world();
	const auto *clock = runtime.clock();
	if (!data || !live || !clock || limits.empty() || limits.size() > data->nodes.size()) {
		return false;
	}

	std::map<StableId, const documents::CookedNode *> players_by_id;
	for (const auto &node : data->nodes) {
		if (node.binding.role == documents::SceneNodeRole::behavior_player &&
				!players_by_id.emplace(node.id, &node).second) {
			return false;
		}
	}
	if (players_by_id.size() != limits.size()) {
		return false;
	}

	auto batch = std::make_unique<Sequences>(sequences);
	for (const auto &limit : limits) {
		const auto it = players_by_id.find(limit.actor);
		if (it == players_by_id.end()) {
			return false;
		}
		std::optional<Handle> target;
		if (limit.target) {
			target = live->find(*limit.target);
		}
		auto owner = BehaviorSequence::bind(*live, *clock, *cooked, live->find(limit.actor),
				it->second->binding.key, limit.budget, target);
		if (!owner) {
			return false;
		}
		batch->owners.emplace(limit.actor, std::move(owner));
		players_by_id.erase(it);
	}

	auto *view = batch.get();
	if (!runtime.attach_behavior(std::move(batch))) {
		return false;
	}
	sequences = view;
	return true;
}

bool Standalone::start_cooked_with_sequences(const documents::CookedScene &product,
		RuntimeConfig config, std::vector<SequenceLimit> limits) {
	if (!start_cooked(product, std::move(config))) {
		return false;
	}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		if (attach_sequences(limits)) {
			return true;
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// Unwind the candidate batch before releasing the clock and World.
		stop();
		return false;
	}
#endif
	stop();
	return false;
}

bool Standalone::cancel_sequence(StableId id) {
	if (!running() || !sequences) {
		return false;
	}
	const auto it = sequences->owners.find(id);
	return it != sequences->owners.end() && it->second->cancel();
}

std::optional<SequenceObservation> Standalone::sequence(StableId id) const {
	if (!running() || !sequences) {
		return {};
	}
	const auto it = sequences->owners.find(id);
	if (it == sequences->owners.end()) {
		return {};
	}
	const auto &owner = *it->second;
	SequenceObservation result{ owner.actor(), owner.status(), owner.last_tick(), {} };
	result.trace.reserve(owner.trace().size());
	for (const auto &event : owner.trace()) {
		result.trace.push_back({ event.tick, event.event, std::string(event.task), event.depth });
	}
	return result;
}

} // namespace egp
