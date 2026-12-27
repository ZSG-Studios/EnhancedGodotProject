#include "character_receiver.h"

#include "structural_batch.h"

#include <limits>
#include <utility>

namespace egp {
namespace {

bool matches_schema(const TypeRegistry &registry, const CharacterSchema &schema) {
	const auto matches = [&](const TypeDescriptor &type, ValueKind kind) {
		const auto *actual = registry.find(type.id);
		return actual && *actual == type && type.kind == kind && type.id != parent_type_id &&
				type.id != local_position_type_id;
	};
	return registry.frozen() && schema.link.id != schema.opaque.id &&
			matches(schema.link, ValueKind::StableId) && matches(schema.vector, ValueKind::Vec3) &&
			matches(schema.opaque, ValueKind::StableId);
}

// Classify every populated column before binding. A second incoming link
// (including a disabled one) cannot be repaired by choosing a different B.
bool supported_leaf(const CharacterCheckpoint &saved, const CharacterSchema &schema) {
	const auto &image = saved.timed.world();
	if (image.tags || image.components.size() != 3) {
		return false;
	}
	for (const auto &entity : image.records) {
		if (entity.parent == saved.character) {
			return false;
		}
	}
	for (const auto &column : image.components) {
		if (column.type == schema.link) {
			for (const auto &row : column.rows) {
				if (row.owner == saved.character || (row.owner != saved.player && row.value == ComponentValue{ saved.character })) {
					return false;
				}
			}
		} else if (column.type != schema.vector && column.type != schema.opaque) {
			return false;
		}
	}
	return true;
}

} // namespace

CharacterReceiver::CharacterReceiver(TimedReceiver source, documents::LocalPlayerRecord record,
		const CharacterSchema &schema, TimerDelivery expected) :
		receiver(std::move(source)), player_record(record), columns(schema), due(expected),
		completion(receiver.runtime->completion.get()), player(receiver.runtime->world()->find(due.event.owner)),
		character(receiver.runtime->world()->find(due.event.target)), current(due.event.target) {}

std::unique_ptr<CharacterReceiver> CharacterReceiver::restore(TypeRegistry &registry,
		const CharacterCheckpoint &saved, const CharacterSchema &schema, TimerEvent expected, std::size_t workers) {
	const auto &timers = saved.timed.timers();
	if (!saved.record.key || !saved.player || !saved.character || saved.player == saved.character ||
			expected.owner != saved.player || expected.target != saved.character ||
			timers.pending.size() != 1 || timers.pending.front().event != expected ||
			!timers.duration || !timers.pending.front().remaining || !matches_schema(registry, schema) ||
			!supported_leaf(saved, schema)) {
		return nullptr;
	}
	const auto delay = 1 + (timers.pending.front().remaining - 1) / timers.duration;
	if (delay > (std::numeric_limits<FixedStep::Count>::max)() - timers.tick) {
		return nullptr;
	}
	auto clock = FixedStep::from_completed(timers.duration, 1, timers.tick);
	auto source = RuntimeTimers::restore_bounded(registry, saved.timed, clock, workers, {}, 1);
	if (!source) {
		return nullptr;
	}
	auto owner = std::unique_ptr<CharacterReceiver>(new CharacterReceiver(std::move(*source),
			saved.record, schema, { timers.tick + delay, expected }));
	if (!owner->barrier()) {
		return nullptr;
	}
	return owner;
}

bool CharacterReceiver::barrier() const {
	const auto &runtime = *receiver.runtime;
	if (phase == Phase::Failed || !runtime.running() || !completion || runtime.completion.get() != completion ||
			runtime.physics || runtime.behavior || runtime.tags() ||
			(runtime.dispatch != RestoredRuntime::DispatchState::Ready &&
					runtime.dispatch != RestoredRuntime::DispatchState::Started)) {
		return false;
	}
	const auto &clock = runtime.clock();
	const auto &world = *runtime.world();
	const auto &store = *runtime.components();
	const auto link = store.activation(player, columns.link.id);
	return clock.valid() && !clock.paused() && !clock.outstanding() && !clock.remainder() &&
			clock.begun() == clock.completed() && matches_schema(runtime.scene.types(), columns) &&
			world.id(player) == due.event.owner && world.id(character) == current &&
			link && link->enabled() && store.find(player, columns.link.id) == ComponentValue{ current } &&
			store.find(character, columns.vector.id) && store.find(character, columns.opaque.id);
}

bool CharacterReceiver::step_one() {
	if ((phase != Phase::Ready && phase != Phase::AwaitingDrain) || !barrier()) {
		return false;
	}
	auto &runtime = *receiver.runtime;
	if (phase == Phase::Ready) {
		const auto before = tick();
		if (before >= due.tick || !runtime.advance(runtime.clock().duration()) ||
				runtime.dispatch != RestoredRuntime::DispatchState::Started || tick() != before + 1 || !barrier()) {
			phase = Phase::Failed;
			return false;
		}
		phase = Phase::AwaitingDrain;
	}
	// take_due constructs the result before releasing the queue credit.
	// An allocation exception leaves AwaitingDrain intact for a same-tick retry.
	output = receiver.timers.take_due();
	const bool expired = tick() == due.tick;
	if (!output || (expired && (output->size() != 1 || output->front() != due)) ||
			(!expired && !output->empty())) {
		phase = Phase::Failed;
		return false;
	}
	phase = output->empty() ? Phase::Ready : Phase::Held;
	return true;
}

bool CharacterReceiver::retry_replace(StableId fresh) {
	if (phase != Phase::Held || !barrier() || tick() != due.tick || !output || output->size() != 1 ||
			output->front() != due || current != due.event.target ||
			receiver.runtime->dispatch != RestoredRuntime::DispatchState::Started) {
		return false;
	}
	auto &scene = receiver.runtime->scene;
	const LeafReplacement request{ player, character, fresh, columns.link.id,
		{ columns.vector.id, columns.opaque.id }, { columns.opaque.id }, LeafParticipants::WorldAndComponentsOnly };
	const Handle next = StructuralCommit::replace_leaf(scene.world(), scene.components(), request);
	if (!next.epoch) {
		return false;
	}
	character = next;
	current = fresh;
	output.reset();
	phase = Phase::Applied;
	return true;
}

std::optional<CharacterCheckpoint> CharacterReceiver::capture() const {
	if ((phase != Phase::Ready && phase != Phase::Applied) || !barrier()) {
		return std::nullopt;
	}
	auto timed = receiver.timers.capture(*receiver.runtime);
	if (!timed) {
		return std::nullopt;
	}
	return CharacterCheckpoint{ player_record, due.event.owner, current, std::move(*timed) };
}

std::optional<TimerDelivery> CharacterReceiver::held() const {
	if (phase != Phase::Held) {
		return std::nullopt;
	}
	return output->front();
}

Handle CharacterReceiver::find(StableId id) const {
	const auto *world = receiver.runtime->world();
	return world ? world->find(id) : Handle{};
}

std::vector<Event> CharacterReceiver::events() const {
	const auto *world = receiver.runtime->world();
	return world ? world->events() : std::vector<Event>{};
}

std::vector<ComponentRow> CharacterReceiver::rows(TypeId type) const {
	const auto *store = receiver.runtime->components();
	return store ? store->snapshot(type) : std::vector<ComponentRow>{};
}

} // namespace egp
