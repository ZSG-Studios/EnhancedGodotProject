#pragma once

#include "hearing_feed_cases.h"
#include "sequence_capture_cases.h"
#include "core/egp_world/restored_hearing.h"

#include <algorithm>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::restored_hearing_cases {

namespace capture = sequence_capture_cases;
namespace live = standalone_sequence_cases;
using hearing_feed_cases::expected;

struct Actors {
	Handle slow;
	Handle fast;
	Handle root;

	explicit Actors(const World &world) : slow(world.find(20)), fast(world.find(70)), root(world.find(40)) {}

	std::vector<HearingListener> listeners() const {
		return { { 20, slow, 7, 2, 1 }, { 70, fast, 7, 2, 1 } };
	}
};

inline bool same(const RestoredSequence &view, StableId id, Handle current, const SequenceObservation &donor) {
	const auto row = view.sequence(id);
	return row && row->actor == current && current.epoch != donor.actor.epoch &&
			row->status == donor.status && row->last_tick == donor.last_tick && row->trace == donor.trace;
}

inline bool closed(RestoredRuntime &runtime) {
	return !runtime.running() && !runtime.world() && !runtime.components() && !runtime.tags() &&
			!runtime.capture() && !runtime.advance(10) && runtime.clock().completed() == 1;
}

inline bool invalid_cursor(TypeRegistry &registry, const SequenceCapture &image) {
	auto receiver = RestoredRuntime::from_checkpoint(registry, image.checkpoint(), image.duration(),
			image.max_ticks_per_batch(), 2, capture::systems(live::Route::Normal), image.policy());
	if (!receiver || !receiver->world() || receiver->capture() != image.checkpoint()) {
		return false;
	}
	const Actors actors(*receiver->world());
	// Listener preflight ends at 20. Actor 70 still needs independent cursor
	// validation even though both continuations share the same captured image.
	const std::vector<HearingListener> listeners{ { 20, actors.slow, 7, 2, 1 } };
	auto rows = image.rows();
	if (rows.size() != 2 || rows[0].actor != 20 || rows[0].state.next != 1 ||
			rows[1].actor != 70 || rows[1].state.next != 2) {
		return false;
	}
	rows[1].state.next = 3;
	const auto rejected = RestoredSequence::attach_with_hearing(*receiver, image.product(), rows, listeners, 1);
	return !rejected && receiver->clock().begun() == 1 && closed(*receiver) &&
			!RestoredSequence::attach_with_hearing(*receiver, image.product(), image.rows(), listeners, 1) &&
			!RestoredSequence::attach(*receiver, image.product(), image.rows());
}

inline bool failed_dispatch(TypeRegistry &registry, const SequenceCapture &image) {
	auto receiver = RestoredRuntime::from_checkpoint(registry, image.checkpoint(), image.duration(),
			image.max_ticks_per_batch(), 2, capture::systems(live::Route::Fail), image.policy());
	if (!receiver || !receiver->world() || receiver->capture() != image.checkpoint() ||
			receiver->world()->size() != 4 || !receiver->world()->alive(receiver->world()->find(103))) {
		return false;
	}
	const Actors actors(*receiver->world());
	const auto installed = RestoredSequence::attach_with_hearing(*receiver, image.product(), image.rows(), actors.listeners(), 2);
	if (!installed || installed->feed.completed()) {
		return false;
	}
	const auto feed = installed->feed;
	const auto view = installed->sequences;
	const auto prior = view.sequence(70);
	const std::vector<HearingPulse> pulses{ { 2, 13, 40, actors.root, 7 } };
	if (!prior || prior->actor != actors.fast || prior->status != SequenceStatus::Running ||
			prior->last_tick != 1 || !view.sequence(20) || !feed.stage(pulses)) {
		return false;
	}
	// Route::Fail tries to spawn the already live marker 103. Observe
	// expiration while the failed runtime and both observer copies still exist.
	return !receiver->advance(10) && receiver->clock().begun() == 2 && closed(*receiver) &&
			!installed->feed.completed() && !feed.completed() && !feed.stage(pulses) &&
			!installed->sequences.sequence(20) && !view.sequence(70) &&
			prior->trace == live::Trace(live::fast.begin(), live::fast.begin() + 2);
}

inline bool refusals(const SequenceCapture &image) {
	TypeRegistry registry;
	return registry.register_type(capture::marker) == RegistrationResult::Added &&
			registry.register_type(capture::unused) == RegistrationResult::Added && registry.freeze() &&
			std::ranges::equal(registry.view(), image.schema()) && invalid_cursor(registry, image) &&
			failed_dispatch(registry, image);
}

