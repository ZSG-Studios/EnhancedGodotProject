#pragma once

#include "hearing_feed_cases.h"
#include "sequence_capture_cases.h"
#include "core/egp_world/physics_participant.h"
#include "core/egp_world/restored_hearing.h"

#include <algorithm>
#include <array>
#include <memory>
#include <optional>
#include <utility>

namespace egp::native_world_test::restored_hearing_order_cases {

inline constexpr Vec3 outside{ 8, 1, 0 };
inline constexpr Vec3 inside{ 0, 1, 0 };

inline std::optional<SequenceCapture> save() {
	const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	// Independent of the actor hierarchy, unlike the usual child marker.
	config.systems = {
		{ { Phase::Simulate, 1, [](const Snapshot &) {
			return Commands{ Spawn{ { { 103, 0, outside } } } };
		} }, {}, {}, {} },
	};
	Standalone donor;
	if (!product || !donor.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 70 } }) ||
			!donor.advance(10)) {
		return std::nullopt;
	}
	return donor.capture_sequences();
}

class MoveEmitter final : public PhysicsParticipant {
public:
	explicit MoveEmitter(Handle source) : emitter(source) {}

	bool bind(const World &world, const FixedStep &clock) override {
		if (timer || clock.begun() != 1 || clock.completed() != 1 || world.id(emitter) != 103 ||
				world.parent(emitter) != Handle{} || world.world_position(emitter) != outside) {
			return false;
		}
		timer = &clock;
		return true;
	}

	bool commit(World &world, FixedStep::Count tick) override {
		// The real receiver graph must already have published marker 104.
		if (!timer || tick != 2 || timer->begun() != tick || timer->completed() != 1 ||
				!world.alive(world.find(104)) || world.world_position(emitter) != outside) {
			return false;
		}
		return world.apply_root_translations({ { 103, emitter, inside } });
	}

private:
	Handle emitter;
	const FixedStep *timer = nullptr;
};

inline bool sample(RestoredRuntime &runtime, const SequenceCapture &saved, bool move) {
	const auto *world = runtime.world();
	if (!world || runtime.capture() != saved.checkpoint()) {
		return false;
	}
	const auto emitter = world->find(103);
	const auto slow = world->find(20);
	const auto fast = world->find(70);
	if (!world->alive(emitter) || world->parent(emitter) != Handle{} || world->world_position(emitter) != outside ||
			world->world_position(slow) != inside || world->world_position(fast) != inside || world->alive(world->find(104))) {
		return false;
	}
	if (move && !runtime.attach_physics(std::make_unique<MoveEmitter>(emitter))) {
		return false;
	}
	const std::array listeners{ HearingListener{ 20, slow, 7, 2, 1 }, HearingListener{ 70, fast, 7, 2, 1 } };
	const auto batch = RestoredSequence::attach_with_hearing(runtime, saved.product(), saved.rows(), listeners, 2);
	const HearingPulse pulse{ 2, 11, 103, emitter, 7 };
	if (!batch || !batch->feed.stage(std::array{ pulse }) || !runtime.advance(4) ||
			runtime.clock().completed() != 1 || runtime.clock().remainder() != 4 || batch->feed.completed() ||
			world->world_position(emitter) != outside || !runtime.advance(6) || !runtime.running() ||
			runtime.clock().begun() != 2 || runtime.clock().completed() != 2 || runtime.clock().remainder() != 0) {
		return false;
	}
	const auto a = batch->sequences.sequence(20);
	const auto b = batch->sequences.sequence(70);
	const auto rows = batch->feed.completed();
	return a && b && a->actor == slow && b->actor == fast && a->last_tick == 2 && b->last_tick == 2 &&
			a->status == SequenceStatus::Running && b->status == SequenceStatus::Running &&
			world->alive(world->find(104)) && world->find(103) == emitter && world->parent(emitter) == Handle{} &&
			world->world_position(slow) == inside && world->world_position(fast) == inside &&
			world->world_position(emitter) == (move ? inside : outside) &&
			rows == (move ? hearing_feed_cases::expected(2, slow, fast, 1, pulse) :
							hearing_feed_cases::expected(2, slow, fast, 1));
}

inline bool run() {
	const auto saved = save();
	TypeRegistry types;
	if (!saved || saved->checkpoint().tick != 1 || saved->rows().size() != 2 ||
			!types.freeze() || !std::ranges::equal(types.view(), saved->schema())) {
		return false;
	}
	const auto restore = [&] {
		return RestoredRuntime::from_checkpoint(types, saved->checkpoint(), saved->duration(),
				saved->max_ticks_per_batch(), 2, sequence_capture_cases::systems(standalone_sequence_cases::Route::Normal),
				saved->policy());
	};
	auto stationary = restore();
	auto moving = restore();
	if (!stationary || !moving || !stationary->world() || !moving->world() ||
			stationary->world()->epoch() == moving->world()->epoch()) {
		return false;
	}
	const bool missed = sample(*stationary, *saved, false);
	const bool heard = sample(*moving, *saved, true);
	return missed && heard;
}

} // namespace egp::native_world_test::restored_hearing_order_cases

inline bool run_restored_hearing_order_cases() {
	return egp::native_world_test::restored_hearing_order_cases::run();
}
