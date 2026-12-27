#include "behavior_sequence_state.h"

#include <algorithm>
#include <utility>

namespace egp {
namespace {

bool same_product(const documents::CookedScene::Data &a, const documents::CookedScene::Data &b) {
	if (&a == &b) {
		return true;
	}
	if (a.entry.doc != b.entry.doc || a.entry.revision != b.entry.revision || a.instance != b.instance ||
			a.root != b.root || a.scene != b.scene) {
		return false;
	}
	const auto same_node = [](const documents::CookedNode &x, const documents::CookedNode &y) {
		const auto &left = x.binding;
		const auto &right = y.binding;
		return x.id == y.id && !(left.key < right.key) && !(right.key < left.key) &&
				left.identity == right.identity && left.role == right.role && left.behavior_tree == right.behavior_tree &&
				x.member.owner == y.member.owner && x.member.placed_root == y.member.placed_root &&
				x.member.cell == y.member.cell && x.member.order == y.member.order;
	};
	const auto same_definition = [](const auto &x, const auto &y) {
		return x.identity == y.identity && x.child_ids == y.child_ids && x.override_names == y.override_names;
	};
	const auto same_tree = [&](const auto &x, const auto &y) {
		return x.root_task == y.root_task && same_definition(x, y);
	};
	return std::equal(a.nodes.begin(), a.nodes.end(), b.nodes.begin(), b.nodes.end(), same_node) &&
			std::equal(a.trees.begin(), a.trees.end(), b.trees.begin(), b.trees.end(), same_tree) &&
			std::equal(a.sequences.begin(), a.sequences.end(), b.sequences.begin(), b.sequences.end(), same_definition);
}

} // namespace

struct BehaviorSequenceState::Saved {
	documents::CookedScene product;
	std::vector<SequenceTrace> events; // Names borrow the immutable product above.
	std::shared_ptr<const Image> structure;
	std::uint64_t epoch;
	StableId actor;
	std::optional<StableId> target;
	FixedStep::Count duration;
	FixedStep::Count tick;
	std::size_t budget;
};

BehaviorSequenceState::BehaviorSequenceState(const BehaviorSequence &player,
		std::shared_ptr<const Image> structure) :
		next(player.next), open(player.open),
		saved(std::make_shared<const Saved>(Saved{ player.retained, player.events, std::move(structure),
				player.world.epoch(), player.world.id(player.owner),
				player.target ? std::optional<StableId>{ player.world.id(*player.target) } : std::nullopt,
				player.clock.duration(), player.last, player.limit })) {}

std::shared_ptr<const BehaviorSequenceState::Image> BehaviorSequenceState::image() const {
	return saved ? saved->structure : nullptr;
}

bool BehaviorSequenceState::eligible(const BehaviorSequence &player) {
	return player.state == SequenceStatus::Running && player.clock.begun() == player.last &&
			player.clock.completed() == player.last && player.world.alive(player.owner) &&
			(!player.target || player.world.alive(*player.target));
}

std::optional<BehaviorSequenceState> BehaviorSequenceState::capture(const BehaviorSequence &player) {
	if (!eligible(player)) {
		return std::nullopt;
	}
	return BehaviorSequenceState(player, std::make_shared<const Image>(
			Image{ player.world.snapshot(), player.world.retired_ids(), player.world.generator() }));
}

std::optional<BehaviorSequenceState> BehaviorSequenceState::capture_bound(const BehaviorSequence &player,
		const World &world, const FixedStep &clock, const std::shared_ptr<const Image> &structure) {
	if (!structure || &player.world != &world || &player.clock != &clock || !eligible(player)) {
		return std::nullopt;
	}
	return BehaviorSequenceState(player, structure);
}

bool BehaviorSequenceState::Validation::matches(const std::shared_ptr<const Image> &candidate) {
	if (!candidate) {
		return false;
	}
	if (checked.contains(candidate)) {
		return true;
	}
	if (!actual) {
		actual.emplace(Image{ world.snapshot(), world.retired_ids(), world.generator() });
	}
	if (actual->records != candidate->records || actual->retired != candidate->retired ||
			actual->generator != candidate->generator) {
		return false;
	}
	checked.insert(candidate);
	return true;
}

FixedStep::Count BehaviorSequenceState::tick() const {
	return saved ? saved->tick : 0;
}

std::unique_ptr<BehaviorSequence> BehaviorSequenceState::resume(const World &world, const FixedStep &clock,
		const documents::CookedScene &product, Handle actor, const documents::Key &key,
		std::optional<Handle> target) const {
	Validation validation(world);
	return resume_checked(validation, clock, product, actor, key, target);
}

std::unique_ptr<BehaviorSequence> BehaviorSequenceState::resume_checked(Validation &validation, const FixedStep &clock,
		const documents::CookedScene &product, Handle actor, const documents::Key &key,
		std::optional<Handle> target) const {
	const World &world = validation.world;
	if (!saved || !product.get() || !clock.valid() || clock.duration() != saved->duration ||
			clock.completed() != saved->tick || clock.begun() != saved->tick ||
			clock.scheduled() != saved->tick || clock.remainder() || clock.paused()) {
		return nullptr;
	}
	const auto &history = world.events();
	if (world.epoch() <= saved->epoch || history.empty() || history.back().kind != EventKind::Restored ||
			!world.alive(actor) || world.id(actor) != saved->actor || target.has_value() != saved->target.has_value() ||
			(target && (!world.alive(*target) || world.id(*target) != *saved->target)) ||
			!validation.matches(image())) {
		return nullptr;
	}

	const auto &data = *saved->product.get();
	if (!same_product(data, *product.get())) {
		return nullptr;
	}
	const auto node = std::find_if(data.nodes.begin(), data.nodes.end(),
			[&](const auto &row) { return row.id == saved->actor; });
	if (node == data.nodes.end() || key < node->binding.key || node->binding.key < key ||
			node->binding.role != documents::SceneNodeRole::behavior_player || !node->binding.behavior_tree) {
		return nullptr;
	}
	const auto tree = std::find_if(data.trees.begin(), data.trees.end(),
			[&](const auto &row) { return row.identity == *node->binding.behavior_tree; });
	if (tree == data.trees.end()) {
		return nullptr;
	}

	// Use the original immutable owner so copied trace views survive release
	// of the saved state, even when the caller supplied an equivalent recook.
	auto player = std::unique_ptr<BehaviorSequence>(new BehaviorSequence(world, clock, saved->product,
			actor, saved->budget, target));
	if (!player->compile(*tree) || !next || next >= player->visits.size() ||
			next % saved->budget || next / saved->budget != saved->tick) {
		return nullptr;
	}
	// Exactly the entered ranges containing the next occurrence are open.
	// Rebuild by index, not task name: shared leaves can occur several times.
	for (std::size_t i = 0; i < next; ++i) {
		if (player->visits[i].end > next) {
			player->open.push_back(i);
		}
	}
	if (player->open != open) {
		return nullptr;
	}
	player->events.insert(player->events.end(), saved->events.begin(), saved->events.end());
	player->next = next;
	player->last = saved->tick;
	player->state = SequenceStatus::Running;
	return player;
}

} // namespace egp