inline bool retry_and_isolation(const SequenceCapture &image) {
	TypeRegistry schema;
	if (schema.register_type(capture::marker) != RegistrationResult::Added ||
			schema.register_type(capture::unused) != RegistrationResult::Added || !schema.freeze() ||
			!std::ranges::equal(schema.view(), image.schema())) {
		return false;
	}
	const auto make = [&](std::vector<TickSystem> jobs) {
		return RestoredRuntime::from_checkpoint(schema, image.checkpoint(), image.duration(),
				image.max_ticks_per_batch(), 2, std::move(jobs), image.policy());
	};
	auto jobs = capture::systems(live::Route::Normal);
	jobs.push_back({ Phase::Finish, 3, [](const TickInput &input) {
		return input.tick == 3 ? Commands{ Destroy{ 999 } } : Commands{};
	}, {}, {}, {} });
	auto failing = make(std::move(jobs));
	auto sibling = make(capture::systems(live::Route::Normal));
	if (!failing || !sibling || !failing->world() || !sibling->world() ||
			failing->capture() != image.checkpoint() || sibling->capture() != image.checkpoint()) {
		return false;
	}
	const Actors x(*failing->world()), y(*sibling->world());
	const std::vector<HearingListener> local{ { 20, x.slow, 7, 2, 1 } };
	const std::vector<HearingListener> foreign{ { 20, y.slow, 7, 2, 1 } };
	const auto attach = [&](RestoredRuntime &target, const std::vector<HearingListener> &policy) {
		return RestoredSequence::attach_with_hearing(target, image.product(), image.rows(), policy, 1);
	};
	// The same listener declaration is valid only in its own receiver.
	if (!failing->world()->alive(x.slow) || !sibling->world()->alive(y.slow) || x.slow.epoch == y.slow.epoch ||
			attach(*failing, foreign) || !failing->running() || failing->capture() != image.checkpoint() ||
			failing->clock().begun() != 1 || failing->clock().completed() != 1 ||
			failing->world()->find(20) != x.slow) {
		return false;
	}
	const auto retried = attach(*failing, local);
	const auto independent = attach(*sibling, foreign);
	if (!retried || !independent || !retried->sequences.sequence(20) || !retried->sequences.sequence(70) ||
			retried->feed.completed() || independent->feed.completed()) {
		return false;
	}
	const auto failed_view = *retried;
	const auto survivor = *independent;
	const auto pulse = [](const Actors &actors, FixedStep::Count tick) {
		return std::vector<HearingPulse>{ { tick, tick + 20, 40, actors.root, 7 } };
	};
	const auto heard = [&](const Actors &actors, FixedStep::Count tick) {
		return hearing_feed_cases::Rows{ { tick, 20, actors.slow, HearingStatus::Hit, 1, pulse(actors, tick).front() } };
	};
	// Duplicate installation must leave the original reservation intact.
	if (!failed_view.feed.stage(pulse(x, 2)) || attach(*failing, local) || !survivor.feed.stage(pulse(y, 2)) ||
			!failing->advance(10) || !sibling->advance(10)) {
		return false;
	}
	const auto sample = failed_view.feed.completed();
	const auto first = failed_view.sequences.sequence(20);
	const auto second = failed_view.sequences.sequence(70);
	const auto checkpoint = sibling->capture();
	const auto intact = [&] {
		return sibling->capture() == checkpoint && survivor.feed.completed() == heard(y, 2) &&
				same(survivor.sequences, 20, y.slow, *first) && same(survivor.sequences, 70, y.fast, *second);
	};
	if (!first || !second || first->actor != x.slow || second->actor != x.fast ||
			first->last_tick != 2 || second->last_tick != 2 || first->status != SequenceStatus::Running ||
			second->status != SequenceStatus::Running || sample != heard(x, 2) || !checkpoint || checkpoint->tick != 2 ||
			!intact() || !failed_view.feed.stage(pulse(x, 3)) || !survivor.feed.stage(pulse(y, 3))) {
		return false;
	}
	// Leave the failed receiver allocated. A refused stage alone could also
	// mean an occupied slot, so check both previously readable sequence views.
	if (failing->advance(10) || failing->clock().begun() != 3 || failing->clock().completed() != 2 ||
			failing->running() || failing->world() || failing->components() || failing->tags() || failing->capture() ||
			failing->advance(10) || failed_view.feed.completed() || failed_view.feed.stage(pulse(x, 3)) ||
			failed_view.sequences.sequence(20) || failed_view.sequences.sequence(70) ||
			retried->feed.completed() || retried->sequences.sequence(20) || !intact()) {
		return false;
	}
	return sample == heard(x, 2) && first->trace == live::Trace(live::slow.begin(), live::slow.begin() + 2) &&
			second->trace == live::Trace(live::fast.begin(), live::fast.begin() + 6) &&
			sibling->advance(10) && sibling->clock().completed() == 3 && survivor.feed.completed() == heard(y, 3);
}

