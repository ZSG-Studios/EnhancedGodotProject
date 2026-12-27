#pragma once

#include "core/egp_world/sequence_capture.h"
#include "standalone_sequence_cases.h"

#include <vector>

namespace egp::native_world_test::sequence_capture_refusal_cases {

namespace live = standalone_sequence_cases;
using Count = FixedStep::Count;
using Status = SequenceStatus;
using Rows = std::vector<SequenceContinuation>;

// Compare copied observations, never borrowed state across the capture call.
inline bool refused(const Standalone &session, Count tick, Count debt, Count fraction,
		Status fast_status, Status slow_status) {
	const auto fast = session.sequence(70);
	const auto slow = session.sequence(20);
	const auto before = session.outcome();
	if (!fast || !slow || !before || fast->status != fast_status || slow->status != slow_status ||
			!live::committed(session, tick, debt, fraction)) {
		return false;
	}
	const auto rows = session.world()->snapshot();
	if (session.capture_sequences()) {
		return false;
	}
	const auto after = session.outcome();
	return after && after->state_hash == before->state_hash && live::committed(session, tick, debt, fraction) &&
			session.world()->snapshot() == rows &&
			live::at(session, 70, fast->actor, fast->status, fast->last_tick, fast->trace) &&
			live::at(session, 20, slow->actor, slow->status, slow->last_tick, slow->trace);
}

inline bool time_and_shutdown() {
	Standalone session;
	if (!live::launch(session, 1, live::Route::Normal, true) ||
			!refused(session, 0, 0, 0, Status::Ready, Status::Ready) ||
			!session.advance(15) || !refused(session, 1, 0, 5, Status::Running, Status::Running) ||
			!session.advance(5) || !live::committed(session, 2)) {
		return false;
	}
	const auto clean = session.capture_sequences();
	const auto fast = session.sequence(70);
	const auto slow = session.sequence(20);
	if (!clean || clean->checkpoint().tick != 2 || clean->rows().size() != 2 || !fast || !slow) {
		return false;
	}
	session.stop();
	return live::closed(session) && !session.capture_sequences() && !session.advance(10) && live::closed(session) &&
			fast->status == Status::Running && fast->last_tick == 2 &&
			fast->trace == live::Trace(live::fast.begin(), live::fast.begin() + 6) &&
			slow->status == Status::Running && slow->last_tick == 2 &&
			slow->trace == live::Trace(live::slow.begin(), live::slow.begin() + 2) &&
			clean->rows()[0].state.tick() == 2 && clean->rows()[1].state.tick() == 2;
}

inline bool capped_batch(Count fraction) {
	Standalone session;
	// Two ticks fit. Refuse before either player has reached a terminal task.
	if (!live::launch(session, 2, live::Route::Normal, true) || !session.advance(30 + fraction) ||
			!refused(session, 2, 1, fraction, Status::Running, Status::Running) ||
			!session.advance(0) || !live::committed(session, 3, 0, fraction)) {
		return false;
	}
	if (fraction && !session.advance(10 - fraction)) {
		return false;
	}
	const Count tick = fraction ? 4 : 3;
	// Now the clock is clean. A terminal sibling still prevents a partial fork.
	if (!refused(session, tick, 0, 0, Status::Succeeded, Status::Running) ||
			!session.advance((5 - tick) * 10) || !live::committed(session, 5)) {
		return false;
	}
	return live::at(session, 70, session.world()->find(70), Status::Succeeded, 3, live::fast) &&
			live::at(session, 20, session.world()->find(20), Status::Succeeded, 5, live::slow);
}

inline bool incomplete_or_wrong_target() {
	Standalone source;
	TypeRegistry types;
	if (!types.freeze() || !live::launch(source, 1, live::Route::Normal, true) || !source.advance(10)) {
		return false;
	}
	const auto saved = source.capture_sequences();
	if (!saved || saved->checkpoint().tick != 1 || saved->rows().size() != 2 ||
			saved->rows()[0].actor != 20 || saved->rows()[0].target != 70 || saved->rows()[1].actor != 70) {
		return false;
	}
	const auto receive = [&](const WorldCheckpoint &image) {
		return RestoredRuntime::from_checkpoint(types, image, saved->duration(),
				saved->max_ticks_per_batch(), 1, {}, saved->policy());
	};
	const auto rejects = [&](const WorldCheckpoint &image, const Rows &rows) {
		auto runtime = receive(image);
		if (!runtime || runtime->capture() != image || !runtime->world() ||
				!runtime->world()->alive(runtime->world()->find(20)) ||
				!runtime->world()->alive(runtime->world()->find(40)) ||
				!runtime->world()->alive(runtime->world()->find(70))) {
			return false;
		}
		return !RestoredSequence::attach(*runtime, saved->product(), rows) &&
				!runtime->running() && !runtime->world() && !runtime->capture() && !runtime->advance(10);
	};
	// The checkpoint is genuine and complete. Only change copies of the receiver inputs.
	auto wrong = saved->rows();
	wrong[0].target = 40;
	const auto &image = saved->checkpoint();
	if (!rejects(image, { saved->rows()[0] }) || !rejects(image, wrong)) {
		return false;
	}
	// A second clean tick-one checkpoint has both actors but lacks the scheduled marker.
	Standalone other;
	RuntimeConfig idle;
	idle.duration = saved->duration();
	idle.max_ticks_per_batch = saved->max_ticks_per_batch();
	if (!other.start_cooked_with_sequences(saved->product(), idle, { { 70, 2 }, { 20, 1, 70 } }) ||
			!other.advance(10)) {
		return false;
	}
	const auto shorter = other.capture_sequences();
	if (!shorter || shorter->checkpoint().tick != image.tick ||
			shorter->checkpoint().records.size() + 1 != image.records.size() ||
			!rejects(shorter->checkpoint(), saved->rows())) {
		return false;
	}
	auto runtime = receive(image);
	if (!runtime || runtime->capture() != image) {
		return false;
	}
	const auto view = RestoredSequence::attach(*runtime, saved->product(), saved->rows());
	if (!view || !live::committed(source, 1) || !source.advance(10) || !live::committed(source, 2) ||
			!runtime->advance(10) || runtime->clock().completed() != 2) {
		return false;
	}
	const auto equivalent = [&](StableId id) {
		const auto original = source.sequence(id);
		const auto restored = view->sequence(id);
		return original && restored && original->actor != restored->actor &&
				original->status == Status::Running && restored->status == Status::Running &&
				original->last_tick == 2 && restored->last_tick == 2 && original->trace == restored->trace;
	};
	return equivalent(20) && equivalent(70);
}

} // namespace egp::native_world_test::sequence_capture_refusal_cases

inline bool run_sequence_capture_refusal_cases() {
	namespace cases = egp::native_world_test::sequence_capture_refusal_cases;
	const bool timing = cases::time_and_shutdown();
	const bool debt = cases::capped_batch(0);
	const bool combined = cases::capped_batch(5);
	const bool receiver = cases::incomplete_or_wrong_target();
	return timing && debt && combined && receiver;
}
