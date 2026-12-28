#include "behavior_sequence.h"

#include <algorithm>
#include <map>

namespace egp {

BehaviorSequence::BehaviorSequence(const World &p_world, const FixedStep &p_clock,
		const documents::CookedScene &product, Handle actor, std::size_t budget, std::optional<Handle> p_target) :
		world(p_world), clock(p_clock), retained(product), owner(actor), limit(budget), target(p_target) {}

std::unique_ptr<BehaviorSequence> BehaviorSequence::bind(const World &world, const FixedStep &clock,
		const documents::CookedScene &product, Handle actor, const documents::Key &key,
		std::size_t budget, std::optional<Handle> target) {
	const auto *data = product.get();
	if (!data || !budget || budget > max_visits || !clock.valid() || clock.scheduled() || clock.remainder() ||
			!world.alive(actor) || (target && !world.alive(*target))) {
		return nullptr;
	}

	const auto id = world.id(actor);
	const auto node = std::find_if(data->nodes.begin(), data->nodes.end(),
			[id](const auto &entry) { return entry.id == id; });
	if (node == data->nodes.end() || node->binding.role != documents::SceneNodeRole::behavior_player ||
			!node->binding.behavior_tree || key < node->binding.key || node->binding.key < key ||
			node->member.owner != data->instance || node->member.placed_root != data->root) {
		return nullptr;
	}
	const auto tree = std::find_if(data->trees.begin(), data->trees.end(),
			[&](const auto &entry) { return entry.identity == *node->binding.behavior_tree; });
	if (tree == data->trees.end() || !tree->child_ids.empty() || !tree->override_names.empty() ||
			world.snapshot() != data->scene) {
		return nullptr;
	}
	auto player = std::unique_ptr<BehaviorSequence>(new BehaviorSequence(world, clock, product, actor, budget, target));
	if (!player->compile(*tree)) {
		return nullptr;
	}
	return player;
}

bool BehaviorSequence::compile(const documents::SceneTree &tree) {
	const auto &definitions = retained.get()->sequences;
	if (definitions.size() > max_visits) {
		return false;
	}
	std::map<std::string_view, const documents::SceneSequence *> tasks;
	for (const auto &definition : definitions) {
		if (!tasks.emplace(definition.identity.value, &definition).second) {
			return false;
		}
	}

	// Bound both nesting and expansion: a small acyclic graph can still
	// have exponentially many paths. Only the current ancestry is a cycle.
	open.reserve(max_depth);
	const auto expand = [&](const auto &self, std::string_view name) -> bool {
		if (open.size() >= max_depth || visits.size() >= max_visits) {
			return false;
		}
		const auto task = tasks.find(name);
		if (task == tasks.end() || !task->second->override_names.empty() ||
				std::any_of(open.begin(), open.end(), [&](std::size_t i) { return visits[i].task == name; })) {
			return false;
		}
		const auto index = visits.size();
		visits.push_back({ task->first, 0 });
		open.push_back(index);
		for (const auto &child : task->second->child_ids) {
			if (!self(self, child)) {
				return false;
			}
		}
		visits[index].end = visits.size();
		open.pop_back();
		return true;
	};
	if (!expand(expand, tree.root_task.value)) {
		return false;
	}
	// Every visit emits at most two events. Cancellation replaces an exit.
	events.reserve(2 * visits.size());
	return true;
}

SequenceStatus BehaviorSequence::tick() {
	const auto current = clock.begun();
	if ((state != SequenceStatus::Ready && state != SequenceStatus::Running) ||
			clock.completed() != last || current <= last || current > clock.scheduled()) {
		return SequenceStatus::Rejected;
	}
	last = current;
	if (!world.alive(owner) || (target && !world.alive(*target))) {
		(void)cancel();
		return state;
	}

	for (std::size_t used = 0; used < limit && next < visits.size(); ++used) {
		events.push_back({ current, SequenceEvent::Entered, visits[next].task, open.size() });
		open.push_back(next++);
		// A leaf has no outstanding children. Propagate its completion
		// through exhausted ancestors without entering another sibling.
		while (!open.empty() && visits[open.back()].end == next) {
			events.push_back({ current, SequenceEvent::Succeeded, visits[open.back()].task, open.size() - 1 });
			open.pop_back();
		}
	}
	state = open.empty() ? SequenceStatus::Succeeded : SequenceStatus::Running;
	return state;
}

bool BehaviorSequence::cancel() {
	if (state != SequenceStatus::Ready && state != SequenceStatus::Running) {
		return false;
	}
	const auto index = open.empty() ? 0 : open.back();
	events.push_back({ clock.begun(), SequenceEvent::Cancelled, visits[index].task, open.empty() ? 0 : open.size() - 1 });
	open.clear();
	state = SequenceStatus::Cancelled;
	return true;
}

} // namespace egp
