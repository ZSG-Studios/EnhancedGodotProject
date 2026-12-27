#pragma once

#include "core/egp_world/terrain_sampler.h"
#include "core/egp_world/terrain_service.h"
#include "core/egp_world/utility_selection.h"

#include <FastNoise/FastNoise.h>

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

namespace egp::native_world_test::utility_terrain_cases {

struct Observation {
	std::string dispatch;
	std::uint32_t features = 0;
	float minimum = 0;
	float maximum = 0;
	std::size_t compared = 0;
	std::size_t mismatches = 0;
	std::optional<terrain::Grid> retained, repeat;
	std::optional<terrain::Grid> expected_left;
};

inline bool finite_sample(float value) {
	return (std::bit_cast<std::uint32_t>(value) & 0x7f800000u) != 0x7f800000u;
}

enum class Event { TerrainStart, SamplerStart, Compared, Refused, SamplerStop, TerrainStop };

struct Trial {
	terrain::TerrainService owner;
	std::optional<const terrain::Generator> sampler;
	std::array<Event, 6> trace{};
	std::size_t count = 0;
	bool valid = true;

	void record(Event event) {
		if (count == trace.size()) {
			valid = false;
			return;
		}
		trace[count++] = event;
	}

	bool closed() const {
		return !owner.sample(terrain::Tile::Left) && !owner.sample(terrain::Tile::Right);
	}

	enum class Route { Running, Initializer };

