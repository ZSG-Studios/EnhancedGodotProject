#include "character_arrival.h"

#include <algorithm>
#include <utility>

namespace egp {
namespace {

// This route carries one root, one selected actor and one remaining peer.
StableId peer(const Snapshot &rows, StableId root, StableId actor) {
	if (rows.size() != 3 || !root || !actor || root == actor) {
		return 0;
	}
	StableId other = 0;
	for (const auto &row : rows) {
		if (row.parent != (row.id == root ? 0 : root)) {
			return 0;
		}
		if (row.id != root && row.id != actor) {
			other = row.id;
		}
	}
	return other;
}

bool mapped(const documents::Draft &draft, const documents::PlayerActor &actor,
		const CharacterCheckpoint &saved, const CharacterSchema &schema, const WorldCheckpoint &image) {
	const auto &roles = draft.scene().roles;
	if (!roles || actor.role.role != documents::SceneNodeRole::behavior_player ||
			draft.activation_snapshot() != image.records ||
			image.tags || !image.retired_ids.empty()) {
		return false;
	}
	const auto selected = documents::capture_authoring_reference(draft, actor.role.key);
	if (!selected || selected->id != actor.id || !actor.role.behavior_tree ||
			std::none_of(roles->nodes.begin(), roles->nodes.end(), [&](const documents::SceneNodeBinding &node) {
				return !(node.key < actor.role.key) && !(actor.role.key < node.key) && node.role == actor.role.role &&
						node.identity == actor.role.identity && node.behavior_tree == actor.role.behavior_tree;
			}) ||
			std::none_of(roles->trees.begin(), roles->trees.end(), [&](const documents::SceneTree &tree) {
				return tree.identity == *actor.role.behavior_tree && tree.root_task == actor.task;
			})) {
		return false;
	}
	StableId root = 0;
	for (const auto &node : roles->nodes) {
		if (node.role == documents::SceneNodeRole::scene_root) {
			const auto ref = documents::capture_authoring_reference(draft, node.key);
			if (root || !ref || !ref->id) {
				return false;
			}
			root = ref->id;
		}
	}
	for (const auto &row : image.records) {
		const auto member = draft.member(row.id);
		if (!member || member->placed_root != root || member->cell != selected->cell ||
				member->owner != selected->key.scene) {
			return false;
		}
	}
	const auto &source = saved.timed.world();
	const auto prior = peer(source.records, saved.player, saved.character);
	const auto next = peer(image.records, root, actor.id);
	if (!prior || !next || source.components.size() != 3) {
		return false;
	}
	auto expected = source.components;
	for (auto &column : expected) {
		if (column.type == schema.link) {
			if (column.rows.size() != 1 || column.rows.front().owner != saved.player ||
					!column.rows.front().activation.enabled() || column.rows.front().value != ComponentValue{ saved.character }) {
				return false;
			}
			column.rows.front().value = actor.id;
		} else if (column.type != schema.vector && column.type != schema.opaque) {
			return false;
		}
		for (auto &row : column.rows) {
			if (row.owner == saved.player) {
				row.owner = root;
			} else if (row.owner == saved.character) {
				row.owner = actor.id;
			} else if (row.owner == prior) {
				row.owner = next;
			} else {
				return false;
			}
		}
		std::sort(column.rows.begin(), column.rows.end(), [](const ComponentRecord &a, const ComponentRecord &b) {
			return a.owner < b.owner;
		});
	}
	return image.components == expected;
}

} // namespace

CharacterArrival::CharacterArrival(const CharacterTrip &trip, documents::PlayerActor actor) :
		settled(trip.settled), destination(trip.destination), revision(destination->revision()), binding(std::move(actor)) {}

std::unique_ptr<CharacterArrival> CharacterArrival::continue_arrival(
		std::unique_ptr<CharacterTrip> &trip, CharacterTrip::Ticket published, TypeRegistry &types) {
	if (!trip || !published || !trip->arrived || trip->pending || trip->active != published) {
		return nullptr;
	}
	auto &owner = *trip->applied;
	const auto *clock = owner.trip_clock(types);
	if (!clock || trip->levels.action_clock() != clock) {
		return nullptr;
	}
	const auto &saved = trip->settled;
	const auto live = owner.capture();
	if (!live || live->player != saved.player || live->character != saved.character ||
			live->record.key != saved.record.key || live->record.value != saved.record.value ||
			live->timed.world() != saved.timed.world() || live->timed.timers() != saved.timed.timers() ||
			!saved.timed.timers().pending.empty() || saved.timed.timers().duration != clock->duration() ||
			saved.timed.timers().tick != clock->completed() || saved.timed.world().tick != clock->completed()) {
		return nullptr;
	}
	auto actor = trip->resolve(published);
	const auto image = trip->capture();
	if (!actor || actor->handle.epoch != published || actor->player.key != saved.record.key ||
			actor->player.value != saved.record.value || !image || image->tick != clock->completed() ||
			!mapped(trip->destination->current(), *actor, saved, owner.columns, *image)) {
		return nullptr;
	}
	auto arrival = std::unique_ptr<CharacterArrival>(new CharacterArrival(*trip, std::move(*actor)));
	if (!owner.stage_arrival(*arrival, types, *image)) {
		return nullptr;
	}
	trip.reset();
	return arrival;
}

bool CharacterReceiver::stage_arrival(CharacterArrival &arrival, TypeRegistry &types, const WorldCheckpoint &image) {
	auto &old = *receiver.runtime;
	const auto *clock = trip_clock(types);
	if (!clock || !old.pool->started() || old.pool->joined() || !receiver.timers.can_continue(old)) {
		return false;
	}
	arrival.runtime.reset(new RestoredRuntime(types));
	auto &next = *arrival.runtime;
	if (!next.scene.restore(image, clock->completed()) || next.scene.capture(image.tick) != image ||
			next.completion || next.behavior || next.physics || next.pool || next.timer) {
		return false;
	}
	auto &world = next.scene.world();
	auto &actor = arrival.binding;
	if (world.epoch() == actor.handle.epoch || world.epoch() == character.epoch) {
		return false;
	}
	actor.handle = world.find(actor.id);
	for (const auto &row : image.records) {
		if (!world.alive(world.find(row.id))) {
			return false;
		}
	}
	const auto &store = next.scene.components();
	for (const auto &column : image.components) {
		for (const auto &row : column.rows) {
			const auto handle = world.find(row.owner);
			if (store.find(handle, column.type.id) != row.value ||
					store.activation(handle, column.type.id) != row.activation) {
				return false;
			}
		}
	}
	auto *out = &arrival.observed;
	out->records.resize(image.records.size());
	auto publish = [clock, out](const Snapshot &view) {
		const TickInput input{ clock->begun(), clock->duration(), view };
		++out->count;
		if (input.snapshot.size() == out->records.size()) {
			std::copy(input.snapshot.begin(), input.snapshot.end(), out->records.begin());
			out->tick = input.tick;
			out->delta = input.delta;
		}
		return Commands{};
	};
	std::vector<SystemDeclaration> declarations;
	declarations.push_back({ { egp::Phase::Publish, 1, std::move(publish) },
			{ parent_type_id, local_position_type_id }, {}, {} });
	next.graph = std::make_unique<SystemGraph>(types, std::move(declarations));
	if (next.graph->status() != GraphStatus::Ready || !world.alive(actor.handle) ||
			arrival.destination->revision() != arrival.revision) {
		return false;
	}

	// The applied advance has returned. Workers sleep on the original pool.
	// Leave completion, queue and graph with their original World.
	next.timer = std::move(old.timer);
	next.pool = std::move(old.pool);
	return true;
}

ArrivalState CharacterReceiver::arrival_state(const RestoredRuntime &runtime) {
	ArrivalState result;
	const auto &clock = runtime.clock();
	result.clock_id = reinterpret_cast<std::uintptr_t>(&clock);
	result.pool_id = reinterpret_cast<std::uintptr_t>(runtime.pool.get());
	result.scheduled = clock.scheduled();
	result.begun = clock.begun();
	result.completed = clock.completed();
	result.duration = clock.duration();
	result.outstanding = clock.outstanding();
	result.remainder = clock.remainder();
	result.paused = clock.paused();
	result.completion_attached = runtime.completion != nullptr;
	if (runtime.pool) {
		result.started = runtime.pool->started();
		result.joined = runtime.pool->joined();
	}
	return result;
}

ArrivalState CharacterArrival::inspect(const CharacterTrip &trip) {
	return CharacterReceiver::arrival_state(*trip.applied->receiver.runtime);
}

ArrivalState CharacterArrival::state() const {
	return CharacterReceiver::arrival_state(*runtime);
}

bool CharacterArrival::current() const {
	return (!attempted || complete) && destination->revision() == revision && runtime->running();
}

std::optional<WorldCheckpoint> CharacterArrival::capture() const {
	return current() ? runtime->capture() : std::nullopt;
}

std::optional<documents::PlayerActor> CharacterArrival::actor() const {
	if (!alive(binding.handle)) {
		return std::nullopt;
	}
	return binding;
}

Handle CharacterArrival::find(StableId id) const {
	return current() ? runtime->world()->find(id) : Handle{};
}

bool CharacterArrival::alive(Handle handle) const {
	return current() && runtime->world()->alive(handle);
}

std::vector<ComponentRow> CharacterArrival::rows(TypeId type) const {
	return current() ? runtime->components()->snapshot(type) : std::vector<ComponentRow>{};
}

bool CharacterArrival::step_one() {
	if (attempted || !current()) {
		return false;
	}
	attempted = true;
	const auto &clock = runtime->clock();
	const auto expected = clock.completed() + 1;
	complete = runtime->advance(clock.duration()) && observed.count == 1 && observed.tick == expected &&
			observed.delta == clock.duration() && clock.completed() == expected &&
			clock.begun() == expected && clock.scheduled() == expected && !clock.remainder();
	return complete;
}

std::optional<ArrivalObservation> CharacterArrival::observation() const {
	if (!complete || !current()) {
		return std::nullopt;
	}
	return observed;
}

} // namespace egp
