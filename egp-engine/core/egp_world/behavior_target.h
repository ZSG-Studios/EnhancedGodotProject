#pragma once

#include "standalone_sequence.h"

#include <algorithm>
#include <cstddef>
#include <map>
#include <optional>
#include <utility>
#include <vector>

namespace egp::documents {

// A missing slot is intentional. A present slot must match both observations.
struct TargetField {
	Key key;
	StableId expected;
};

struct BehaviorBinding {
	Key actor;
	StableId expected_actor;
	SceneTreeId tree;
	std::size_t budget;
	std::optional<TargetField> target{};
};

// Keep the resolved limits with the immutable scene from the same cook.
// The views borrow this owner. Startup copies the limits into the session.
class BehaviorLaunch {
public:
	const CookedScene &product() const { return scene; }
	const std::vector<SequenceLimit> &limits() const { return players; }

	[[nodiscard]] bool start(Standalone &session, RuntimeConfig config) const {
		return session.start_cooked_with_sequences(scene, std::move(config), players);
	}

private:
	friend std::optional<BehaviorLaunch> cook_behavior(const History &, const CookSelection &,
			const std::vector<BehaviorBinding> &);
	BehaviorLaunch(CookedScene cooked, std::vector<SequenceLimit> resolved) :
			scene(std::move(cooked)), players(std::move(resolved)) {}

	CookedScene scene;
	std::vector<SequenceLimit> players;
};

// Run at the same single-writer barrier as cook_entry. Only players need
// assigned roles. A target can be any active member of the selected root.
[[nodiscard]] inline std::optional<BehaviorLaunch> cook_behavior(const History &history,
		const CookSelection &selection, const std::vector<BehaviorBinding> &bindings) {
	auto product = cook_entry(history, selection);
	if (!product || bindings.empty() || bindings.size() > product->get()->nodes.size()) {
		return std::nullopt;
	}
	const auto &data = *product->get();
	const auto &draft = history.current();
	std::map<Key, const BehaviorBinding *> by_actor;
	for (const auto &binding : bindings) {
		if (!binding.budget || binding.budget > BehaviorSequence::max_visits ||
				!by_actor.emplace(binding.actor, &binding).second) {
			return std::nullopt;
		}
	}

	std::vector<SequenceLimit> limits;
	limits.reserve(bindings.size());
	for (const auto &node : data.nodes) {
		if (node.binding.role != SceneNodeRole::behavior_player) {
			continue;
		}
		const auto found = by_actor.find(node.binding.key);
		if (found == by_actor.end() || found->second->expected_actor != node.id ||
				!node.binding.behavior_tree || !(*node.binding.behavior_tree == found->second->tree)) {
			return std::nullopt;
		}
		const auto &binding = *found->second;
		std::optional<StableId> target;
		if (binding.target) {
			target = draft.id(binding.target->key);
			if (!target || *target != binding.target->expected) {
				return std::nullopt;
			}
			const auto member = draft.member(*target);
			const auto row = std::lower_bound(data.scene.begin(), data.scene.end(), *target,
					[](const Record &record, StableId id) { return record.id < id; });
			if (!member || member->owner != data.instance || member->placed_root != data.root ||
					row == data.scene.end() || row->id != *target) {
				return std::nullopt;
			}
		}
		limits.push_back({ node.id, binding.budget, target });
		by_actor.erase(found);
	}
	if (!by_actor.empty()) {
		return std::nullopt;
	}
	return BehaviorLaunch(std::move(*product), std::move(limits));
}

} // namespace egp::documents
