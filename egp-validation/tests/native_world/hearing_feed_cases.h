#pragma once

#include "standalone_sequence_cases.h"
#include "core/egp_world/hearing_feed.h"

#include <algorithm>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::hearing_feed_cases {

namespace base = standalone_sequence_cases;
using Status = SequenceStatus;
using Rows = std::vector<HearingObservation>;

inline bool launch(Standalone &session, bool fail) {
	const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.workers = 2;
	config.systems = {
		{ { Phase::Simulate, 1, [fail](const Snapshot &rows) {
			const auto has = [&](StableId id) {
				return std::any_of(rows.begin(), rows.end(), [id](const Record &row) { return row.id == id; });
			};
			if (has(104)) {
				return Commands{};
			}
			if (!has(103)) {
				return Commands{ Spawn{ { { 103, 40, {} } } } };
			}
			return fail ? Commands{ Destroy{ 999 } } : Commands{ Destroy{ 103 }, Spawn{ { { 104, 40, {} } } } };
		} }, {}, {}, {} },
	};
	return product && session.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1 } }) &&
			session.world() && session.cooked_scene() == product->get();
}

inline Rows expected(FixedStep::Count tick, Handle a, Handle b, std::size_t examined,
		std::optional<HearingPulse> hit = {}) {
	const auto status = hit ? HearingStatus::Hit : HearingStatus::Miss;
	return { { tick, 20, a, status, examined, hit }, { tick, 70, b, status, examined, hit } };
}

inline bool failed_start() {
	const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);
	const std::vector<SequenceLimit> valid{ { 70, 2 }, { 20, 1 } };
	Standalone control;
	if (!product || !control.start_cooked_with_sequences(*product, RuntimeConfig{}, valid) || !control.world()) {
		return false;
	}
	const std::vector<HearingListener> request{ { 70, control.world()->find(70), 7, 2, 1 } };
	const auto live = control.attach_hearing(request, 1);
	if (!live || live->completed()) {
		return false;
	}

	// The first player binds privately. The second refuses a zero visit budget.
	auto invalid = valid;
	invalid.back().budget = 0;
	Standalone failed;
	if (failed.start_cooked_with_sequences(*product, RuntimeConfig{}, invalid) || !base::closed(failed)) {
		return false;
	}
	// No handle can be obtained from a closed World. Reuse the control's
	// accepted request and independently require permanent startup closure.
	const auto refused = failed.attach_hearing(request, 1);
	return !refused && !failed.advance(1) && !failed.start_cooked_with_sequences(*product, RuntimeConfig{}, valid) &&
			!failed.attach_hearing(request, 1) && base::closed(failed) &&
			control.advance(1) && live->completed().has_value();
}

inline bool metadata_only() {
	if (!failed_start()) {
		return false;
	}
	Standalone session;
	const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);
	if (!product || !session.start_cooked(*product, RuntimeConfig{}) || !session.world() || !session.role(20)) {
		return false;
	}
	const std::vector<HearingListener> listeners{ { 20, session.world()->find(20), 7, 2, 1 } };
	return !session.sequence(20) && !session.attach_hearing(listeners, 1) && session.advance(1) &&
			session.running() && !session.sequence(20);
}

inline bool late() {
	Standalone session;
	if (!launch(session, false)) {
		return false;
	}
	const auto actor = session.world()->find(20);
	const std::vector<HearingListener> listeners{ { 20, actor, 7, 2, 1 } };
	return session.advance(1) && !session.attach_hearing(listeners, 1) && session.advance(9) &&
			base::at(session, 20, actor, Status::Running, 1, base::Trace(base::slow.begin(), base::slow.begin() + 1));
}

