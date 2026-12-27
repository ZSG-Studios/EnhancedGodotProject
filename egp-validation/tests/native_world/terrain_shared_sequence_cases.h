#pragma once

#include "sequence_sharing_cases.h"
#include "terrain_bound_sibling_cases.h"

#include <cstddef>
#include <memory>
#include <utility>
#include <vector>

namespace egp::native_world_test::terrain_shared_sequence_cases {

namespace fixture = behavior_sequence_cases;
namespace checks = terrain_bound_sibling_cases;
using Rows = sequence_sharing_cases::Rows;
using Probe = SequenceSharingProbe;

struct Donor {
	WorldCheckpoint image;
	Handle slow, fast;
	Rows first, second;
	std::weak_ptr<const void> shared, independent;
};

inline bool correct(const SequenceCapture &capture, const WorldCheckpoint &expected) {
	const auto &rows = capture.rows();
	if (capture.duration() != 10 || capture.max_ticks_per_batch() != 2 || capture.policy() ||
			capture.checkpoint() != expected || rows.size() != 2) {
		return false;
	}
	const auto &slow = rows[0];
	const auto &fast = rows[1];
	return slow.actor == 20 && slow.target == 70 && !(slow.key < fixture::right) && !(fixture::right < slow.key) &&
			slow.state.tick() == 1 && slow.state.next == 1 && slow.state.open == std::vector<std::size_t>{ 0 } &&
			fast.actor == 70 && !fast.target && !(fast.key < fixture::left) && !(fixture::left < fast.key) &&
			fast.state.tick() == 1 && fast.state.next == 2 && fast.state.open == std::vector<std::size_t>{ 0, 1 } &&
			Probe::siblings(slow.state, fast.state, capture.checkpoint());
}

inline bool produce(Donor &out, bool bound) {
	const auto product = fixture::cook(fixture::Shape::Ordered);
	const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
	if (!product || !product->get() || !binding) {
		return false;
	}
	WorldCheckpoint expected{ 1, product->get()->scene, {}, { 200 } };
	if (bound) {
		expected.generator = terrain::current_identity();
	}
	RuntimeConfig config;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	config.systems = {
		{ { Phase::Simulate, 1, [](const Snapshot &) {
			return Commands{ Spawn{ { { 200, 40, {} } } }, Destroy{ 200 } };
		} }, {}, {}, {} },
	};
	Standalone source;
	const std::vector<SequenceLimit> limits{ { 70, 2 }, { 20, 1, 70 } };
	const bool started = bound
			? source.start_cooked_with_sequences_bound(*binding, *product, std::move(config), limits)
			: source.start_cooked_with_sequences(*product, std::move(config), limits);
	if (!started || !source.advance(10) || !source.world() || source.world()->generator() != expected.generator) {
		return false;
	}
	out.slow = source.world()->find(20);
	out.fast = source.world()->find(70);
	const auto first = source.capture_sequences();
	const auto second = source.capture_sequences();
	if (!source.world()->alive(out.slow) || !source.world()->alive(out.fast) ||
			!first || !second || !correct(*first, expected) || !correct(*second, expected) ||
			!Probe::independent(first->rows()[0].state, second->rows()[1].state, expected)) {
		return false;
	}
	out.image = first->checkpoint();
	out.first = first->rows();
	out.second = second->rows();
	out.shared = Probe::witness(out.first[0].state);
	out.independent = Probe::witness(out.second[1].state);
	return true;
}

enum class Pairing { Shared, Crossed, Independent };

inline bool recover(TypeRegistry &types, const documents::CookedScene &product, bool bound,
		Donor &source, const Donor &other, Pairing pairing) {
	const auto destination = terrain::GeneratorBinding::make(terrain::current_identity());
	auto clock = FixedStep::from_completed(10, 2, 1);
	if (!destination || !clock || source.shared.expired() || source.independent.expired()) {
		return false;
	}
	std::size_t jobs = 0;
	std::vector<TickSystem> systems{
		{ Phase::Simulate, 1, [&jobs](const TickInput &) {
			++jobs;
			return Commands{};
		}, {}, {}, {} },
	};
	auto runtime = bound
			? RestoredRuntime::create_bound(types, *destination, source.image, clock, 1, std::move(systems))
			: RestoredRuntime::create(types, source.image, clock, 1, std::move(systems));
	if (!runtime || clock || !runtime->running() || !runtime->world() || jobs || !checks::clean(runtime->clock(), 1) ||
			runtime->capture() != source.image) {
		return false;
	}
	const auto &world = *runtime->world();
	const auto slow = world.find(20);
	const auto fast = world.find(70);
	if (world.generator() != source.image.generator || world.epoch() <= source.fast.epoch || world.epoch() <= other.fast.epoch ||
			!world.alive(slow) || !world.alive(fast) || world.alive(source.slow) || world.alive(source.fast) ||
			world.alive(other.slow) || world.alive(other.fast) ||
			world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } }) {
		return false;
	}

	// Keep actor 20 and both public bindings fixed. Change only actor 70's state.
	auto rows = source.first;
	if (pairing == Pairing::Crossed) {
		rows[1].state = other.first[1].state;
	} else if (pairing == Pairing::Independent) {
		rows[1].state = source.second[1].state;
	}
	const auto view = RestoredSequence::attach(*runtime, product, rows);
	if (jobs || !checks::clean(runtime->clock(), 1)) {
		return false;
	}
	if (pairing == Pairing::Crossed) {
		return !view && !runtime->running() && !runtime->world() && !runtime->components() && !runtime->tags() &&
				!runtime->capture() && !runtime->advance(10) && !jobs && checks::clean(runtime->clock(), 1);
	}
	if (!view || !checks::observed(*view, slow, fast, 1) || runtime->capture() != source.image) {
		return false;
	}
	// Last trial per side. Each remaining row now pins a different capture.
	if (pairing == Pairing::Independent) {
		source.first.clear();
		source.second.clear();
		if (source.shared.expired() || source.independent.expired()) {
			return false;
		}
		rows.pop_back();
		if (!source.independent.expired() || source.shared.expired()) {
			return false;
		}
	}
	rows.clear();
	if (pairing == Pairing::Independent && !source.shared.expired()) {
		return false;
	}
	auto expected = source.image;
	expected.tick = 2;
	return runtime->advance(10) && jobs == 1 && checks::clean(runtime->clock(), 2) &&
			checks::observed(*view, slow, fast, 2) && runtime->capture() == expected;
}