	bool sample(Observation &result, Route route) {
		if (!sampler) {
			return false;
		}
		const auto &node = *sampler;
		static_assert(std::is_same_v<decltype(node.get()), const FastNoise::Simplex *>);
		// Only the trusted late initializer can sample before Running.
		const auto read = [&](terrain::Tile tile) {
			return route == Route::Running ? owner.sample(tile) : terrain::sample_tile(node, tile);
		};
		const auto features = node->GetActiveFeatureSet();
		const char *name = FastSIMD::GetFeatureSetString(features);
		if (!static_cast<std::uint32_t>(features) || !name || !*name) {
			return false;
		}
		result.features = static_cast<std::uint32_t>(features);
		result.dispatch = name;
		constexpr int side = 32;
		auto a = read(terrain::Tile::Left);
		auto b = read(terrain::Tile::Left);
		if (!a || !b || a->origin_x != 0 || b->origin_x != 0 ||
				!finite_sample(a->minimum) || !finite_sample(a->maximum) ||
				!finite_sample(b->minimum) || !finite_sample(b->maximum) ||
				!(a->minimum < a->maximum) || a->minimum != b->minimum || a->maximum != b->maximum) {
			return false;
		}
		const auto &first = a->heights;
		const auto &second = b->heights;
		FastNoise::OutputMinMax measured;
		for (std::size_t i = 0; i < first.size(); ++i) {
			if (!finite_sample(first[i]) || !finite_sample(second[i]) || first[i] < a->minimum || first[i] > a->maximum) {
				return false;
			}
			measured << first[i];
			++result.compared;
			if (first[i] != second[i]) {
				++result.mismatches;
			}
		}
		result.minimum = measured.min;
		result.maximum = measured.max;
		if (result.mismatches || measured.min != a->minimum || measured.max != a->maximum) {
			return false;
		}

		const auto right = read(terrain::Tile::Right);
		if (!right || right->origin_x != 31 || !finite_sample(right->minimum) ||
				!finite_sample(right->maximum) || !(right->minimum < right->maximum)) {
			return false;
		}
		const auto &neighbor = right->heights;

		// Keep the reference node and coordinates independent of the tile factory.
		auto oracle = FastNoise::New<FastNoise::Simplex>();
		if (!oracle || !oracle.unique() || oracle == node || oracle->GetActiveFeatureSet() != features) {
			return false;
		}
		oracle->SetScale(100.0f);
		constexpr int edge = 31;
		constexpr int width = 63;
		std::array<float, 63 * 32> reference;
		constexpr float unwritten = std::bit_cast<float>(std::uint32_t{ 0x7fc00000u });
		reference.fill(unwritten);
		const auto whole = oracle->GenUniformGrid2D(reference.data(), 0.0f, 0.0f, 63, 32, 1.0f, 1.0f, 1337);
		if (!finite_sample(whole.min) || !finite_sample(whole.max) || !(whole.min < whole.max)) {
			return false;
		}
		FastNoise::OutputMinMax right_range, whole_range;
		bool varied_edge = false;
		bool distinct_offset = false;
		for (int y = 0; y < side; ++y) {
			const int row = y * side;
			const float seam = first[row + edge];
			if (seam != neighbor[row]) {
				return false;
			}
			varied_edge |= seam != first[edge];
			distinct_offset |= seam != neighbor[row + 1];
			for (int x = 0; x < side; ++x) {
				const float value = neighbor[row + x];
				if (!finite_sample(value) || first[row + x] != reference[y * width + x] ||
						value != reference[y * width + edge + x]) {
					return false;
				}
				right_range << value;
			}
		}
		for (float value : reference) {
			if (!finite_sample(value)) {
				return false;
			}
			whole_range << value;
		}
		if (!varied_edge || !distinct_offset || right_range.min != right->minimum || right_range.max != right->maximum ||
				whole_range.min != whole.min || whole_range.max != whole.max) {
			return false;
		}
		if (route == Route::Running) {
			// Keep an independent crop of the wide oracle through owner destruction.
			auto &expected = result.expected_left.emplace();
			expected.origin_x = 0;
			expected.minimum = expected.maximum = reference.front();
			for (int y = 0; y < side; ++y) {
				for (int x = 0; x < side; ++x) {
					const float height = reference[y * width + x];
					expected.heights[y * side + x] = height;
					if (height < expected.minimum) {
						expected.minimum = height;
					}
					if (height > expected.maximum) {
						expected.maximum = height;
					}
				}
			}
			result.retained = std::move(a);
			result.repeat = std::move(b);
		}
		record(Event::Compared);
		return true;
	}
};

inline bool exercise(bool fail_late, Observation &result) {
	using Service = Lifecycle::Service;
	using State = Lifecycle::State;
	Trial trial;
	result = {};
	const UtilitySelection selection{ UtilityPresence::Unresolved, UtilityPresence::Required, UtilityPresence::Unresolved };
	auto provider = trial.owner.registration();
	provider.initialize = [&, start = std::move(provider.initialize)] {
		if (!start()) {
			return false;
		}
		trial.valid &= trial.closed();
		trial.record(Event::TerrainStart);
		return true;
	};
	provider.shutdown = [&, stop = std::move(provider.shutdown)] {
		trial.valid &= !trial.sampler && trial.closed();
		stop();
		trial.valid &= trial.closed();
		trial.record(Event::TerrainStop);
	};
	Service sampler{ "grid_sampler", { "egp_terrain" },
		trial.owner.dependent_initializer([&](const terrain::Generator &node) {
			if (!node.unique() || trial.sampler || !trial.closed()) {
				return false;
			}
			trial.sampler.emplace(node);
			trial.valid &= *trial.sampler == node && node.use_count() == 2 && trial.closed();
			trial.record(Event::SamplerStart);
			return true;
		}), [&]() {
			trial.valid &= trial.sampler && trial.sampler->use_count() == 2 && trial.closed();
			trial.sampler.reset();
			trial.valid &= trial.closed();
			trial.record(Event::SamplerStop);
		} };

	// Registration checks use the real callbacks but must acquire nothing.
	std::vector<Service> services{ sampler };
	if (check_utilities(selection, services).terrain != UtilityStatus::Missing) {
		return false;
	}
	services.push_back(provider);
	services.back().shutdown = {};
	if (check_utilities(selection, services).terrain != UtilityStatus::Invalid) {
		return false;
	}
	services.back() = provider;
	services.push_back(provider);
	if (check_utilities(selection, services).terrain != UtilityStatus::Duplicate) {
		return false;
	}
	{
		Lifecycle duplicate(services);
		if (duplicate.start() || duplicate.state() != State::Failed) {
			return false;
		}
	}
	services.pop_back();
	if (fail_late) {
		services.push_back({ "comparison", { "grid_sampler" }, [&]() {
			// This initializer never succeeds. Its temporary reference must die before unwind.
			if (!trial.sampler || !trial.closed()) {
				return false;
			}
			const auto temporary = *trial.sampler;
			if (temporary.use_count() == 3 && trial.sample(result, Trial::Route::Initializer) && trial.closed()) {
				trial.record(Event::Refused);
			}
			return false;
		}, [&]() { trial.valid = false; } });
	}
	const auto checked = check_utilities(selection, services);
	if (!checked.matches_selected() || checked.terrain != UtilityStatus::Present || trial.count ||
			trial.sampler || !trial.closed()) {
		return false;
	}
	{
		Lifecycle lifecycle(std::move(services));
		if (fail_late) {
			if (trial.owner.start(lifecycle) || lifecycle.state() != State::Failed || trial.count != 6 ||
					trial.sampler || !trial.closed()) {
				return false;
			}
		} else if (!trial.owner.start(lifecycle) || lifecycle.state() != State::Running ||
				!trial.sample(result, Trial::Route::Running)) {
			return false;
		}
		lifecycle.stop();
		lifecycle.stop();
		if (lifecycle.state() != (fail_late ? State::Failed : State::Stopped) ||
				trial.sampler || !trial.closed() || trial.owner.start(lifecycle) || lifecycle.start()) {
			return false;
		}
	}
	const std::size_t stop = fail_late ? 4 : 3;
	return !trial.sampler && trial.closed() && trial.valid && trial.count == stop + 2 &&
			trial.trace[0] == Event::TerrainStart &&
			trial.trace[1] == Event::SamplerStart && trial.trace[2] == Event::Compared &&
			(!fail_late || trial.trace[3] == Event::Refused) && trial.trace[stop] == Event::SamplerStop &&
			trial.trace[stop + 1] == Event::TerrainStop && result.compared == 1024 && !result.mismatches;
}

} // namespace egp::native_world_test::utility_terrain_cases

