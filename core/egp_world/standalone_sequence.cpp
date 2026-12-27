#include "standalone_sequence.h"

#include <map>
#include <memory>
#include <utility>

namespace egp {

struct Standalone::SequenceLimits {
	const std::vector<SequenceLimit> &players;
	FixedStep::Count max_ticks_per_batch;
	std::optional<TagPolicy> policy;
};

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
		if (hearing && !hearing->tick()) {
			return false;
		}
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
	SequenceInputs inputs{};
	std::unique_ptr<BehaviorBatch> hearing;
	std::map<StableId, std::unique_ptr<BehaviorSequence>> owners;
};

bool Standalone::install_hearing(std::unique_ptr<BehaviorBatch> step) {
	if (!step || !sequences || sequences->hearing) {
		return false;
	}
	sequences->hearing = std::move(step);
	return true;
}

const Standalone::SequenceInputs *Standalone::sequence_inputs() const {
	return sequences ? &sequences->inputs : nullptr;
}

const BehaviorSequence *Standalone::sequence_owner(StableId id) const {
	if (!sequences) {
		return nullptr;
	}
	const auto it = sequences->owners.find(id);
	return it == sequences->owners.end() ? nullptr : it->second.get();
}

bool Standalone::attach_sequences(SequenceLimits &launch) {
	const auto &limits = launch.players;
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
	batch->inputs.max_ticks_per_batch = launch.max_ticks_per_batch;
	batch->inputs.policy = std::move(launch.policy);
	batch->inputs.bindings.reserve(limits.size());
	for (const auto &limit : limits) {
		const auto it = players_by_id.find(limit.actor);
		if (it == players_by_id.end()) {
			return false;
		}
		batch->inputs.bindings.emplace_back(limit.actor, limit.target);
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
		RuntimeConfig config, std::vector<SequenceLimit> players_requested) {
	return start_sequences(product, std::move(config), players_requested, nullptr);
}

bool Standalone::start_cooked_with_sequences_bound(terrain::GeneratorBinding destination,
		const documents::CookedScene &product, RuntimeConfig config, std::vector<SequenceLimit> players_requested) {
	return start_sequences(product, std::move(config), players_requested, &destination);
}

bool Standalone::start_sequences(const documents::CookedScene &product, RuntimeConfig config,
		const std::vector<SequenceLimit> &players_requested, const terrain::GeneratorBinding *destination) {
	SequenceLimits limits{ players_requested, config.max_ticks_per_batch, std::nullopt };
	if (config.tags) {
		limits.policy = config.tags->policy;
	}
	if (!start_cooked(product, std::move(config), {}, destination)) {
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
