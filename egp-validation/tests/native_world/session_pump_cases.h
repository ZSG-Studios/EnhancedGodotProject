#pragma once

#include "core/egp_world/presentation.h"
#include "core/egp_world/session_pump.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::session_pump_cases {

using Sample = std::shared_ptr<const SessionSample>;
using Frame = std::shared_ptr<const PresentationFrame>;

struct Trace {
	std::array<Sample, 3> samples{};
	std::array<Frame, 3> frames{};
	std::vector<std::uint64_t> draws;
	std::uint64_t initial_hash = 0;
};

inline bool equal(const StandaloneOutcome &a, const StandaloneOutcome &b) {
	return a.scheduled == b.scheduled && a.completed == b.completed && a.outstanding == b.outstanding &&
			a.remainder == b.remainder && a.state_hash == b.state_hash;
}

inline bool retained(const Trace &trace, StableId root, StableId child, bool present) {
	std::vector<Event> journal{ { EventKind::Created, root, 0 }, { EventKind::Created, child, root } };
	for (std::size_t i = 0; i < 3; ++i) {
		const StableId parent = i == 1 ? root : 0;
		journal.push_back({ EventKind::Reparented, child, parent });
		const auto &sample = trace.samples[i];
		const Snapshot expected{ { root, 0, { 2, 0, 0 } }, { child, parent, { 0, 3, 0 } } };
		if (!sample || !sample->epoch || sample->epoch != trace.samples[0]->epoch || sample->update_id != i + 2 ||
				sample->outcome.completed != i + 1 || sample->records != expected || sample->events != journal) {
			return false;
		}
		const auto &frame = trace.frames[i];
		if (bool(frame) != present) {
			return false;
		}
		if (frame) {
			const auto pose = frame->transforms.find(child);
			if (frame->tick != i + 1 || frame->epoch != sample->epoch || frame->alpha != (i ? 0.5 : 1.0) ||
					frame->delta.reset() != (i == 0) || pose == frame->transforms.end() ||
					pose->second.origin != Vec3{ parent ? 2.0 : 0.0, 3, 0 }) {
				return false;
			}
		}
	}
	return trace.samples[0]->outcome.state_hash == trace.samples[2]->outcome.state_hash &&
			trace.samples[1]->outcome.state_hash == trace.initial_hash &&
			trace.samples[0]->outcome.state_hash != trace.initial_hash &&
			(present ? trace.draws == std::vector<std::uint64_t>{ 1, 1, 3 } : trace.draws.empty());
}

