#include "standalone.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <optional>
#include <thread>
#include <utility>
#include <vector>

namespace {

using namespace egp;

struct Observation {
	std::thread::id worker;
	unsigned calls = 0;
	bool valid = true;
};

struct Result {
	std::uint64_t attached_hash;
	std::uint64_t detached_hash;

	bool operator==(const Result &) const = default;
};

std::optional<Result> run(std::size_t workers) {
	const auto fail = [workers](const char *stage) -> std::optional<Result> {
		std::cerr << "egp_dedicated: FAIL workers=" << workers << " stage=" << stage << '\n';
		return std::nullopt;
	};

	const documents::Pin entry{ documents::Doc{ 1 }, 1 };
	const documents::Instance instance{ 1 };
	const documents::Object parent{ 1 }, child{ 2 };
	const documents::Definition definition{ entry, {
			{ parent, std::nullopt, { 2, 0, 0 }, "Root" },
			{ child, parent, { 0, 3, 0 }, "Child" },
	}, {} };
	const documents::Draft draft(documents::Scene{ entry, instance, { definition } });
	const documents::Key root{ instance, {}, parent };
	const auto a = draft.id(root);
	const auto b = draft.id({ instance, {}, child });
	if (!a || !b || *a >= *b) {
		return fail("scene");
	}

	const Snapshot attached{ { *a, 0, { 2, 0, 0 } }, { *b, *a, { 0, 3, 0 } } };
	const Snapshot detached{ { *a, 0, { 2, 0, 0 } }, { *b, 0, { 2, 3, 0 } } };
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.systems.push_back({ { Phase::Simulate, 1, [&](const Snapshot &view) {
		const StableId destination = view == attached ? 0 : *a;
		return Commands{ Reparent{ *b, destination, Preserve::World } };
	} }, {}, { parent_type_id, local_position_type_id }, {} });

	// Each publish job owns one observation. Read it only after the runtime barrier.
	std::array<Observation, 2> observations{};
	const auto caller = std::this_thread::get_id();
	for (std::size_t i = 0; i < observations.size(); ++i) {
		config.systems.push_back({ { Phase::Publish, i + 2, [&, i](const Snapshot &view) {
			auto &sample = observations[i];
			sample.worker = std::this_thread::get_id();
			++sample.calls;
			const auto &expected = sample.calls % 2 ? detached : attached;
			sample.valid = sample.valid && sample.worker != caller && view == expected;
			return Commands{};
		} }, { parent_type_id, local_position_type_id }, {}, {} });
	}

	Standalone simulation;
	if (!simulation.start(draft, root, std::move(config))) {
		return fail("start");
	}
	const auto initial = simulation.outcome();
	if (!initial || simulation.world()->snapshot() != attached || !simulation.advance(35)) {
		return fail("initial-batch");
	}
	const auto batch = simulation.outcome();
	if (!batch || batch->scheduled != 3 || batch->completed != 2 || batch->outstanding != 1 ||
			batch->remainder != 5 || batch->state_hash != initial->state_hash ||
			simulation.world()->snapshot() != attached || observations[0].calls != 2 || observations[1].calls != 2) {
		return fail("batch-limit");
	}
	if (!simulation.advance(0)) {
		return fail("drain");
	}
	const auto final_state = simulation.outcome();
	const std::vector<Event> expected_events{
		{ EventKind::Created, *a, 0 },
		{ EventKind::Created, *b, *a },
		{ EventKind::Reparented, *b, 0 },
		{ EventKind::Reparented, *b, *a },
		{ EventKind::Reparented, *b, 0 },
	};
	const World *world = simulation.world();
	if (!final_state || !world || final_state->scheduled != 3 || final_state->completed != 3 ||
			final_state->outstanding != 0 || final_state->remainder != 5 ||
			final_state->state_hash == initial->state_hash || world->snapshot() != detached ||
			world->world_position(world->find(*b)) != Vec3{ 2, 3, 0 } || world->events() != expected_events) {
		return fail("outcome");
	}
	if (!observations[0].valid || !observations[1].valid || observations[0].calls != 3 || observations[1].calls != 3 ||
			(observations[0].worker == observations[1].worker) != (workers == 1)) {
		return fail("workers");
	}
	simulation.stop();
	if (simulation.running() || simulation.world() || simulation.outcome() || simulation.advance(0)) {
		return fail("shutdown");
	}
	return Result{ initial->state_hash, final_state->state_hash };
}

} // namespace

int main() {
	try {
		const auto serial = run(1);
		const auto parallel = run(2);
		if (!serial || !parallel) {
			return 1;
		}
		if (*serial != *parallel) {
			std::cerr << "egp_dedicated: FAIL stage=worker-parity\n";
			return 2;
		}
		std::cout << "egp_dedicated: PASS workers=1,2 ticks=3 events=5 attached_hash=" << serial->attached_hash
				  << " detached_hash=" << serial->detached_hash << '\n';
		return 0;
	} catch (...) {
		std::cerr << "egp_dedicated: FAIL stage=unexpected-exception\n";
		return 3;
	}
}
