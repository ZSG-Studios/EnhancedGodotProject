#pragma once

#include "core/egp_world/session_host_60.h"

#include <array>
#include <atomic>
#include <cstdint>
#include <limits>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::session_host_60_cases {

using Count = FixedStep::Count;
using Sample = std::shared_ptr<const SessionSample>;
using Trace = std::array<Sample, 60>;
constexpr Count maximum = (std::numeric_limits<Count>::max)();

static_assert(SessionHost60::units_per_second == 3'000'000 && SessionHost60::duration == 50'000);

struct Scene {
	const documents::Pin entry{ documents::Doc{ 1 }, 1 };
	const documents::Key key{ documents::Instance{ 1 }, {}, documents::Object{ 1 } };
	const documents::Key leaf{ key.scene, {}, documents::Object{ 2 } };
	const documents::Draft draft{ documents::Scene{ entry, key.scene, { { entry,
			{ { key.object, std::nullopt, { 2, 0, 0 }, "Parent" },
					{ leaf.object, key.object, { 0, 3, 0 }, "Child" } }, {} } } } };
	const StableId root = draft.id(key).value_or(0);
	const StableId child = draft.id(leaf).value_or(0);
};

inline bool counts(const StandaloneOutcome &value, Count scheduled, Count completed, Count remainder) {
	return value.scheduled == scheduled && value.completed == completed &&
			value.outstanding == scheduled - completed && value.remainder == remainder;
}

struct Run {
	std::atomic<unsigned> jobs{ 0 };
	SessionHost60 host;

	bool at(Count id, Count scheduled, Count completed, Count remainder) const {
		const auto value = host.outcome();
		const auto sample = host.latest();
		return host.running() && host.last_update() == id && jobs.load() == completed && value &&
				counts(*value, scheduled, completed, remainder) &&
				(completed ? sample && sample->epoch && sample->update_id == id &&
								counts(sample->outcome, scheduled, completed, remainder) &&
								sample->outcome.state_hash == value->state_hash
						   : !sample);
	}

	bool launch(const Scene &scene, Count origin, unsigned fail_at = 0) {
		RuntimeConfig config;
		config.duration = 7; // The 60 Hz adapter owns the duration.
		config.max_ticks_per_batch = 1;
		config.systems = { { { Phase::Simulate, 1, [counter = &jobs, fail_at, parent = scene.root, id = scene.child](const Snapshot &rows) {
			if (++(*counter) == fail_at) {
				return Commands{ Destroy{ 999 } };
			}
			const StableId next = rows.at(1).parent ? 0 : parent;
			return Commands{ Reparent{ id, next, Preserve::Local } };
		} }, {}, {}, {} } };
		return host.start(scene.draft, scene.key, std::move(config)) && !host.outer_update_us(origin) &&
				host.begin_us(origin) && !host.begin_us(origin + 1) && at(0, 0, 0, 0);
	}
};

inline bool second(const Scene &scene, bool partitioned, Trace &trace) {
	Run run;
	constexpr Count origin = maximum - 1'000'000;
	if (!run.launch(scene, origin)) {
		return false;
	}
	std::vector<Event> journal{ { EventKind::Created, scene.root, 0 }, { EventKind::Created, scene.child, scene.root } };
	for (Count tick = 1; tick <= 60; ++tick) {
		// Ceil each absolute boundary. Deltas repeat 16667, 16667, 16666.
		const Count age = partitioned ? (tick * 50'000 + 2) / 3 : 1'000'000;
		const Count remainder = partitioned ? tick % 3 : 0;
		if (!run.host.outer_update_us(origin + age) || !run.at(tick, partitioned ? tick : 60, tick, remainder)) {
			return false;
		}
		const auto sample = run.host.latest();
		const StableId parent = tick % 2 ? 0 : scene.root;
		journal.push_back({ EventKind::Reparented, scene.child, parent });
		if (sample->events != journal || sample->records != Snapshot{ { scene.root, 0, { 2, 0, 0 } },
					{ scene.child, parent, { 0, 3, 0 } } }) {
			return false;
		}
		trace[tick - 1] = sample;
	}
	if (run.host.outer_update_us(0) || !run.at(60, 60, 60, 0) || run.host.latest() != trace.back()) {
		return false;
	}
	run.host.stop();
	return !run.host.running() && !run.host.outcome() && !run.host.latest() && run.host.last_update() == 60;
}

inline bool compare_seconds(const Scene &scene) {
	Trace uneven{}, jump{};
	if (!second(scene, true, uneven) || !second(scene, false, jump)) {
		return false;
	}
	for (Count i = 0; i < 60; ++i) {
		const auto &a = *uneven[i];
		const auto &b = *jump[i];
		if (a.update_id != i + 1 || b.update_id != i + 1 || a.epoch != uneven.front()->epoch ||
				b.epoch != jump.front()->epoch || a.epoch == b.epoch || a.records != b.records ||
				a.events != b.events || a.outcome.state_hash != b.outcome.state_hash ||
				!counts(a.outcome, i + 1, i + 1, (i + 1) % 3) || !counts(b.outcome, 60, i + 1, 0)) {
			return false;
		}
	}
	return true;
}

inline bool boundaries(const Scene &scene) {
	constexpr Count origin = 18'000'000'000'000'000'000ULL;
	Run run;
	auto &host = run.host;
	if (!run.launch(scene, origin) || host.outer_update_us(origin - 1) ||
			!host.outer_update_us(origin + 16'666) || !run.at(1, 0, 0, 49'998) ||
			!host.outer_update_us(origin + 16'667) || !run.at(2, 1, 1, 1) ||
			!host.outer_update_us(origin + 66'667) || !run.at(3, 4, 2, 1)) {
		return false;
	}
	const auto held = host.latest();
	return !host.outer_update_us(origin + 66'666) && host.latest() == held && run.at(3, 4, 2, 1) &&
			host.outer_update_us(origin + 66'667) && run.at(4, 4, 3, 1) &&
			host.outer_update_us(origin + 66'667) && run.at(5, 4, 4, 1) && counts(held->outcome, 4, 2, 1);
}

inline bool horizon(const Scene &scene) {
	constexpr Count age = maximum / 3;
	constexpr Count scheduled = 368'934'881'474'191ULL;
	Run run;
	auto &host = run.host;
	if (!run.launch(scene, 0) || !host.outer_update_us(age) || !run.at(1, scheduled, 1, 1'615)) {
		return false;
	}
	const auto held = host.latest();
	return !host.outer_update_us(age + 1) && !host.pause_solo_us(age + 1) &&
			host.latest() == held && run.at(1, scheduled, 1, 1'615) &&
			host.outer_update_us(age) && run.at(2, scheduled, 2, 1'615);
}

inline bool pause(const Scene &scene) {
	Run run;
	auto &host = run.host;
	if (!run.launch(scene, 0) || !host.outer_update_us(40'000) || !run.at(1, 2, 1, 20'000)) {
		return false;
	}
	const auto held = host.latest();
	if (!host.pause_solo_us(40'000) || host.pause_solo_us(50'000) || host.outer_update_us(40'000) ||
			host.outer_update_us(9'000'000) || host.resume_solo_us(8'999'999) ||
			!host.resume_solo_us(9'040'000) || host.resume_solo_us(9'050'000) ||
			host.latest() != held || !run.at(1, 2, 1, 20'000) ||
			!host.outer_update_us(9'040'000) || !run.at(2, 2, 2, 20'000) ||
			!host.outer_update_us(9'050'000) || !run.at(3, 3, 3, 0)) {
		return false;
	}
	host.stop();
	Run gap;
	return gap.launch(scene, 0) && gap.host.outer_update_us(10'000) && gap.at(1, 0, 0, 30'000) &&
			gap.host.pause_solo_us(15'000) && gap.host.resume_solo_us(115'000) && gap.at(1, 0, 0, 30'000) &&
			gap.host.outer_update_us(116'667) && gap.at(2, 1, 1, 1);
}

inline bool rejected(const Scene &scene, bool prior) {
	const unsigned failed = prior ? 2u : 1u;
	Sample held;
	std::uint64_t hash = 0;
	{
		Run run;
		auto &host = run.host;
		if (!run.launch(scene, 0, failed)) {
			return false;
		}
		if (prior) {
			if (!host.outer_update_us(16'667) || !run.at(1, 1, 1, 1)) {
				return false;
			}
			held = host.latest();
			hash = held->outcome.state_hash;
		}
		const Count age = prior ? 33'334 : 16'667;
		if (host.outer_update_us(age) || host.running() || host.outcome() || host.latest() ||
				host.last_update() != failed || host.outer_update_us(age) || host.outer_update_us(age + 20'000) ||
				host.begin_us(age) || host.last_update() != failed || run.jobs.load() != failed) {
			return false;
		}
	}
	return !prior || (held && held->epoch && held->update_id == 1 && counts(held->outcome, 1, 1, 1) &&
			held->outcome.state_hash == hash &&
			held->records == Snapshot{ { scene.root, 0, { 2, 0, 0 } }, { scene.child, 0, { 0, 3, 0 } } } &&
			held->events == std::vector<Event>{ { EventKind::Created, scene.root, 0 },
					{ EventKind::Created, scene.child, scene.root }, { EventKind::Reparented, scene.child, 0 } });
}

} // namespace egp::native_world_test::session_host_60_cases

inline bool run_session_host_60_cases() {
	namespace cases = egp::native_world_test::session_host_60_cases;
	const cases::Scene scene;
	if (!scene.root || scene.root >= scene.child || scene.root == 999 || scene.child == 999) {
		return false;
	}
	const bool seconds = cases::compare_seconds(scene);
	const bool split = cases::boundaries(scene);
	const bool maximum_age = cases::horizon(scene);
	const bool solo = cases::pause(scene);
	const bool first_failure = cases::rejected(scene, false);
	const bool retained = cases::rejected(scene, true);
	return seconds && split && maximum_age && solo && first_failure && retained;
}
