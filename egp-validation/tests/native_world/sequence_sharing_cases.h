#pragma once

#include "core/egp_world/sequence_capture.h"
#include "standalone_sequence_cases.h"

#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp {

// Private test seam. Never export a strong owner from the probe.
struct SequenceSharingProbe {
	static std::weak_ptr<const void> witness(const BehaviorSequenceState &state) {
		return state.image();
	}

	static bool siblings(const BehaviorSequenceState &a, const BehaviorSequenceState &b,
			const WorldCheckpoint &checkpoint) {
		const auto x = a.image();
		const auto y = b.image();
		return x && y && x.get() == y.get() && !x.owner_before(y) && !y.owner_before(x) &&
				!x->records.empty() && !x->retired.empty() &&
				x->records == checkpoint.records && x->retired == checkpoint.retired_ids &&
				x->generator == checkpoint.generator &&
				x->records.data() != checkpoint.records.data() && x->retired.data() != checkpoint.retired_ids.data();
	}

	static bool independent(const BehaviorSequenceState &a, const BehaviorSequenceState &b,
			const WorldCheckpoint &checkpoint) {
		const auto x = a.image();
		const auto y = b.image();
		return x && y && x.get() != y.get() && (x.owner_before(y) || y.owner_before(x)) &&
				!x->records.empty() && !x->retired.empty() &&
				x->records == y->records && x->retired == y->retired &&
				x->generator == y->generator && x->generator == checkpoint.generator &&
				x->records.data() != y->records.data() && x->retired.data() != y->retired.data();
	}
};

namespace native_world_test::sequence_sharing_cases {

namespace fixture = behavior_sequence_cases;
namespace live = standalone_sequence_cases;
using Rows = std::vector<SequenceContinuation>;
using Probe = SequenceSharingProbe;
using State = BehaviorSequenceState;

inline bool fork_lifetime() {
	const TypeDescriptor marker{ 41, "sharing.marker", 1, ValueKind::StableId };
	const TagId tag{ 51 };
	const TagPolicy policy{ { tag }, 4 };
	WorldCheckpoint checkpoint;
	Rows rows;
	std::weak_ptr<const void> image;
	Handle original{};
	{
		const auto product = fixture::cook(fixture::Shape::Ordered);
		RuntimeConfig config;
		config.duration = 10;
		config.max_ticks_per_batch = 2;
		config.types = { marker };
		config.components = { { 20, marker.id, StableId{ 212 }, ComponentSwitch{ false } } };
		config.tags = RuntimeTags{ policy, { { tag, 20 } } };
		config.systems = {
			{ { Phase::Simulate, 1, [](const Snapshot &) {
				return Commands{ Spawn{ { { 200, 40, {} } } }, Destroy{ 200 } };
			} }, {}, {}, {} },
		};
		Standalone source;
		if (!product || !product->get() ||
				!source.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 70 } }) ||
				!source.advance(10) || !source.world()) {
			return false;
		}
		original = source.world()->find(70);
		const auto first = source.capture_sequences();
		auto second = source.capture_sequences();
		if (!first || !second || first->rows().size() != 2 || second->rows().size() != 2) {
			return false;
		}
		checkpoint = first->checkpoint();
		rows = first->rows();
		if (checkpoint.tick != 1 || checkpoint.records != product->get()->scene ||
				checkpoint.retired_ids != std::vector<StableId>{ 200 } || checkpoint.components.empty() ||
				checkpoint.tags != TagSnapshot{ { tag, { 20 } } } || second->checkpoint() != checkpoint ||
				rows[0].actor != 20 || rows[0].target != 70 || rows[0].state.next != 1 ||
				rows[1].actor != 70 || rows[1].target || rows[1].state.next != 2 ||
				!Probe::siblings(first->rows()[0].state, first->rows()[1].state, first->checkpoint()) ||
				!Probe::siblings(second->rows()[0].state, second->rows()[1].state, second->checkpoint()) ||
				!Probe::independent(first->rows()[0].state, second->rows()[0].state, checkpoint)) {
			return false;
		}
		image = Probe::witness(first->rows()[0].state);
		const auto other = Probe::witness(second->rows()[0].state);
		if (other.expired()) {
			return false;
		}
		second.reset();
		if (!other.expired() || image.expired()) {
			return false;
		}
	}

	// Only the copied rows retain the image. Rebuild the product independently.
	const auto fresh = fixture::cook(fixture::Shape::Ordered);
	TypeRegistry registry;
	if (image.expired() || !fresh || registry.register_type(marker) != RegistrationResult::Added || !registry.freeze()) {
		return false;
	}
	{
		auto bad = rows;
		++bad[1].state.next;
		auto rejected = RestoredRuntime::from_checkpoint(registry, checkpoint, 10, 2, 1, {}, policy);
		if (!rejected || rejected->capture() != checkpoint || RestoredSequence::attach(*rejected, *fresh, bad) ||
				rejected->running() || rejected->world()) {
			return false;
		}
	}
	auto runtime = RestoredRuntime::from_checkpoint(registry, checkpoint, 10, 2, 1, {}, policy);
	if (!runtime || runtime->capture() != checkpoint || !runtime->world() || runtime->world()->alive(original)) {
		return false;
	}
	const auto view = RestoredSequence::attach(*runtime, *fresh, rows);
	if (!view) {
		return false;
	}
	{
		const auto last = rows[1];
		rows.clear();
		if (image.expired() || last.state.tick() != 1) {
			return false;
		}
	}
	if (!image.expired() || !runtime->advance(10) || runtime->clock().completed() != 2 || !runtime->world()) {
		return false;
	}
	const auto fast = view->sequence(70);
	const auto slow = view->sequence(20);
	return fast && slow && fast->actor == runtime->world()->find(70) && slow->actor == runtime->world()->find(20) &&
			fast->status == SequenceStatus::Running && slow->status == SequenceStatus::Running &&
			fast->last_tick == 2 && slow->last_tick == 2 &&
			fast->trace == live::Trace(live::fast.begin(), live::fast.begin() + 6) &&
			slow->trace == live::Trace(live::slow.begin(), live::slow.begin() + 2);
}