inline bool exercise(bool fail) {
	Standalone session;
	if (!launch(session, fail)) {
		return false;
	}
	const auto a = session.world()->find(20), b = session.world()->find(70), root = session.world()->find(40);
	const std::vector<HearingListener> unbound{ { 40, root, 7, 2, 1 } };
	const std::vector<HearingListener> listeners{ { 20, a, 7, 2, 1 }, { 70, b, 7, 2, 1 } };
	if (!session.world()->alive(root) || session.sequence(40) || session.attach_hearing(unbound, 2)) {
		return false;
	}
	const auto feed = session.attach_hearing(listeners, 2);
	if (!feed || feed->completed() || session.attach_hearing(listeners, 2)) {
		return false;
	}
	const auto copy = *feed;
	const HearingPulse first{ 1, 8, 40, root, 7 };
	const std::vector<HearingPulse> future{ { 2, 1, 40, root, 7 } };
	std::vector<HearingPulse> input{ first };
	if (feed->stage(future) || !feed->stage(input)) {
		return false;
	}
	// Keep the buffer live but change its contents before either advance.
	input.front().category = 6;
	if (copy.stage(input) || !session.advance(4) || copy.completed() || feed->stage(input) ||
			!base::at(session, 20, a, Status::Ready, 0, {}) || !base::at(session, 70, b, Status::Ready, 0, {})) {
		return false;
	}
	const auto partial = session.outcome();
	if (!partial || partial->completed != 0 || partial->remainder != 4 || !session.advance(6) ||
			!base::at(session, 20, a, Status::Running, 1, base::Trace(base::slow.begin(), base::slow.begin() + 1)) ||
			!base::at(session, 70, b, Status::Running, 1, base::Trace(base::fast.begin(), base::fast.begin() + 2))) {
		return false;
	}
	const auto retained = copy.completed();
	const auto old = session.world()->find(103);
	const std::vector<HearingPulse> retiring{ { 2, 9, 103, old, 7 } };
	if (retained != expected(1, a, b, 1, first) || !session.world()->alive(old) || feed->stage(input) ||
			!copy.stage(retiring) || feed->completed() != retained) {
		return false;
	}
	if (fail) {
		return !session.advance(10) && base::closed(session) && !feed->completed() && !copy.completed() &&
				!copy.stage(future) && retained == expected(1, a, b, 1, first);
	}
	if (!session.advance(10) || feed->completed() != expected(2, a, b, 1) ||
			!base::at(session, 20, a, Status::Running, 2, base::Trace(base::slow.begin(), base::slow.begin() + 2)) ||
			!base::at(session, 70, b, Status::Running, 2, base::Trace(base::fast.begin(), base::fast.begin() + 6))) {
		return false;
	}
	const auto replacement = session.world()->find(104);
	if (!session.world()->alive(replacement) || session.world()->alive(old) || old.epoch != replacement.epoch ||
			old.slot != replacement.slot || old.generation == replacement.generation) {
		return false;
	}
	const std::vector<HearingPulse> stale{ { 3, 1, 103, old, 7 } };
	const std::vector<HearingPulse> next{ { 3, 1, 104, replacement, 7 } };
	if (copy.stage(stale) || !feed->stage(next) || !session.advance(20) || copy.completed() != expected(4, a, b, 0) ||
			!base::at(session, 70, b, Status::Succeeded, 3, base::fast) ||
			!base::at(session, 20, a, Status::Running, 4, base::Trace(base::slow.begin(), base::slow.begin() + 6))) {
		return false;
	}
	// Hearing outlives an individual terminal sequence.
	const std::vector<HearingPulse> last{ { 5, 12, 104, replacement, 7 } };
	if (!copy.stage(last) || !session.advance(10) || !base::at(session, 20, a, Status::Succeeded, 5, base::slow) ||
			!base::at(session, 70, b, Status::Succeeded, 3, base::fast)) {
		return false;
	}
	const auto final_rows = feed->completed();
	const std::vector<HearingPulse> pending{ { 6, 1, 104, replacement, 7 } };
	if (!feed->stage(pending)) {
		return false;
	}
	session.stop();
	return base::closed(session) && !copy.stage(pending) && !feed->completed() && !copy.completed() &&
			retained == expected(1, a, b, 1, first) && final_rows == expected(5, a, b, 1, last.front());
}

} // namespace egp::native_world_test::hearing_feed_cases

inline bool run_hearing_feed_cases() {
	namespace cases = egp::native_world_test::hearing_feed_cases;
	return cases::metadata_only() && cases::late() && cases::exercise(false) && cases::exercise(true);
}