inline bool exercise() {
	Donor plain, bound;
	if (!produce(plain, false) || !produce(bound, true) || plain.image.generator) {
		return false;
	}
	auto expected = plain.image;
	expected.generator = terrain::current_identity();
	TypeRegistry types;
	const auto fresh = fixture::cook(fixture::Shape::Ordered);
	if (bound.image != expected || !types.freeze() || !fresh || !fresh->get()) {
		return false;
	}
	// Both Standalones and their capture bundles are gone. Cross before releasing either pair.
	const bool plain_shared = recover(types, *fresh, false, plain, bound, Pairing::Shared);
	const bool bound_shared = recover(types, *fresh, true, bound, plain, Pairing::Shared);
	const bool plain_crossed = recover(types, *fresh, false, plain, bound, Pairing::Crossed);
	const bool bound_crossed = recover(types, *fresh, true, bound, plain, Pairing::Crossed);
	const bool plain_independent = recover(types, *fresh, false, plain, bound, Pairing::Independent);
	const bool bound_independent = recover(types, *fresh, true, bound, plain, Pairing::Independent);
	return plain_shared && bound_shared && plain_crossed && bound_crossed && plain_independent && bound_independent;
}

struct StartupJob {
	std::size_t calls = 0;
	std::weak_ptr<int> retained;

	RuntimeConfig config() {
		RuntimeConfig result;
		result.duration = 10;
		result.max_ticks_per_batch = 2;
		auto token = std::make_shared<int>(1);
		retained = token;
		result.systems = {
			{ { Phase::Simulate, 1, [this, token](const Snapshot &) {
				calls += *token;
				return Commands{};
			} }, {}, {}, {} },
		};
		return result;
	}
};

inline bool checked_startup() {
	namespace live = standalone_sequence_cases;
	const auto product = fixture::cook(fixture::Shape::Ordered);
	const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
	if (!product || !product->get() || !binding) {
		return false;
	}
	// Establish both valid binds on the same cook and job before changing only the second budget.
	StartupJob original, duplicate, rejected, retry;
	Standalone control;
	const std::vector<SequenceLimit> valid{ { 70, 2 }, { 20, 1 } };
	if (!control.start_cooked_with_sequences_bound(*binding, *product, original.config(), valid) || !control.world()) {
		return false;
	}
	const auto *world = control.world();
	const auto epoch = world->epoch();
	const auto fast = world->find(70);
	const auto slow = world->find(20);
	const auto ready = [&]() {
		const auto outcome = control.outcome();
		return control.running() && control.world() == world && world->epoch() == epoch &&
				world->generator() == terrain::current_identity() && control.cooked_scene() == product->get() &&
				world->alive(fast) && world->alive(slow) && !original.retained.expired() && !original.calls &&
				outcome && !outcome->scheduled && !outcome->completed && !outcome->outstanding && !outcome->remainder &&
				live::at(control, 70, fast, SequenceStatus::Ready, 0, {}) &&
				live::at(control, 20, slow, SequenceStatus::Ready, 0, {});
	};
	if (!ready() || control.start_cooked_with_sequences_bound(*binding, *product, duplicate.config(), valid)) {
		return false;
	}
	if (!ready() || !duplicate.retained.expired() || duplicate.calls || !control.advance(10) ||
			original.calls != 1 || duplicate.calls || control.world() != world || world->epoch() != epoch ||
			world->generator() != terrain::current_identity() ||
			!live::at(control, 70, fast, SequenceStatus::Running, 1, live::Trace(live::fast.begin(), live::fast.begin() + 2)) ||
			!live::at(control, 20, slow, SequenceStatus::Running, 1, live::Trace(live::slow.begin(), live::slow.begin() + 1))) {
		return false;
	}
	control.stop();
	if (!original.retained.expired() || !live::closed(control)) {
		return false;
	}

	// Binding follows request order. Actor 70 succeeds before actor 20 refuses a zero budget.
	Standalone failed;
	if (failed.start_cooked_with_sequences_bound(*binding, *product, rejected.config(), { { 70, 2 }, { 20, 0 } })) {
		return false;
	}
	const auto closed = [&]() {
		return live::closed(failed) && !failed.capture_sequences() && !failed.cancel_sequence(20) &&
				!rejected.calls && rejected.retained.expired();
	};
	if (!closed() || failed.advance(10) || !closed()) {
		return false;
	}
	// A refusal before runtime startup would leave a fresh coordinator able to start.
	if (failed.start_cooked_with_sequences_bound(*binding, *product, retry.config(), valid)) {
		return false;
	}
	if (!closed() || retry.calls || !retry.retained.expired()) {
		return false;
	}
	failed.stop();
	failed.stop();
	return closed() && !failed.advance(10) && closed();
}

} // namespace egp::native_world_test::terrain_shared_sequence_cases

inline bool run_terrain_shared_sequence_cases() {
	namespace cases = egp::native_world_test::terrain_shared_sequence_cases;
	const bool recovery = cases::exercise();
	const bool startup = cases::checked_startup();
	return recovery && startup;
}
