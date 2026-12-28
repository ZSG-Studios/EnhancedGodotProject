#include "standalone.h"

#include <algorithm>
#include <map>
#include <utility>

namespace egp {

bool Standalone::start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config) {
	if (running() || !config.scene.empty()) {
		return false;
	}

	const auto id = draft.id(root);
	if (!id) {
		return false;
	}
	const auto member = draft.member(*id);
	if (!member || member->placed_root != *id) {
		return false;
	}

	auto scene = draft.activation_snapshot();
	if (!scene) {
		return false;
	}
	config.scene = std::move(*scene);
	return runtime.start(std::move(config));
}

struct Standalone::Players final : BehaviorBatch {
	explicit Players(const Players *&view, PlayerOps callbacks) :
			observer(view), ops(callbacks) {}
	~Players() override { observer = nullptr; }

	bool tick() override {
		for (auto it = owners.begin(); it != owners.end();) {
			switch (std::invoke(ops.step, *it->second)) {
				case BehaviorTick::Rejected:
					return false;
				case BehaviorTick::Retired:
					it = owners.erase(it);
					break;
				case BehaviorTick::Succeeded:
					++it;
					break;
			}
		}
		return true;
	}

	const Players *&observer;
	PlayerOps ops;
	std::map<StableId, std::unique_ptr<BehaviorPlayer>> owners;
};

bool Standalone::attach_players(const documents::CookedScene &product, PlayerOps ops) {
	const auto *live = runtime.world();
	const auto *clock = runtime.clock();
	if (!live || !clock || !ops.bind || !ops.step) {
		return false;
	}
	std::map<StableId, const documents::CookedNode *> ordered;
	for (const auto &node : product.get()->nodes) {
		if (node.binding.role == documents::SceneNodeRole::behavior_player &&
				!ordered.emplace(node.id, &node).second) {
			return false;
		}
	}
	if (ordered.empty()) {
		return false;
	}

	auto batch = std::make_unique<Players>(players, ops);
	for (const auto &[id, node] : ordered) {
		auto owner = ops.bind(*live, *clock, product, live->find(id), node->binding.key);
		if (!owner) {
			return false;
		}
		batch->owners.emplace(id, std::move(owner));
	}
	const auto *view = batch.get();
	if (!runtime.attach_behavior(std::move(batch))) {
		return false;
	}
	players = view;
	return true;
}

std::optional<BehaviorObservation> Standalone::player(StableId id) const {
	if (!running() || !players) {
		return std::nullopt;
	}
	const auto it = players->owners.find(id);
	if (it == players->owners.end() || it->second->retired()) {
		return std::nullopt;
	}
	return BehaviorObservation{ it->second->actor(), it->second->last_tick() };
}

bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config, PlayerOps ops,
		const terrain::GeneratorBinding *destination) {
	if (running() || !config.scene.empty() || !product.get()) {
		return false;
	}

	// Retain the immutable storage before handing the configuration to runtime.
	auto candidate = product;
	const auto &data = *candidate.get();
	bool found_root = false;
	for (const auto &node : data.nodes) {
		const auto row = std::lower_bound(data.scene.begin(), data.scene.end(), node.id,
				[](const Record &record, StableId id) { return record.id < id; });
		if (row == data.scene.end() || row->id != node.id || node.member.owner != data.instance ||
				node.member.placed_root != data.root) {
			return false;
		}
		if (node.binding.role == documents::SceneNodeRole::scene_root) {
			if (found_root || node.id != data.root || row->parent) {
				return false;
			}
			found_root = true;
		}
	}
	if (!found_root) {
		return false;
	}

	config.scene = data.scene;
	const bool started = destination ? runtime.start_bound(std::move(config), *destination) : runtime.start(std::move(config));
	if (!started) {
		return false;
	}
	const World *live = runtime.world();
	for (const auto &node : data.nodes) {
		if (!live || !live->alive(live->find(node.id))) {
			stop();
			return false;
		}
	}
	if (ops.bind) {
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		try {
#endif
			if (!attach_players(candidate, ops)) {
				stop();
				return false;
			}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		} catch (...) {
			// The local batch has unwound before its borrowed providers.
			stop();
			return false;
		}
#endif
	}
	cooked.emplace(std::move(candidate));
	return true;
}

bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config) {
	return start_cooked(product, std::move(config), {});
}

const documents::CookedScene::Data *Standalone::cooked_scene() const {
	return running() && cooked ? cooked->get() : nullptr;
}

const documents::CookedNode *Standalone::role(StableId id) const {
	const auto *data = cooked_scene();
	if (!data || !world()->alive(world()->find(id))) {
		return nullptr;
	}
	const auto node = std::find_if(data->nodes.begin(), data->nodes.end(),
			[id](const documents::CookedNode &entry) { return entry.id == id; });
	return node == data->nodes.end() ? nullptr : &*node;
}

bool Standalone::start_with_physics(const documents::Draft &draft, const documents::Key &root,
		RuntimeConfig config, const PhysicsFactory &make) {
	if (running()) {
		return false;
	}
	if (!make) {
		stop();
		return false;
	}
	if (!start(draft, root, std::move(config))) {
		return false;
	}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		if (runtime.attach_physics(make(*runtime.world()))) {
			return true;
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// Factory construction can fail before the runtime owns a participant.
	}
#endif
	stop();
	return false;
}

std::optional<StandaloneOutcome> Standalone::outcome() const {
	const FixedStep *clock = runtime.clock();
	if (!clock) {
		return std::nullopt;
	}
	return StandaloneOutcome{ clock->scheduled(), clock->completed(), clock->outstanding(),
		clock->remainder(), runtime.world()->state_hash() };
}

} // namespace egp
