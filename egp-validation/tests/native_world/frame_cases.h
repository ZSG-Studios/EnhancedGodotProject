#pragma once

#include "core/egp_world/fixed_step.h"
#include "core/egp_world/presentation.h"
#include "core/egp_world/scheduler.h"

#include <array>
#include <iostream>
#include <limits>

namespace egp::native_world_test::frame_cases {

struct Trace {
	std::array<std::shared_ptr<const PresentationFrame>, 5> frames;
	std::array<std::uint64_t, 5> hashes{};
	std::vector<Event> events;
};

inline bool produce(std::size_t workers, Trace &trace) {
	World world;
	Scheduler scheduler(workers);
	FixedStep clock(8, 1);
	const std::array<FixedStep::Count, 5> elapsed{ 8, 12, 6, 8, 8 };
	const std::array<FixedStep::Count, 5> remainder{ 0, 4, 2, 2, 2 };
	const std::array<double, 5> scale{ 1, 3, 5, 1, 1 };
	Snapshot saved;
	Snapshot prior;
	std::vector<LocalBasis> prior_bases;
	std::uint64_t prior_epoch = 0;
	Handle original;
	for (std::size_t i = 0; i < elapsed.size(); ++i) {
		if (!clock.advance(elapsed[i]) || clock.remainder() != remainder[i]) {
			return false;
		}
		const auto tick = clock.begin_tick();
		if (tick != i + 1) {
			return false;
		}
		std::vector<Job> jobs;
		if (tick == 1) {
			// Reverse submission order. The second producer depends on the
			// first producer's root at commit, even when workers run in parallel.
			jobs = {
				{ Phase::Simulate, 2, [](const Snapshot &) {
					return Commands{ Spawn{ { { 40, 30, { 2, 0, 0 } }, { 30, 10, { 4, 0, 0 } } } } };
				} },
				{ Phase::Simulate, 1, [](const Snapshot &) {
					return Commands{ Spawn{ { { 20, 0, { 10, 0, 0 } }, { 10, 0, { 2, 0, 0 } } } } };
				} }
			};
		} else if (tick == 2 || tick == 5) {
			jobs.push_back({ Phase::Simulate, 1, [tick](const Snapshot &) {
				return Commands{ Reparent{ 30, 20, tick == 2 ? Preserve::World : Preserve::Local } };
			} });
		} else if (tick == 4) {
			jobs.push_back({ Phase::Simulate, 1, [&saved](const Snapshot &) { return Commands{ Restore{ saved } }; } });
		}
		// Tick three advances presentation scale alone.
		if (!scheduler.run(world, jobs) || !clock.complete_tick(tick) || clock.outstanding() != 0) {
			return false;
		}
		const Snapshot records = world.snapshot();
		if (tick == 1) {
			saved = records;
			original = world.find(30);
		}
		if (world.alive(original) != (tick < 4) || (world.epoch() != prior_epoch) != (tick == 1 || tick == 4)) {
			return false;
		}
		const std::vector<LocalBasis> bases{ { 30, {}, { scale[i], 1, 1 } } };
		const PresentationInput current{ records, bases, world.epoch(), clock.completed() };
		const PresentationInput previous{ prior, prior_bases, prior_epoch, clock.completed() - 1 };
		const double alpha = static_cast<double>(clock.remainder()) / clock.duration();
		trace.hashes[i] = world.state_hash();
		trace.frames[i] = extract_presentation(current, i ? &previous : nullptr, alpha);
		if (!trace.frames[i] || trace.frames[i]->epoch != world.epoch() || world.state_hash() != trace.hashes[i]) {
			return false;
		}
		prior = records;
		prior_bases = bases;
		prior_epoch = current.epoch;
	}
	trace.events = world.events();
	scheduler.stop();
	return scheduler.started() == workers && scheduler.joined() == workers;
}

inline bool pose(const TransformView &view, StableId id, double x, double scale) {
	const auto it = view.find(id);
	return it != view.end() && it->second.origin == Vec3{ x, 0, 0 } &&
			it->second.x == Vec3{ scale, 0, 0 } && it->second.y == Vec3{ 0, 1, 0 } && it->second.z == Vec3{ 0, 0, 1 };
}

// Consume only owned frames after destroying the World, jobs and input snapshots.
inline bool consume(const Trace &trace, std::size_t workers) {
	const std::array<double, 5> alpha{ 1, 0.5, 0.25, 1, 0.25 };
	const std::array<double, 5> scale{ 1, 3, 3.5, 1, 1 };
	const std::array<double, 5> child{ 6, 6, 6, 6, 14 };
	const std::array<double, 5> leaf{ 8, 12, 13, 8, 16 };
	const std::array<Record, 5> local{ {
		{ 30, 10, { 4, 0, 0 } }, { 30, 20, { -4, 0, 0 } }, { 30, 20, { -4, 0, 0 } },
		{ 30, 10, { 4, 0, 0 } }, { 30, 20, { 4, 0, 0 } }
	} };
	const std::array<std::vector<StableId>, 5> ids{ {
		{ 10, 20, 30, 40 }, { 30 }, {}, { 10, 20, 30, 40 }, { 30, 40 }
	} };
	// The committed delta contains translations only. Presentation scale
	// changes the sampled leaf, never its logical World position.
	const auto expected = [&](const PresentationPose &value, StableId id, std::size_t index) {
		switch (id) {
			case 10: return value.record == Record{ 10, 0, { 2, 0, 0 } } && value.world == Vec3{ 2, 0, 0 };
			case 20: return value.record == Record{ 20, 0, { 10, 0, 0 } } && value.world == Vec3{ 10, 0, 0 };
			case 30: return value.record == local[index] && value.world == Vec3{ child[index], 0, 0 };
			case 40: return value.record == Record{ 40, 30, { 2, 0, 0 } } && value.world == Vec3{ child[index] + 2, 0, 0 };
			default: return false;
		}
	};
	for (std::size_t i = 0; i < trace.frames.size(); ++i) {
		const auto &frame = *trace.frames[i];
		const auto &delta = frame.delta;
		const auto &view = frame.transforms;
		bool valid = frame.tick == i + 1 && frame.alpha == alpha[i] && delta.after_epoch == frame.epoch &&
				delta.before_epoch == (i ? trace.frames[i - 1]->epoch : 0) && delta.reset() == (i == 0 || i == 3) &&
				view.size() == 4 && pose(view, 10, 2, 1) && pose(view, 20, 10, 1) &&
				pose(view, 30, child[i], scale[i]) && pose(view, 40, leaf[i], scale[i]) &&
				delta.changes.size() == ids[i].size();
		for (std::size_t j = 0; valid && j < ids[i].size(); ++j) {
			const auto &change = delta.changes[j];
			valid = change.id == ids[i][j] && change.before.has_value() == (i != 0) && change.after &&
					expected(*change.after, change.id, i) && (!i || expected(*change.before, change.id, i - 1));
		}
		if (!valid) {
			std::cerr << "native_world frame mismatch at tick " << i + 1 << " with " << workers << " workers\n";
			return false;
		}
	}
	return trace.hashes[0] == trace.hashes[3] && trace.hashes[1] == trace.hashes[2];
}

inline bool hierarchy_boundary() {
	World world;
	if (!world.spawn_batch({ { 1, 2, { 1, 0, 0 } }, { 2, 3, { 1, 2, 0 } }, { 3, 0, { 10, 1, 0 } } })) {
		return false;
	}
	Snapshot records = world.snapshot();
	const Snapshot saved = records;
	const Quaternion turn{ 0, 0, 1, 1 };
	const std::vector<LocalBasis> old_bases{ { 3, turn, { 2, 3, 1 } }, { 2, turn } };
	std::vector<LocalBasis> bases{ { 2, turn }, { 3, turn, { 4, 5, 1 } } };
	const PresentationInput start{ records, old_bases, world.epoch(), 8 };
	const PresentationInput end{ records, bases, world.epoch(), 9 };
	const auto middle = extract_presentation(end, &start, 0.5);
	if (!middle || middle->delta.reset() || !middle->delta.changes.empty() ||
			records != saved || !world.restore(saved)) {
		return false;
	}
	const PresentationInput restored{ records, bases, world.epoch(), 0 };
	const auto reset = extract_presentation(restored, &start, 0.5);
	if (!reset || !reset->delta.reset() || reset->alpha != 1 || reset->tick != 0 ||
			reset->delta.before_epoch != start.epoch || reset->delta.after_epoch != world.epoch() ||
			reset->delta.changes.size() != 3 || records != saved) {
		return false;
	}
	// The two quarter turns map the leaf's local X onto negative world X.
	// Releasing both borrowed inputs must leave the earlier frames intact.
	records.clear();
	bases.clear();
	const auto sample = middle->transforms.find(1);
	const auto snapped = reset->transforms.find(1);
	const auto &leaf = reset->delta.changes.front();
	return sample != middle->transforms.end() && snapped != reset->transforms.end() &&
			sample->second.origin == Vec3{ -2, 4, 0 } && sample->second.x == Vec3{ -4, 0, 0 } &&
			sample->second.y == Vec3{ 0, -3, 0 } && snapped->second.origin == Vec3{ -5, 5, 0 } &&
			leaf.id == 1 && leaf.before && leaf.after && leaf.before->record == saved.front() &&
			leaf.after->record == saved.front() && leaf.after->world == Vec3{ 12, 3, 0 };
}

inline bool invalid_endpoints() {
	const Snapshot valid{ { 1, 0, {} }, { 2, 1, { 1, 0, 0 } } };
	const std::vector<LocalBasis> identity;
	const PresentationInput prior{ valid, identity, 1, 8 };
	const PresentationInput current{ valid, identity, 1, 9 };
	const PresentationInput reset{ valid, identity, 2, 0 };
	const auto rejected = [&](const Snapshot &records, const std::vector<LocalBasis> &bases) {
		const PresentationInput bad_prior{ records, bases, 1, 8 };
		const PresentationInput bad_current{ records, bases, 1, 9 };
		const PresentationInput bad_reset{ records, bases, 2, 0 };
		return !extract_presentation(bad_current, &prior, 0) && !extract_presentation(current, &bad_prior, 1) &&
				!extract_presentation(bad_reset, &prior, 0.5) && !extract_presentation(reset, &bad_prior, 0.5);
	};
	const double nan = std::numeric_limits<double>::quiet_NaN();
	const double inf = std::numeric_limits<double>::infinity();
	if (!rejected({ { 1, 7, {} } }, identity) || !rejected({ { 1, 2, {} }, { 2, 1, {} } }, identity) ||
			!rejected({ { 1, 0, { nan, 0, 0 } } }, identity) || !rejected(valid, { { 1, { 0, inf, 0, 1 } } }) ||
			!rejected(valid, { { 2, {}, { 1, nan, 1 } } })) {
		return false;
	}

	// Each endpoint has unit composed X scale. The sampled product overflows.
	const std::vector<LocalBasis> a{ { 1, {}, { 0x1p600, 1, 1 } }, { 2, {}, { 0x1p-600, 1, 1 } } };
	const std::vector<LocalBasis> b{ { 1, {}, { 0x1p-600, 1, 1 } }, { 2, {}, { 0x1p600, 1, 1 } } };
	const PresentationInput first{ valid, a, 1, 8 };
	const PresentationInput second{ valid, b, 1, 9 };
	return extract_presentation(second, &first, 0) && extract_presentation(second, &first, 1) &&
			!extract_presentation(second, &first, 0.5);
}

inline bool masked_translation_overflow() {
	// A finite affine view cannot justify publishing an infinite World delta.
	const Snapshot records{ { 1, 0, { 0x1p1023, 0, 0 } }, { 2, 1, { 0x1p1023, 0, 0 } } };
	const std::vector<LocalBasis> bases{ { 1, {}, { 0.5, 1, 1 } } };
	World world;
	TransformView view;
	if (world.spawn_batch(records) || !compose_transforms(records, bases, view) ||
			view.size() != 2 || view.at(2).origin != Vec3{ 0x1.8p1023, 0, 0 }) {
		return false;
	}
	const PresentationInput input{ records, bases, world.epoch(), 1 };
	return !extract_presentation(input);
}

} // namespace egp::native_world_test::frame_cases

inline bool run_frame_cases() {
	namespace frames = egp::native_world_test::frame_cases;
	frames::Trace one, two;
	if (!frames::produce(1, one) || !frames::produce(2, two)) {
		std::cerr << "native_world frame production failed\n";
		return false;
	}
	if (!frames::consume(one, 1) || !frames::consume(two, 2) || one.hashes != two.hashes || one.events != two.events) {
		return false;
	}
	if (!frames::hierarchy_boundary() || !frames::invalid_endpoints()) {
		std::cerr << "native_world hierarchy ownership or interpolation boundary failed\n";
		return false;
	}
	if (!frames::masked_translation_overflow()) {
		std::cerr << "native_world expected rejection of scale-masked translation overflow\n";
		return false;
	}
	return true;
}