inline bool fork() {
	std::optional<HearingFeed> expired;
	std::optional<Actors> old;
	std::optional<SequenceObservation> slow, fast;
	std::optional<hearing_feed_cases::Rows> retained;
	auto saved = [&]() -> std::optional<SequenceCapture> {
		Standalone donor;
		const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);
		auto config = live::settings(1, live::Route::Normal);
		config.types = { capture::unused, capture::marker };
		config.components = { { 20, capture::marker.id, StableId{ 212 }, ComponentSwitch{ false } } };
		config.tags = RuntimeTags{ { { capture::marked, capture::empty_tag }, 4 },
			{ { capture::marked, 70 }, { capture::marked, 20 } } };
		if (!product || !donor.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 70 } }) ||
				!donor.world()) {
			return {};
		}
		old.emplace(*donor.world());
		expired = donor.attach_hearing(old->listeners(), 2);
		const std::vector<HearingPulse> first{ { 1, 8, 40, old->root, 7 } };
		const std::vector<HearingPulse> pending{ { 2, 9, 40, old->root, 7 } };
		if (!expired || !expired->stage(first) || !donor.advance(10) || !live::committed(donor, 1) ||
				expired->completed() != expected(1, old->slow, old->fast, 1, first.front()) || !expired->stage(pending)) {
			return {};
		}
		auto image = donor.capture_sequences();
		if (!image || image->checkpoint().tick != 1 || image->rows().size() != 2 ||
				!donor.advance(10) || !live::committed(donor, 2)) {
			return {};
		}
		retained = expired->completed();
		slow = donor.sequence(20);
		fast = donor.sequence(70);
		return image;
	}();
	if (!saved || !old || !expired || expired->completed() || expired->stage({}) ||
			retained != expected(2, old->slow, old->fast, 1, HearingPulse{ 2, 9, 40, old->root, 7 }) ||
			!slow || !fast || slow->last_tick != 2 || fast->last_tick != 2 ||
			slow->status != SequenceStatus::Running || fast->status != SequenceStatus::Running) {
		return false;
	}

	if (!refusals(*saved)) {
		return false;
	}

	if (!retry_and_isolation(*saved)) {
		return false;
	}

	TypeRegistry types;
	if (types.register_type(capture::marker) != RegistrationResult::Added ||
			types.register_type(capture::unused) != RegistrationResult::Added || !types.freeze() ||
			!std::ranges::equal(types.view(), saved->schema())) {
		return false;
	}
	const auto restore = [&] {
		return RestoredRuntime::from_checkpoint(types, saved->checkpoint(), saved->duration(),
				saved->max_ticks_per_batch(), 2, capture::systems(live::Route::Normal), saved->policy());
	};
	auto a = restore();
	auto b = restore();
	if (!a || !b || !a->world() || !b->world() || a->capture() != saved->checkpoint() ||
			b->capture() != saved->checkpoint()) {
		return false;
	}
	const Actors silent(*a->world()), replay(*b->world());
	if (silent.root.epoch == replay.root.epoch || silent.root.epoch == old->root.epoch ||
			replay.root.epoch == old->root.epoch || a->world()->alive(old->slow) || b->world()->alive(old->fast)) {
		return false;
	}
	const auto left = RestoredSequence::attach_with_hearing(*a, saved->product(), saved->rows(), silent.listeners(), 2);
	const auto right = RestoredSequence::attach_with_hearing(*b, saved->product(), saved->rows(), replay.listeners(), 2);
	if (!left || !right || left->feed.completed() || right->feed.completed()) {
		return false;
	}
	saved.reset();
	const std::vector<HearingPulse> stale{ { 2, 9, 40, old->root, 7 } };
	const std::vector<HearingPulse> sibling{ { 2, 9, 40, silent.root, 7 } };
	const std::vector<HearingPulse> fresh{ { 2, 11, 40, replay.root, 7 } };
	if (right->feed.stage(stale) || right->feed.stage(sibling) || !right->feed.stage(fresh) ||
			!a->advance(4) || a->clock().completed() != 1 || a->clock().remainder() != 4 ||
			left->feed.completed() || !a->advance(6) || !b->advance(10) ||
			a->clock().completed() != 2 || b->clock().completed() != 2 ||
			left->feed.completed() != expected(2, silent.slow, silent.fast, 0) ||
			!same(left->sequences, 20, silent.slow, *slow) || !same(left->sequences, 70, silent.fast, *fast) ||
			!same(right->sequences, 20, replay.slow, *slow) || !same(right->sequences, 70, replay.fast, *fast)) {
		return false;
	}
	const auto hit = right->feed.completed();
	const std::vector<HearingPulse> pending{ { 3, 12, 40, replay.root, 7 } };
	if (!right->feed.stage(pending)) {
		return false;
	}
	b.reset();
	return !right->feed.completed() && !right->feed.stage(pending) && !right->sequences.sequence(20) &&
			hit == expected(2, replay.slow, replay.fast, 1, fresh.front()) && !expired->completed() &&
			left->feed.completed() == expected(2, silent.slow, silent.fast, 0);
}

} // namespace egp::native_world_test::restored_hearing_cases

inline bool run_restored_hearing_cases() {
	return egp::native_world_test::restored_hearing_cases::fork();
}
