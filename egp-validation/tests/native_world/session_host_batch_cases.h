#pragma once

#include "core/egp_world/cooked_scene.h"
#include "core/egp_world/session_host_60.h"

#include <array>
#include <atomic>
#include <cstdint>
#include <memory>
#include <utility>
#include <vector>

namespace egp::native_world_test::host_batch {

using Count = FixedStep::Count;
using Batch = std::shared_ptr<const SessionBatch>;
using Trace = std::array<std::shared_ptr<const SessionSample>, 4>;
constexpr Count origin = 900'000, boundary = origin + 66'667;
constexpr StableId root = 71, child = 83;
inline const documents::Key key{ documents::Instance{ 1 }, {}, documents::Object{ 1 } };

inline RuntimeConfig config(std::atomic<unsigned> &calls, Count cap, unsigned fail_at = 0) {
	RuntimeConfig c;
	c.duration = 7; // Only the raw SessionHost control supplies its own duration.
	c.max_ticks_per_batch = cap;
	c.systems = { { { Phase::Simulate, 1, [&calls, fail_at](const Snapshot &rows) {
		if (++calls == fail_at) {
			return Commands{ Destroy{ 999 } };
		}
		return Commands{ Reparent{ child, rows.at(1).parent ? 0 : root, Preserve::Local } };
	} }, {}, {}, {} } };
	return c;
}

inline bool counters(const StandaloneOutcome &value, Count tick) {
	return value.scheduled == 4 && value.completed == tick && value.outstanding == 4 - tick &&
			value.remainder == 1;
}

template <class Host>
inline bool live(const Host &host, Count id, Count tick) {
	const auto value = host.outcome();
	const auto last = host.latest();
	return host.running() && host.last_update() == id && value && counters(*value, tick) && last &&
			last->outcome.state_hash == value->state_hash && counters(last->outcome, tick);
}

inline bool ordinary(const documents::Draft &draft, Trace &trace) {
	std::atomic<unsigned> calls{ 0 };
	SessionHost60 host;
	if (!host.start(draft, key, config(calls, 1)) || !host.begin_us(origin)) {
		return false;
	}
	for (Count id = 1; id <= 4; ++id) {
		if (!host.outer_update_us(boundary) || !live(host, id, id) || calls.load() != id || host.latest_batch()) {
			return false;
		}
		trace[id - 1] = host.latest();
	}
	return true;
}

// Validate all rows again after their host has been destroyed.
inline bool exact(const Trace &trace, const Trace &reference, bool grouped) {
	std::vector<Event> journal{ { EventKind::Created, root, 0 }, { EventKind::Created, child, root } };
	for (Count i = 0; i < 4; ++i) {
		const auto &sample = trace[i];
		const StableId parent = i % 2 ? root : 0;
		journal.push_back({ EventKind::Reparented, child, parent });
		if (!sample || !sample->epoch || sample->epoch != trace.front()->epoch ||
				(grouped && sample->epoch == reference.front()->epoch) ||
				sample->update_id != (grouped ? i / 2 + 1 : i + 1) || !counters(sample->outcome, i + 1) ||
				sample->records != Snapshot{ { root, 0, { 2, 0, 0 } }, { child, parent, { 0, 3, 0 } } } ||
				sample->events != journal || sample->outcome.state_hash != reference[i]->outcome.state_hash) {
			return false;
		}
	}
	return true;
}

template <class Host, class Update>
inline bool admissions(Host &host, Update update, const std::atomic<unsigned> &calls, Batch &first, Batch &second) {
	if (!host.running() || host.last_update() || host.latest() || host.latest_batch() || !update(1)) {
		return false;
	}
	first = host.latest_batch();
	if (!first || first->size() != 2 || first->back() != host.latest() || !live(host, 1, 2) ||
			calls.load() != 2 || !update(2)) {
		return false;
	}
	second = host.latest_batch();
	if (!second || second == first || second->size() != 2 || second->back() != host.latest() ||
			!live(host, 2, 4) || calls.load() != 4 || !update(3)) {
		return false;
	}
	const auto empty = host.latest_batch();
	if (!empty || !empty->empty() || host.latest() != second->back() || !live(host, 3, 4) || calls.load() != 4) {
		return false;
	}
	host.stop();
	return !host.running() && !host.latest_batch() && !host.latest() && !host.outcome() && host.last_update() == 3;
}

inline bool paired(const documents::Draft &draft, const documents::CookedScene &product,
		const Trace &reference, bool cooked, bool pause, bool raw) {
	Batch first, second;
	std::atomic<unsigned> calls{ 0 };
	if (raw) {
		SessionHost host;
		auto c = config(calls, 2);
		c.duration = 50'000;
		if (!(cooked ? host.start_cooked_batch(product, std::move(c), origin)
					 : host.start_batch(draft, key, std::move(c), origin)) ||
				host.start_batch(draft, key, config(calls, 2), origin + 1) ||
				!admissions(host, [&](unsigned) { return host.outer_update(origin + 200'001); }, calls, first, second)) {
			return false;
		}
	} else {
		SessionHost60 host;
		if (!(cooked ? host.start_cooked_batch(product, config(calls, 2))
					 : host.start_batch(draft, key, config(calls, 2))) ||
				host.outer_update_us(origin) || !host.begin_us(origin) || host.begin_us(origin + 1)) {
			return false;
		}
		Count now = boundary;
		auto update = [&](unsigned id) {
			if (id == 2) {
				const auto held = host.latest();
				if (host.outer_update_us(now - 1) || host.latest_batch() != first || host.latest() != held ||
						!live(host, 1, 2)) {
					return false;
				}
				if (pause) {
					if (!host.pause_solo_us(now) || host.outer_update_us(now + 250'000) ||
							host.latest_batch() != first || host.latest() != held || !live(host, 1, 2) ||
							!host.resume_solo_us(now + 500'000)) {
						return false;
					}
					now += 500'000;
				}
				if (host.latest_batch() != first || host.latest() != held || !live(host, 1, 2) || calls.load() != 2) {
					return false;
				}
			}
			return host.outer_update_us(now);
		};
		if (!admissions(host, update, calls, first, second)) {
			return false;
		}
	}
	return first->size() == 2 && second->size() == 2 &&
			exact({ first->front(), first->back(), second->front(), second->back() }, reference, true);
}

inline bool failed_prefix(const documents::Draft &draft) {
	std::atomic<unsigned> calls{ 0 };
	SessionHost60 host;
	return host.start_batch(draft, key, config(calls, 2, 2)) && host.begin_us(origin) &&
			!host.outer_update_us(boundary) && calls.load() == 2 && !host.running() &&
			!host.latest_batch() && !host.latest() && !host.outcome() && !host.outer_update_us(boundary) &&
			host.last_update() == 1 && calls.load() == 2;
}

inline bool run() {
	using namespace documents;
	const Pin entry{ Doc{ 1 }, 1 };
	const Key leaf{ key.scene, {}, Object{ 2 } };
	Scene scene{ entry, key.scene, { { entry, {
			{ key.object, {}, { 2, 0, 0 }, "Parent" },
			{ leaf.object, key.object, { 0, 3, 0 }, "Child" } }, {} } },
		SceneRoles{ { { key, "root", SceneNodeRole::scene_root, {} } }, {}, {} } };
	auto draft = Draft::rehydrate(std::move(scene), { { key, root }, { leaf, child } }, {}, 100);
	if (!draft) {
		return false;
	}
	const History history(std::move(*draft));
	const CookSelection selected(history, history.revision(), entry, key.scene, key, root, { { key, root } });
	const auto product = cook_entry(history, selected);
	Trace reference{};
	if (!product || !ordinary(history.current(), reference) || !exact(reference, reference, false)) {
		return false;
	}
	for (bool cooked : { false, true }) {
		if (!paired(history.current(), *product, reference, cooked, false, false) ||
				!paired(history.current(), *product, reference, cooked, true, false) ||
				!paired(history.current(), *product, reference, cooked, false, true)) {
			return false;
		}
	}
	return failed_prefix(history.current());
}

} // namespace egp::native_world_test::host_batch

inline bool run_session_host_batch_cases() {
	return egp::native_world_test::host_batch::run();
}
