#include "character_publication.h"

#include "authoring_image.h"

#include <algorithm>
#include <utility>

namespace egp {
namespace {

using namespace documents;

bool same_key(const Key &a, const Key &b) {
	return !(a < b) && !(b < a);
}

bool matches(const Draft &draft, const AuthoringReference &ref) {
	const auto live = capture_authoring_reference(draft, ref.key);
	return live && live->level == ref.level && live->id == ref.id && live->cell == ref.cell && ref.cell != Cell{};
}

bool root_role(const Draft &draft, const AuthoringReference &root) {
	const auto &roles = draft.scene().roles;
	return roles && matches(draft, root) &&
			std::any_of(roles->nodes.begin(), roles->nodes.end(), [&](const SceneNodeBinding &node) {
				return node.role == SceneNodeRole::scene_root && same_key(node.key, root.key);
			});
}

bool one_placement(const Draft &draft, const AuthoringReference &root, const Snapshot &rows) {
	for (const auto &row : rows) {
		const auto member = draft.member(row.id);
		if (!member || member->owner != root.key.scene || member->cell != root.cell ||
				member->placed_root != root.id || (row.id == root.id) != (row.parent == 0)) {
			return false;
		}
	}
	return !rows.empty();
}

// Match the replacement by its explicit authored key. Only the retired
// leaf may change identity between these two complete placements.
bool successor(const History &before, const History &after, const AuthoringReference &root,
		const AuthoringReference &actor, const SceneNodeBinding &selected, const CharacterCheckpoint &saved) {
	const auto &old = before.current();
	const auto &next = after.current();
	const auto &image = saved.timed.world();
	const auto prior = encode_authoring(before);
	const auto current = encode_authoring(after);
	if (!prior || !current || old.scene().instance != next.scene().instance ||
			old.scene().entry.doc != next.scene().entry.doc || old.scene().entry.revision >= next.scene().entry.revision ||
			!root_role(next, root) || selected.role != SceneNodeRole::behavior_player ||
			old.id(selected.key) || next.id(actor.key) || next.member(actor.id) || next.id(selected.key) != saved.character ||
			saved.character <= prior->high_water || !one_placement(next, root, image.records) ||
			next.activation_snapshot() != image.records || prior->bindings.size() != image.records.size() ||
			current->bindings.size() != image.records.size() ||
			!std::binary_search(image.retired_ids.begin(), image.retired_ids.end(), actor.id)) {
		return false;
	}
	for (const auto &binding : prior->bindings) {
		if (binding.id != actor.id && next.id(binding.key) != binding.id) {
			return false;
		}
	}
	for (const auto id : image.retired_ids) {
		if (id > current->high_water || next.member(id)) {
			return false;
		}
	}
	auto rows = old.activation_snapshot();
	if (!rows) {
		return false;
	}
	for (auto &row : *rows) {
		if (row.id == actor.id) {
			row.id = saved.character;
		}
	}
	std::sort(rows->begin(), rows->end(), [](const auto &a, const auto &b) { return a.id < b.id; });
	return *rows == image.records;
}

} // namespace

CharacterOrigin::CharacterOrigin(std::shared_ptr<const documents::History> before,
		const documents::AuthoringReference &player, const documents::AuthoringReference &prior) :
		original(std::move(before)), root(player), actor(prior) {}

std::unique_ptr<CharacterOrigin> CharacterOrigin::start(Standalone &source, const documents::History &before,
		const documents::AuthoringReference &root, const documents::AuthoringReference &actor, RuntimeConfig config) {
	const auto &draft = before.current();
	const auto rows = draft.activation_snapshot();
	if (!rows || !matches(draft, root) || !matches(draft, actor) || root.id == actor.id ||
			!one_placement(draft, root, *rows) || config.tags || !config.systems.empty()) {
		return nullptr;
	}
	const auto snapshot = before.save_authoring();
	if (!snapshot) {
		return nullptr;
	}
	auto retained = documents::History::reopen_authoring(*snapshot, before.retained_field_limit());
	if (!retained) {
		return nullptr;
	}
	auto origin = std::unique_ptr<CharacterOrigin>(new CharacterOrigin(std::move(retained), root, actor));
	if (!source.start(draft, root.key, std::move(config))) {
		return nullptr;
	}
	origin->launched = source.world()->find(root.id);
	return origin;
}

std::unique_ptr<CharacterReceiver> CharacterOrigin::reopen(const Standalone &source,
		const RuntimeTimers &timers, TypeRegistry &types, documents::LocalPlayerRecord record,
		const CharacterSchema &schema, TimerEvent expected, std::size_t workers) {
	if (reopened.epoch || !source.world() || source.world()->find(root.id) != launched) {
		return nullptr;
	}
	auto timed = timers.capture(source);
	if (!timed || original->current().activation_snapshot() != timed->world().records) {
		return nullptr;
	}
	auto owner = CharacterReceiver::restore(types, { record, root.id, actor.id, std::move(*timed) }, schema, expected, workers);
	if (owner) {
		reopened = owner->find(root.id);
	}
	return owner;
}

FixedStep *CharacterReceiver::trip_clock(const TypeRegistry &types) const {
	const auto &runtime = *receiver.runtime;
	if (phase != Phase::Applied || output || !barrier() || &runtime.scene.types() != &types ||
			runtime.dispatch != RestoredRuntime::DispatchState::Started || tick() != due.tick) {
		return nullptr;
	}
	return runtime.timer.get();
}

LevelTransition::Ticket LevelTransition::prepare_resident_for(const documents::AuthoringPublisher *owner,
		const documents::Draft &draft, const WorldCheckpoint &image, documents::Cell cell) {
	if (!owner || active || pending || !registry.frozen() || image.tags || !at_boundary() || clock.paused() ||
			clock.outstanding() || clock.remainder() || clock.completed() != image.tick) {
		return 0;
	}
	auto candidate = std::make_unique<Level>(registry, draft);
	if (!candidate->scene.restore(image, image.tick)) {
		return 0;
	}
	candidate->cells.emplace(candidate->scene.world(), candidate->pinned);
	candidate->cells->resume_origin = false;
	if (!candidate->cells->bind_resident(image.records, { cell }) || candidate->scene.capture(image.tick) != image) {
		return 0;
	}
	prepared_tick = image.tick;
	source_epoch = 0;
	pending = std::move(candidate);
	pending_owner = owner;
	return pending->scene.world().epoch();
}

documents::AuthoringPublisher::Ticket documents::AuthoringPublisher::publish_resident(
		std::uint64_t revision, const WorldCheckpoint &image, Cell cell) {
	if (pending.ticket || active.ticket || revision != source.revision()) {
		return 0;
	}
	const auto &draft = source.current();
	const auto ticket = destination.prepare_resident_for(this, draft, image, cell);
	if (!ticket) {
		return 0;
	}
	pending = { revision, draft.scene().entry, draft.scene().instance, ticket };
	return publish(ticket) ? ticket : 0;
}

CharacterTrip::CharacterTrip(TypeRegistry &types, FixedStep &clock, const CharacterOrigin &startup,
		CharacterCheckpoint saved, std::shared_ptr<const documents::History> from,
		std::shared_ptr<const documents::History> to) :
		origin(startup), settled(std::move(saved)), source(std::move(from)), destination(std::move(to)),
		levels(types, clock), publisher(*source, levels) {}

std::unique_ptr<CharacterTrip> CharacterTrip::begin(std::unique_ptr<CharacterReceiver> &receiver,
		TypeRegistry &types, const CharacterOrigin &origin, std::shared_ptr<const documents::History> source,
		std::uint64_t revision, const documents::SceneNodeBinding &selected,
		std::shared_ptr<const documents::History> destination) {
	if (!receiver || !source || !destination || !origin.original || source->revision() != revision ||
			source->current().scene().instance == destination->current().scene().instance ||
			origin.reopened != receiver->player || origin.root.id != receiver->due.event.owner ||
			origin.actor.id != receiver->due.event.target) {
		return nullptr;
	}
	auto *clock = receiver->trip_clock(types);
	if (!clock) {
		return nullptr;
	}
	auto saved = receiver->capture();
	if (!saved || saved->character == origin.actor.id || !saved->timed.timers().pending.empty() ||
			saved->timed.timers().duration != clock->duration() || saved->timed.timers().tick != clock->completed() ||
			!successor(*origin.original, *source, origin.root, origin.actor, selected, *saved)) {
		return nullptr;
	}

	// Publication must precede PlayerTravel::bind. Keep even that published
	// level private until the full role has resolved in the new epoch.
	auto trip = std::unique_ptr<CharacterTrip>(new CharacterTrip(types, *clock, origin, std::move(*saved),
			std::move(source), std::move(destination)));
	const auto &image = trip->settled.timed.world();
	const Ticket ticket = trip->publisher.publish_resident(revision, image, origin.root.cell);
	if (!ticket || ticket == origin.reopened.epoch || trip->levels.capture() != image) {
		return nullptr;
	}
	trip->travel = documents::PlayerTravel::bind(trip->settled.record, trip->publisher, *trip->source,
			*trip->destination, trip->levels, ticket, selected);
	if (!trip->travel) {
		return nullptr;
	}
	const auto actor = trip->travel->resolve(ticket);
	if (!actor || actor->id != trip->settled.character || actor->handle.epoch != ticket ||
			actor->player.key != trip->settled.record.key || actor->player.value != trip->settled.record.value) {
		return nullptr;
	}
	trip->active = ticket;
	trip->applied = std::move(receiver);
	return trip;
}

CharacterTrip::Ticket CharacterTrip::prepare(const documents::PersistentSelection &selection,
		const documents::SceneNodeBinding &arrival) {
	if (arrived || pending || !same_key(selection.root.source.key, origin.root.key) ||
			selection.scalar_types.size() != 1 || selection.scalar_types.front() != applied->columns.opaque.id ||
			!root_role(destination->current(), selection.root.destination)) {
		return 0;
	}
	const auto rows = destination->current().activation_snapshot();
	if (!rows || !one_placement(destination->current(), selection.root.destination, *rows)) {
		return 0;
	}
	pending = travel->prepare(selection, arrival, { selection.root.destination.cell });
	return pending;
}

bool CharacterTrip::cancel(Ticket ticket) {
	if (!ticket || ticket != pending || !travel->cancel(ticket)) {
		return false;
	}
	pending = 0;
	return true;
}

bool CharacterTrip::publish(Ticket ticket) {
	if (!ticket || ticket != pending) {
		return false;
	}
	const bool committed = travel->publish(ticket);
	pending = 0;
	if (committed) {
		active = ticket;
		arrived = true;
	}
	return committed;
}

std::optional<documents::PlayerActor> CharacterTrip::resolve(Ticket ticket) const {
	return travel->resolve(ticket);
}

std::optional<WorldCheckpoint> CharacterTrip::capture() const {
	return levels.capture();
}

} // namespace egp
