#include "standalone.h"

#include <algorithm>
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

bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config) {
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
	if (!runtime.start(std::move(config))) {
		return false;
	}
	const World *live = runtime.world();
	for (const auto &node : data.nodes) {
		if (!live || !live->alive(live->find(node.id))) {
			stop();
			return false;
		}
	}
	cooked.emplace(std::move(candidate));
	return true;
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