inline bool exercise(std::size_t workers, bool present, Trace &trace) {
	const documents::Pin entry{ documents::Doc{ 1 }, 1 };
	const documents::Key key{ documents::Instance{ 1 }, {}, documents::Object{ 1 } };
	const documents::Key leaf{ key.scene, {}, documents::Object{ 2 } };
	const documents::Draft draft(documents::Scene{ entry, key.scene, { { entry,
			{ { key.object, std::nullopt, { 2, 0, 0 }, "Parent" },
					{ leaf.object, key.object, { 0, 3, 0 }, "Child" } }, {} } } });
	const auto root = draft.id(key);
	const auto child = draft.id(leaf);
	if (!root || !child || *root >= *child) {
		return false;
	}
	std::array<std::thread::id, 2> threads{};
	std::vector<Snapshot> simulated, published;
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.systems = {
		{ { Phase::Prepare, 1, [&](const Snapshot &) {
				threads[0] = std::this_thread::get_id();
				return Commands{};
			} }, {}, {}, {} },
		{ { Phase::Prepare, 2, [&](const Snapshot &) {
				threads[1] = std::this_thread::get_id();
				return Commands{};
			} }, {}, {}, {} },
		{ { Phase::Simulate, 3, [&](const Snapshot &rows) {
				simulated.push_back(rows);
				const StableId parent = simulated.size() == 2 ? *root : 0;
				return Commands{ Reparent{ *child, parent, Preserve::Local } };
			} }, {}, {}, {} },
		{ { Phase::Publish, 4, [&](const Snapshot &rows) {
				published.push_back(rows);
				return Commands{};
			} }, {}, {}, {} },
	};
	const Snapshot initial{ { *root, 0, { 2, 0, 0 } }, { *child, *root, { 0, 3, 0 } } };
	const auto coordinator = std::this_thread::get_id();
	{
		SessionPump pump;
		if (!pump.start(draft, key, std::move(config)) || !pump.running() || pump.last_update() || pump.latest()) {
			return false;
		}
		const auto start = pump.outcome();
		if (!start) {
			return false;
		}
		trace.initial_hash = start->state_hash;
		const auto unchanged = [&](std::uint64_t id, const StandaloneOutcome &expected, const Sample &sample) {
			const auto now = pump.outcome();
			return pump.running() && pump.last_update() == id && now && equal(*now, expected) &&
					pump.latest() == sample && simulated.size() == expected.completed && published.size() == expected.completed;
		};
		std::vector<Event> journal{ { EventKind::Created, *root, 0 }, { EventKind::Created, *child, *root } };
		if (!pump.pump(1, 5) || !unchanged(1, { 0, 0, 0, 5, trace.initial_hash }, {})) {
			return false;
		}
		const std::array<FixedStep::Count, 3> elapsed{ 5, 25, 0 };
		const std::vector<LocalBasis> bases;
		for (std::size_t i = 0; i < 3; ++i) {
			const auto id = i + 2;
			if (!pump.pump(id, elapsed[i])) {
				return false;
			}
			const auto sample = pump.latest();
			if (!sample || sample->update_id != id || simulated.size() != i + 1 || published.size() != i + 1 ||
					simulated.back() != (i ? trace.samples[i - 1]->records : initial) || published.back() != sample->records ||
					threads[0] == coordinator || threads[1] == coordinator || threads[0] == std::thread::id{} ||
					threads[1] == std::thread::id{} || (threads[0] == threads[1]) != (workers == 1)) {
				return false;
			}
			const StableId target = i == 1 ? *root : 0;
			journal.push_back({ EventKind::Reparented, *child, target });
			if (sample->events != journal || sample->records != Snapshot{ { *root, 0, { 2, 0, 0 } }, { *child, target, { 0, 3, 0 } } }) {
				return false;
			}
			trace.samples[i] = sample;
			const StandaloneOutcome expected{ i ? 3u : 1u, i + 1, i == 1 ? 1u : 0u, i ? 5u : 0u, sample->outcome.state_hash };
			if (!equal(sample->outcome, expected) || !unchanged(id, expected, sample)) {
				return false;
			}
			if (present) {
				const PresentationInput current{ sample->records, bases, sample->epoch, sample->outcome.completed };
				const auto &prior = trace.samples[i ? i - 1 : 0];
				const PresentationInput previous{ prior->records, bases, prior->epoch, prior->outcome.completed };
				auto &frame = trace.frames[i];
				frame = extract_presentation(current, i ? &previous : nullptr, static_cast<double>(expected.remainder) / 10.0);
				if (!frame) {
					return false;
				}
				// Redraw tick one from the same frame, skip tick two while debt is outstanding.
				const unsigned draws = i == 0 ? 2 : (i == 1 ? 0 : 1);
				for (unsigned n = 0; n < draws; ++n) {
					const auto pose = frame->transforms.find(*child);
					if (pose == frame->transforms.end() || pose->second.origin != Vec3{ 0, 3, 0 }) {
						return false;
					}
					trace.draws.push_back(frame->tick);
					if (!unchanged(id, expected, sample)) {
						return false;
					}
				}
			}
			if (!unchanged(id, expected, sample)) {
				return false;
			}
			if (i == 1 && (pump.pump(3, 25) || !unchanged(id, expected, sample) ||
					pump.pump(3, 0) || !unchanged(id, expected, sample) ||
					pump.pump(2, 5) || !unchanged(id, expected, sample))) {
				return false;
			}
		}
		pump.stop();
		pump.stop();
		if (pump.pump(5, 10) || pump.running() || pump.latest() || pump.outcome()) {
			return false;
		}
	}
	return simulated.size() == 3 && published.size() == 3 && retained(trace, *root, *child, present);
}

inline bool equivalent(const Trace &a, const Trace &b) {
	if (a.initial_hash != b.initial_hash || a.samples[0]->epoch == b.samples[0]->epoch) {
		return false;
	}
	for (std::size_t i = 0; i < 3; ++i) {
		const auto &left = *a.samples[i];
		const auto &right = *b.samples[i];
		if (left.update_id != right.update_id || !equal(left.outcome, right.outcome) ||
				left.records != right.records || left.events != right.events) {
			return false;
		}
	}
	return true;
}

} // namespace egp::native_world_test::session_pump_cases

inline bool run_session_pump_cases() {
	namespace cases = egp::native_world_test::session_pump_cases;
	cases::Trace one, one_present, two, two_present;
	return cases::exercise(1, false, one) && cases::exercise(1, true, one_present) &&
			cases::exercise(2, false, two) && cases::exercise(2, true, two_present) &&
			cases::equivalent(one, one_present) && cases::equivalent(two, two_present) && cases::equivalent(one, two);
}
