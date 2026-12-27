#pragma once

#include "core/egp_world/session_host.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::session_host_cases {

using Sample = std::shared_ptr<const SessionSample>;
using Trace = std::array<Sample, 3>;

inline bool same(const StandaloneOutcome &a, const StandaloneOutcome &b) {
	return a.scheduled == b.scheduled && a.completed == b.completed && a.outstanding == b.outstanding &&
			a.remainder == b.remainder && a.state_hash == b.state_hash;
}

inline bool exercise(std::size_t workers, Trace &trace) {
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

	const auto coordinator = std::this_thread::get_id();
	std::array<std::thread::id, 2> threads{};
	std::array<unsigned, 2> calls{};
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.systems = {
		{ { Phase::Prepare, 1, [&](const Snapshot &) {
				threads[0] = std::this_thread::get_id();
				++calls[0];
				return Commands{};
			} }, {}, {}, {} },
		{ { Phase::Prepare, 2, [&](const Snapshot &) {
				threads[1] = std::this_thread::get_id();
				++calls[1];
				return Commands{};
			} }, {}, {}, {} },
		{ { Phase::Simulate, 3, [parent = *root, id = *child](const Snapshot &rows) {
				const StableId next = rows.at(1).parent ? 0 : parent;
				return Commands{ Reparent{ id, next, Preserve::Local } };
			} }, {}, {}, {} },
	};

	std::uint64_t initial_hash = 0;
	{
		SessionHost host;
		if (!host.start(draft, key, std::move(config), 100)) {
			return false;
		}
		const auto initial = host.outcome();
		if (!initial) {
			return false;
		}
		initial_hash = initial->state_hash;
		const auto at = [&](std::uint64_t id, const StandaloneOutcome &expected, const Sample &sample) {
			const auto current = host.outcome();
			return host.running() && host.last_update() == id && current && same(*current, expected) &&
					host.latest() == sample && calls[0] == expected.completed && calls[1] == expected.completed;
		};
		const StandaloneOutcome cold{ 0, 0, 0, 0, initial_hash };
		if (!at(0, cold, {}) || host.outer_update(99) || !at(0, cold, {}) ||
				!host.outer_update(104) || !at(1, { 0, 0, 0, 4, initial_hash }, {})) {
			return false;
		}

		// The first 135 charges 31 units. Equal timestamps then drain one owed tick each.
		for (std::size_t i = 0; i < trace.size(); ++i) {
			if (!host.outer_update(135)) {
				return false;
			}
			trace[i] = host.latest();
			const auto &sample = trace[i];
			const auto id = i + 2;
			if (!sample || sample->update_id != id || !sample->epoch || sample->epoch != trace[0]->epoch ||
					threads[0] == coordinator || threads[1] == coordinator || threads[0] == std::thread::id{} ||
					threads[1] == std::thread::id{} || (threads[0] == threads[1]) != (workers == 1)) {
				return false;
			}
			const StandaloneOutcome expected{ 3, i + 1, 2 - i, 5, sample->outcome.state_hash };
			if (!same(sample->outcome, expected) || !at(id, expected, sample)) {
				return false;
			}
			// Idle and modal redraw consumers only read the last publication, even with debt.
			const auto idle = host.latest();
			const auto modal = host.latest();
			if (idle != sample || modal != idle || !at(id, expected, sample) ||
					host.outer_update(134) || !at(id, expected, sample)) {
				return false;
			}
		}
		const auto &last = trace.back();
		if (!host.outer_update(135) || !at(5, last->outcome, last) ||
				!host.outer_update(139) || !at(6, { 3, 3, 0, 9, last->outcome.state_hash }, last)) {
			return false;
		}
		host.stop();
		host.stop();
		if (host.running() || host.latest() || host.outcome() || host.outer_update(149) || host.last_update() != 6) {
			return false;
		}
	}

	// Recheck every owned publication after the host and its worker pool have gone away.
	std::vector<Event> journal{ { EventKind::Created, *root, 0 }, { EventKind::Created, *child, *root } };
	for (std::size_t i = 0; i < trace.size(); ++i) {
		const StableId parent = i == 1 ? *root : 0;
		journal.push_back({ EventKind::Reparented, *child, parent });
		const Snapshot rows{ { *root, 0, { 2, 0, 0 } }, { *child, parent, { 0, 3, 0 } } };
		const auto &sample = *trace[i];
		if (sample.update_id != i + 2 || sample.records != rows || sample.events != journal ||
				!same(sample.outcome, { 3, i + 1, 2 - i, 5, i == 1 ? initial_hash : trace[0]->outcome.state_hash })) {
			return false;
		}
	}
	return trace[0]->outcome.state_hash != initial_hash;
}

} // namespace egp::native_world_test::session_host_cases

inline bool run_session_host_cases() {
	namespace cases = egp::native_world_test::session_host_cases;
	cases::Trace serial{}, parallel{};
	if (!cases::exercise(1, serial) || !cases::exercise(2, parallel)) {
		return false;
	}
	for (std::size_t i = 0; i < serial.size(); ++i) {
		if (serial[i]->update_id != parallel[i]->update_id || serial[i]->epoch == parallel[i]->epoch ||
				!cases::same(serial[i]->outcome, parallel[i]->outcome) ||
				serial[i]->records != parallel[i]->records || serial[i]->events != parallel[i]->events) {
			return false;
		}
	}
	return true;
}
