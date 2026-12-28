#include "player_travel.h"

#include <algorithm>
#include <utility>

namespace egp::documents {
namespace {

bool same_key(const Key &a, const Key &b) {
	return !(a < b) && !(b < a);
}

} // namespace

std::unique_ptr<PlayerTravel::Binding> PlayerTravel::describe(const Draft &draft, const SceneNodeBinding &role) {
	const auto &roles = draft.scene().roles;
	if (!roles || role.role != SceneNodeRole::behavior_player || !role.behavior_tree) {
		return {};
	}
	const auto node = std::find_if(roles->nodes.begin(), roles->nodes.end(), [&](const SceneNodeBinding &entry) {
		return same_key(entry.key, role.key) && entry.identity == role.identity &&
				entry.role == role.role && entry.behavior_tree == role.behavior_tree;
	});
	if (node == roles->nodes.end()) {
		return {};
	}
	const auto reference = capture_authoring_reference(draft, node->key);
	const auto tree = std::find_if(roles->trees.begin(), roles->trees.end(), [&](const SceneTree &entry) {
		return entry.identity == *node->behavior_tree;
	});
	if (!reference || tree == roles->trees.end() ||
			std::none_of(roles->sequences.begin(), roles->sequences.end(), [&](const SceneSequence &entry) {
				return entry.identity == tree->root_task;
			})) {
		return {};
	}
	return std::make_unique<Binding>(Binding{ *node, tree->root_task, *reference, 0 });
}

PlayerTravel::PlayerTravel(LocalPlayerRecord initial, const AuthoringPublisher &owner, const History &from,
		const History &to, LevelTransition &coordinator, std::unique_ptr<Binding> departure) :
		player(initial), publisher(owner), source(from), destination(to), levels(coordinator),
		transfer(owner, from, to, coordinator), donor(departure->ticket), active(std::move(departure)) {}

std::unique_ptr<PlayerTravel> PlayerTravel::bind(LocalPlayerRecord player, const AuthoringPublisher &publisher,
		const History &source, const History &destination, LevelTransition &levels, Ticket donor,
		const SceneNodeBinding &departure) {
	if (!player.key || !donor) {
		return {};
	}
	auto binding = describe(source.current(), departure);
	if (!binding) {
		return {};
	}
	binding->ticket = donor;
	auto owner = std::unique_ptr<PlayerTravel>(new PlayerTravel(player, publisher, source, destination, levels, std::move(binding)));
	if (!owner->resolve(donor)) {
		return {};
	}
	return owner;
}

std::unique_ptr<PlayerTravel> PlayerTravel::bind_next(Ticket current, const History &next_destination) const {
	if (current == donor || current != active->ticket) {
		return {};
	}
	// bind revalidates the live receipt, History and actor against the exact
	// publisher that installed this level. No intermediate level is staged.
	auto successor = bind(player, *transfer.target, destination, next_destination, levels, current, active->role);
	if (successor) {
		successor->retained_donor = transfer.target;
	}
	return successor;
}

PlayerTravel::Ticket PlayerTravel::prepare(const PersistentSelection &selection, const SceneNodeBinding &arrival,
		std::vector<Cell> cells) {
	if (pending || active->ticket != donor || !resolve(donor)) {
		return 0;
	}
	auto next = describe(destination.current(), arrival);
	// PersistentTransfer verifies both complete references against their drafts
	// and requires a one-to-one mapping of the entire selected hierarchy.
	if (!next || std::none_of(selection.members.begin(), selection.members.end(), [&](const PersistentBinding &pair) {
			return same_key(pair.source.key, active->role.key) && same_key(pair.destination.key, next->role.key);
		})) {
		return 0;
	}
	const Ticket ticket = transfer.prepare(donor, selection, std::move(cells));
	if (ticket) {
		next->ticket = ticket;
		pending = std::move(next);
	}
	return ticket;
}

bool PlayerTravel::cancel(Ticket ticket) {
	if (!pending || pending->ticket != ticket || !transfer.cancel(ticket)) {
		return false;
	}
	pending.reset();
	return true;
}

bool PlayerTravel::publish(Ticket ticket) {
	if (!pending || pending->ticket != ticket) {
		return false;
	}
	// A matching attempt consumes the candidate, including failed rechecks.
	// All binding storage was allocated before staging. No callbacks or
	// fallible lookups separate the level swap from the binding change.
	if (!transfer.publish(ticket)) {
		pending.reset();
		return false;
	}
	active = std::move(pending);
	return true;
}

std::optional<PlayerActor> PlayerTravel::resolve(Ticket ticket) const {
	if (ticket != active->ticket) {
		return {};
	}
	const auto live = ticket == donor ? publisher.resolve(source, levels, donor) : transfer.resolve(ticket);
	if (!live) {
		return {};
	}
	const auto &ref = active->reference;
	const auto view = observe_authoring_availability(*live, ref);
	if (!view || resolve_authoring_reference(live->host, ref, *view) != ReferenceDecision::Resolved) {
		return {};
	}
	const auto *world = levels.world();
	const Handle handle = world->find(ref.id);
	if (!world->alive(handle)) {
		return {};
	}
	return PlayerActor{ player, active->role, active->task, ref.id, handle };
}

} // namespace egp::documents
