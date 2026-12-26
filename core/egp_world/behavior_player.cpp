#include "behavior_player.h"

#include <algorithm>

namespace egp {

BehaviorPlayer::BehaviorPlayer(const World &p_world, const FixedStep &p_clock, const documents::CookedScene &product,
		Handle p_actor, const documents::CookedNode &p_node, const documents::SceneTree &p_tree,
		const documents::SceneSequence &p_sequence) :
		world(p_world), clock(p_clock), owner(p_actor), retained(product), player_node(p_node), behavior(p_tree), root(p_sequence) {}

std::unique_ptr<BehaviorPlayer> BehaviorPlayer::bind(const World &world, const FixedStep &clock,
		const documents::CookedScene &product, Handle actor, const documents::Key &key) {
	const auto *data = product.get();
	if (!data || !clock.valid() || clock.scheduled() || clock.remainder() || !world.alive(actor)) {
		return nullptr;
	}

	const StableId id = world.id(actor);
	const auto node = std::find_if(data->nodes.begin(), data->nodes.end(),
			[id](const auto &entry) { return entry.id == id; });
	if (node == data->nodes.end() || node->binding.role != documents::SceneNodeRole::behavior_player ||
			!node->binding.behavior_tree || key < node->binding.key || node->binding.key < key ||
			node->member.owner != data->instance || node->member.placed_root != data->root) {
		return nullptr;
	}

	// cook_entry guarantees unique definitions. A task can be shared by
	// several trees, so follow the typed links independently for each actor.
	const auto tree = std::find_if(data->trees.begin(), data->trees.end(),
			[&](const auto &entry) { return entry.identity == *node->binding.behavior_tree; });
	if (tree == data->trees.end() || !tree->child_ids.empty() || !tree->override_names.empty()) {
		return nullptr;
	}
	const auto task = std::find_if(data->sequences.begin(), data->sequences.end(),
			[&](const auto &entry) { return entry.identity == tree->root_task; });
	if (task == data->sequences.end() || !task->child_ids.empty() || !task->override_names.empty() ||
			world.snapshot() != data->scene) {
		return nullptr;
	}
	return std::unique_ptr<BehaviorPlayer>(new BehaviorPlayer(world, clock, product, actor, *node, *tree, *task));
}

BehaviorTick BehaviorPlayer::tick() {
	if (retired()) {
		return BehaviorTick::Retired;
	}
	const auto current = clock.begun();
	if (clock.completed() != last || current <= last || current > clock.scheduled()) {
		return BehaviorTick::Rejected;
	}

	// FixedStep allows only one open tick. A sequence finishes successfully
	// when all children have succeeded. The admitted root has zero children,
	// so it reaches its terminal state on entry without dispatching a child.
	last = current;
	return BehaviorTick::Succeeded;
}

} // namespace egp