inline bool direct_resume(const documents::CookedScene &product, const WorldCheckpoint &checkpoint,
		const State &state, bool expected) {
	World receiver;
	auto clock = FixedStep::from_completed(10, 2, checkpoint.tick);
	if (!clock || !receiver.restore_checkpoint(checkpoint.records, checkpoint.retired_ids) ||
			receiver.snapshot() != checkpoint.records || receiver.retired_ids() != checkpoint.retired_ids ||
			receiver.generator() != checkpoint.generator) {
		return false;
	}
	const auto actor = receiver.find(70);
	const auto owner = state.resume(receiver, *clock, product, actor, fixture::left);
	if (!expected) {
		return !owner;
	}
	return owner && owner->actor() == actor && owner->status() == SequenceStatus::Running && owner->last_tick() == 1;
}

inline bool join(TypeRegistry &registry, const documents::CookedScene &product, const WorldCheckpoint &checkpoint,
		const State &slow, const State &fast, bool expected) {
	auto runtime = RestoredRuntime::from_checkpoint(registry, checkpoint, 10, 2, 1, {});
	if (!runtime || !runtime->running() || runtime->capture() != checkpoint) {
		return false;
	}
	const Rows rows{ { 20, fixture::right, slow, 70 }, { 70, fixture::left, fast, {} } };
	const auto view = RestoredSequence::attach(*runtime, product, rows);
	if (!expected) {
		return !view && !runtime->running() && !runtime->world() && !runtime->capture();
	}
	return view && runtime->running() && view->sequence(20) && view->sequence(70) && runtime->capture() == checkpoint;
}

inline bool reservation_receivers(TypeRegistry &registry, const documents::CookedScene &product,
		const WorldCheckpoint &base, const State &old_slow, const State &old_fast) {
	// Produce both replacement rows on a real donor at the same completed tick.
	CheckpointScene donor(registry);
	auto &world = donor.world();
	FixedStep clock(10, 2);
	if (!world.spawn_batch(base.records)) {
		return false;
	}
	auto slow = BehaviorSequence::bind(world, clock, product, world.find(20), fixture::right, 1, world.find(70));
	auto fast = BehaviorSequence::bind(world, clock, product, world.find(70), fixture::left, 2);
	if (!slow || !fast || !clock.advance(10) || clock.begin_tick() != 1 ||
			slow->tick() != SequenceStatus::Running || fast->tick() != SequenceStatus::Running ||
			!clock.complete_tick(1) || !world.destroy(world.create(201))) {
		return false;
	}
	const auto changed = donor.capture(clock.completed());
	const auto current_slow = State::capture(*slow);
	const auto current_fast = State::capture(*fast);
	auto expected = base;
	expected.retired_ids = { 201 };
	if (!changed || *changed != expected || !current_slow || !current_fast) {
		return false;
	}

	// Each join creates a fresh receiver. The mixed pair must reach the second
	// actor with a valid first row even though both images reserve one ID.
	return join(registry, product, base, old_slow, old_fast, true) &&
			join(registry, product, *changed, old_slow, old_fast, false) &&
			join(registry, product, *changed, *current_slow, *current_fast, true) &&
			join(registry, product, *changed, *current_slow, old_fast, false);
}