inline bool run_utility_terrain_cases() {
	namespace cases = egp::native_world_test::utility_terrain_cases;
	cases::Observation normal, rollback;
	const bool stopped = cases::exercise(false, normal);
	const bool failed_cleanly = cases::exercise(true, rollback);
	// Both lifecycle graphs, owners and dependent handles are now gone.
	return stopped && failed_cleanly && normal.retained && normal.repeat && !rollback.retained && !rollback.repeat &&
			normal.expected_left && !rollback.expected_left &&
			normal.retained->origin_x == normal.expected_left->origin_x &&
			normal.repeat->origin_x == normal.expected_left->origin_x &&
			normal.retained->heights == normal.expected_left->heights &&
			normal.repeat->heights == normal.expected_left->heights &&
			normal.retained->minimum == normal.expected_left->minimum && normal.retained->maximum == normal.expected_left->maximum &&
			normal.repeat->minimum == normal.expected_left->minimum && normal.repeat->maximum == normal.expected_left->maximum &&
			normal.retained->origin_x == 0 && normal.retained->origin_x == normal.repeat->origin_x &&
			normal.retained->heights == normal.repeat->heights &&
			normal.retained->minimum == normal.minimum && normal.retained->maximum == normal.maximum &&
			normal.retained->minimum == normal.repeat->minimum && normal.retained->maximum == normal.repeat->maximum &&
			normal.dispatch == rollback.dispatch && normal.features == rollback.features &&
			normal.minimum == rollback.minimum && normal.maximum == rollback.maximum;
}
