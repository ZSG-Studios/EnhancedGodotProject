#pragma once

#include "core/egp_world/presentation.h"
#include "core/egp_world/session_host.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <thread>
#include <utility>
#include <vector>

#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
namespace egp::native_world_test::host_terminal {

struct ProducerFailure {};

struct Witness {
	unsigned calls = 0;
	std::thread::id worker;
	bool valid = true;

	void record(const Snapshot &rows, const Snapshot &initial, const Snapshot &detached) {
		++calls;
		const auto current = std::this_thread::get_id();
		if (calls == 1) {
			worker = current;
		}
		valid = valid && current == worker && rows == (calls == 1 ? initial : detached);
	}
};

struct Held {
	std::shared_ptr<const SessionSample> sample;
	std::shared_ptr<const PresentationFrame> frame;
};

inline bool exercise(std::size_t workers, bool fail, Held &held) {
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
	const Snapshot initial{ { *root, 0, { 2, 0, 0 } }, { *child, *root, { 0, 3, 0 } } };
	const Snapshot detached{ { *root, 0, { 2, 0, 0 } }, { *child, 0, { 0, 3, 0 } } };
	const std::vector<Event> first_events{ { EventKind::Created, *root, 0 }, { EventKind::Created, *child, *root },
		{ EventKind::Reparented, *child, 0 } };
	const auto owner = std::this_thread::get_id();
	std::array<Witness, 2> producers{};
	bool reached_throw = false;
	unsigned publishes = 0;
	bool published_rows = true;
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.systems = {
		{ { Phase::Simulate, 1, [&](const Snapshot &rows) -> Commands {
				producers[0].record(rows, initial, detached);
				if (fail && producers[0].calls == 2) {
					reached_throw = true;
					throw ProducerFailure{};
				}
				return {};
			} }, {}, {}, {} },
		{ { Phase::Simulate, 2, [&](const Snapshot &rows) {
				producers[1].record(rows, initial, detached);
				const StableId parent = producers[1].calls == 1 ? 0 : *root;
				return Commands{ Reparent{ *child, parent, Preserve::Local } };
			} }, {}, {}, {} },
		{ { Phase::Publish, 3, [&](const Snapshot &rows) {
				++publishes;
				published_rows = published_rows && rows == (publishes == 1 ? detached : initial);
				return Commands{};
			} }, {}, {}, {} },
	};
	const auto workers_seen = [&](unsigned count) {
		for (const auto &producer : producers) {
			if (!producer.valid || producer.calls != count || producer.worker == owner || producer.worker == std::thread::id{}) {
				return false;
			}
		}
		return (producers[0].worker == producers[1].worker) == (workers == 1);
	};
	std::uint64_t hash = 0;
	const auto retained = [&] {
		if (!held.sample || !held.frame) {
			return false;
		}
		const auto &sample = *held.sample;
		const auto &frame = *held.frame;
		const auto &result = sample.outcome;
		const auto pose = frame.transforms.find(*child);
		return sample.epoch && sample.update_id == 1 && sample.records == detached && sample.events == first_events &&
				result.scheduled == 2 && result.completed == 1 && result.outstanding == 1 && result.remainder == 5 &&
				result.state_hash == hash && frame.epoch == sample.epoch && frame.tick == 1 && frame.alpha == 1.0 &&
				frame.delta.reset() && pose != frame.transforms.end() && pose->second.origin == Vec3{ 0, 3, 0 };
	};
	{
		SessionHost host;
		if (!host.start(draft, key, std::move(config), 100)) {
			return false;
		}
		const auto before = host.outcome();
		if (!before || !host.outer_update(125) || host.last_update() != 1 || !workers_seen(1) ||
				publishes != 1 || !published_rows || reached_throw) {
			return false;
		}
		held.sample = host.latest();
		const auto first = host.outcome();
		if (!first || !held.sample || first->state_hash == before->state_hash) {
			return false;
		}
		hash = first->state_hash;
		{
			const std::vector<LocalBasis> bases;
			held.frame = extract_presentation({ held.sample->records, bases, held.sample->epoch, held.sample->outcome.completed });
		}
		if (!retained() || host.outer_update(125) != !fail || host.last_update() != 2 ||
				!workers_seen(2) || reached_throw != fail || !published_rows || publishes != (fail ? 1u : 2u)) {
			return false;
		}
		const auto closed = [&] {
			return !host.running() && !host.latest() && !host.outcome() && host.last_update() == 2;
		};
		if (fail) {
			if (!closed()) {
				return false;
			}
		} else {
			const auto second = host.latest();
			const auto live = host.outcome();
			auto events = first_events;
			events.push_back({ EventKind::Reparented, *child, *root });
			if (!host.running() || !live || !second || second->update_id != 2 || second->epoch != held.sample->epoch ||
					second->records != initial || second->events != events || second->outcome.state_hash != before->state_hash ||
					live->state_hash != before->state_hash || live->scheduled != 2 || live->completed != 2 ||
					live->outstanding != 0 || live->remainder != 5) {
				return false;
			}
			host.stop();
		}
		if (!closed() || host.outer_update(125) || host.outer_update(135) || host.start(draft, key, {}, 135) || !closed()) {
			return false;
		}
		host.stop();
		host.stop();
		if (!closed() || !retained()) {
			return false;
		}
	}
	return retained() && workers_seen(2) && publishes == (fail ? 1u : 2u) && published_rows;
}

} // namespace egp::native_world_test::host_terminal
#endif

inline bool run_session_host_terminal_cases() {
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	namespace cases = egp::native_world_test::host_terminal;
	std::array<cases::Held, 4> traces{};
	const bool serial = cases::exercise(1, false, traces[0]);
	const bool serial_failure = cases::exercise(1, true, traces[1]);
	const bool parallel = cases::exercise(2, false, traces[2]);
	const bool parallel_failure = cases::exercise(2, true, traces[3]);
	if (!serial || !serial_failure || !parallel || !parallel_failure) {
		return false;
	}
	const auto &first = *traces[0].sample;
	for (const auto &trace : traces) {
		if (trace.sample->records != first.records || trace.sample->events != first.events ||
				trace.sample->outcome.state_hash != first.outcome.state_hash) {
			return false;
		}
	}
	return true;
#else
	// An exception-disabled build cannot establish this contract.
	return false;
#endif
}