inline bool direct_images() {
	TypeRegistry registry;
	const auto product = fixture::cook(fixture::Shape::Ordered);
	if (!registry.freeze() || !product || !product->get()) {
		return false;
	}
	CheckpointScene scene(registry);
	auto &world = scene.world();
	FixedStep clock(10, 2);
	if (!world.spawn_batch(product->get()->scene)) {
		return false;
	}
	const auto root = world.find(40);
	const auto original = world.local_position(root);
	auto fast = BehaviorSequence::bind(world, clock, *product, world.find(70), fixture::left, 2);
	auto slow = BehaviorSequence::bind(world, clock, *product, world.find(20), fixture::right, 1, world.find(70));
	if (!original || !fast || !slow || !clock.advance(10) || clock.begin_tick() != 1 ||
			slow->tick() != SequenceStatus::Running || fast->tick() != SequenceStatus::Running ||
			!clock.complete_tick(1) || !world.destroy(world.create(200))) {
		return false;
	}
	const auto base = scene.capture(clock.completed());
	auto first = State::capture(*fast);
	const auto second = State::capture(*fast);
	const auto sibling = State::capture(*slow);
	if (!base || base->records != product->get()->scene || base->retired_ids != std::vector<StableId>{ 200 } ||
			!first || !second || !sibling || !Probe::independent(*first, *second, *base) ||
			!Probe::independent(*sibling, *second, *base)) {
		return false;
	}
	const auto weak = Probe::witness(*first);
	{
		const auto copy = *first;
		first.reset();
		if (weak.expired() || copy.tick() != 1) {
			return false;
		}
	}
	if (!weak.expired() || Probe::witness(*second).expired()) {
		return false;
	}

	if (!reservation_receivers(registry, *product, *base, *sibling, *second)) {
		return false;
	}

	// Same product, epoch and completed tick. Only the root translation changes.
	const Vec3 shifted{ 7, 3, -2 };
	if (!world.apply_root_translations({ { 40, root, shifted } })) {
		return false;
	}
	const auto moved = scene.capture(clock.completed());
	const auto moved_fast = State::capture(*fast);
	auto expected_move = *base;
	for (auto &row : expected_move.records) {
		if (row.id == 40) {
			row.local = shifted;
		}
	}
	if (!moved || !moved_fast || *moved != expected_move || *moved == *base ||
			!world.apply_root_translations({ { 40, root, *original } }) || !world.destroy(world.create(201))) {
		return false;
	}
	const auto retired = scene.capture(clock.completed());
	const auto retired_fast = State::capture(*fast);
	auto expected_retired = *base;
	expected_retired.retired_ids.push_back(201);
	if (!retired || !retired_fast || *retired != expected_retired) {
		return false;
	}
	// A same-length substitution also defeats a reservation-count-only check.
	auto substituted = *base;
	substituted.retired_ids = { 201 };
	return direct_resume(*product, *base, *second, true) &&
			direct_resume(*product, *moved, *moved_fast, true) &&
			direct_resume(*product, *retired, *retired_fast, true) &&
			direct_resume(*product, *base, *moved_fast, false) &&
			direct_resume(*product, *base, *retired_fast, false) &&
			direct_resume(*product, substituted, *second, false) &&
			join(registry, *product, *base, *sibling, *second, true) &&
			join(registry, *product, *base, *sibling, *moved_fast, false) &&
			join(registry, *product, *base, *sibling, *retired_fast, false) &&
			join(registry, *product, *moved, *sibling, *second, false);
}

} // namespace native_world_test::sequence_sharing_cases
} // namespace egp

inline bool run_sequence_sharing_cases() {
	namespace cases = egp::native_world_test::sequence_sharing_cases;
	return cases::fork_lifetime() && cases::direct_images();
}
