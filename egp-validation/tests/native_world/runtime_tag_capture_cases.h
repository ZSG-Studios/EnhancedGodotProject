#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/world_runtime.h"

#include <cstddef>
#include <iostream>
#include <utility>

namespace egp::native_world_test::runtime_tag_capture {

inline bool check(bool passed, const char *message) {
	if (!passed) {
		std::cerr << "native_world runtime tag capture: " << message << '\n';
	}
	return passed;
}

inline RuntimeConfig scene_config(std::size_t workers) {
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 1;
	config.scene = { { 10, 0, { 2, 0, 0 } }, { 20, 0, { 0, 3, 0 } } };
	return config;
}

inline bool completed_capture(std::size_t workers) {
	auto config = scene_config(workers);
	const TagId shared{ 41 }, empty{ 42 }, removed{ 43 };
	config.tags = RuntimeTags{
		{ { removed, empty, shared }, 3 },
		{ { shared, 20 }, { removed, 20 }, { shared, 10 } },
	};
	config.systems = {
		{ { Phase::Prepare, 1, [](const Snapshot &snapshot) {
			return snapshot.size() == 2 ? Commands{ Destroy{ 20 } } : Commands{};
		} }, {}, {}, {} },
	};

	const WorldCheckpoint initial{
		0, config.scene, {}, {}, TagSnapshot{ { shared, { 10, 20 } }, { empty, {} }, { removed, { 20 } } },
	};
	const WorldCheckpoint final{
		2, { config.scene.front() }, {}, { 20 }, TagSnapshot{ { shared, { 10 } }, { empty, {} }, { removed, {} } },
	};
	WorldRuntime runtime;
	if (!check(runtime.start(std::move(config)), "start the configured capture fixture")) {
		return false;
	}
	const auto first = capture_runtime_checkpoint(runtime);
	if (!check(runtime.advance(20) && runtime.clock()->completed() == 1 &&
					runtime.clock()->outstanding() == 1,
				"complete the first tick with one tick of debt")) {
		return false;
	}
	auto at_barrier = final;
	at_barrier.tick = 1;
	const auto first_barrier = capture_runtime_checkpoint(runtime);
	if (!check(runtime.advance(0) && runtime.clock()->completed() == 2 &&
					runtime.clock()->outstanding() == 0,
				"drain the remaining tick without advancing elapsed time")) {
		return false;
	}
	const auto saved = capture_runtime_checkpoint(runtime);
	runtime.stop();
	const bool final_passed = check(saved == final,
			"final checkpoint retains canonical live membership and both empty declarations");
	const bool earlier_passed = check(first == initial && first_barrier == at_barrier,
			"owned earlier captures preserve their membership and the completed tick despite batch debt");
	const bool stopped_passed = check(!capture_runtime_checkpoint(runtime),
			"stopped runtime does not publish another checkpoint");
	return final_passed && earlier_passed && stopped_passed;
}

inline bool policy_presence() {
	bool passed = true;
	for (bool configured : { false, true }) {
		auto config = scene_config(1);
		if (configured) {
			config.tags = RuntimeTags{};
		}
		WorldRuntime runtime;
		if (!check(runtime.start(std::move(config)) && runtime.advance(10),
					"advance the empty-policy control to a completed tick")) {
			passed = false;
			continue;
		}
		const auto saved = capture_runtime_checkpoint(runtime);
		passed = check(saved && saved->tick == 1 && saved->tags.has_value() == configured &&
						(!configured || saved->tags->empty()),
					configured ? "configured zero declarations capture an engaged empty snapshot"
							   : "no tag policy captures a disengaged snapshot") && passed;
	}
	return passed;
}

inline bool rejects_partial_tick() {
	auto config = scene_config(2);
	const TagId tag{ 41 };
	config.tags = RuntimeTags{ { { tag }, 1 }, { { tag, 10 } } };
	bool observed_earlier_commit = false;
	config.systems = {
		{ { Phase::Prepare, 1, [](const Snapshot &) {
			return Commands{ Destroy{ 20 } };
		} }, {}, {}, {} },
		{ { Phase::Decide, 2, [&](const Snapshot &snapshot) {
			observed_earlier_commit = snapshot.size() == 1 && snapshot.front().id == 10;
			return Commands{ Destroy{ 999 } };
		} }, {}, {}, { 1 } },
	};

	WorldRuntime runtime;
	if (!check(runtime.start(std::move(config)), "start the partial-tick capture control")) {
		return false;
	}
	const bool advanced = runtime.advance(10);
	return check(!advanced && observed_earlier_commit && !runtime.running() &&
					!capture_runtime_checkpoint(runtime),
				"reject capture after a later stage fails following an earlier stage commit");
}

} // namespace egp::native_world_test::runtime_tag_capture

inline bool run_runtime_tag_capture_cases() {
	using namespace egp::native_world_test::runtime_tag_capture;
	const bool serial = completed_capture(1);
	const bool parallel = completed_capture(2);
	const bool presence = policy_presence();
	const bool partial = rejects_partial_tick();
	return serial && parallel && presence && partial;
}
