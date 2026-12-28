#include "restored_sequence.h"

#include <map>
#include <string>
#include <utility>

namespace egp {

struct RestoredSequence::Owners {
	std::map<StableId, std::unique_ptr<BehaviorSequence>> players;

	~Owners() {
		for (auto &entry : players) {
			if (entry.second->status() == SequenceStatus::Running) {
				(void)entry.second->cancel();
			}
		}
	}
};

struct RestoredSequence::Batch final : BehaviorBatch {
	std::shared_ptr<Owners> owners = std::make_shared<Owners>();
	std::unique_ptr<BehaviorBatch> hearing;

	bool restore(const World &world, const FixedStep &clock, const documents::CookedScene &product,
			const std::vector<SequenceContinuation> &rows) {
		const auto *data = product.get();
		if (!data || rows.empty() || rows.size() > data->nodes.size()) {
			return false;
		}

		// Match the complete player set before rebuilding any continuation.
		std::map<StableId, const SequenceContinuation *> ordered;
		for (const auto &row : rows) {
			if (!ordered.emplace(row.actor, &row).second) {
				return false;
			}
		}
		std::size_t required = 0;
		for (const auto &node : data->nodes) {
			if (node.binding.role == documents::SceneNodeRole::behavior_player) {
				if (!ordered.contains(node.id)) {
					return false;
				}
				++required;
			}
		}
		if (required != rows.size()) {
			return false;
		}

		BehaviorSequenceState::Validation validation(world);
		for (const auto &[id, row] : ordered) {
			std::optional<Handle> target;
			if (row->target) {
				target = world.find(*row->target);
			}
			// resume checks the actual restore event, epoch, snapshot, retired
			// IDs, clock, graph, key, actor, target and reachable cursor.
			auto player = row->state.resume_checked(validation, clock, product,
					world.find(id), row->key, target);
			if (!player || player->status() != SequenceStatus::Running) {
				return false;
			}
			owners->players.emplace(id, std::move(player));
		}
		return true;
	}

	bool tick() override {
		if (hearing && !hearing->tick()) {
			return false;
		}
		for (auto &entry : owners->players) {
			auto &player = *entry.second;
			if (player.status() == SequenceStatus::Succeeded || player.status() == SequenceStatus::Cancelled) {
				continue;
			}
			if (player.tick() == SequenceStatus::Rejected) {
				return false;
			}
		}
		return true;
	}
};

std::optional<RestoredSequence> RestoredSequence::attach(RestoredRuntime &runtime,
		const documents::CookedScene &product, const std::vector<SequenceContinuation> &rows) {
	return attach_impl(runtime, product, rows, nullptr);
}

std::optional<RestoredSequence> RestoredSequence::attach_impl(RestoredRuntime &runtime,
		const documents::CookedScene &product, const std::vector<SequenceContinuation> &rows,
		std::unique_ptr<BehaviorBatch> child) {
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
	catch (...) {
		// Discard all private invocations before closing their providers.
	}
#endif
	// A failed restore may leave the child outside the private batch.
	child.reset();
	runtime.fail();
	return std::nullopt;
}

std::optional<SequenceObservation> RestoredSequence::sequence(StableId id) const {
	const auto owners = view.lock();
	if (!owners) {
		return std::nullopt;
	}
	const auto it = owners->players.find(id);
	if (it == owners->players.end()) {
		return std::nullopt;
	}
	const auto &player = *it->second;
	SequenceObservation result{ player.actor(), player.status(), player.last_tick(), {} };
	result.trace.reserve(player.trace().size());
	for (const auto &event : player.trace()) {
		result.trace.push_back({ event.tick, event.event, std::string(event.task), event.depth });
	}
	return result;
}

} // namespace egp
