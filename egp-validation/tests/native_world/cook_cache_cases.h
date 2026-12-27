#pragma once

#include "editor_cook_cases.h"
#include "core/egp_world/scene_cook_cache.h"

#include <cstddef>
#include <cstdint>
#include <optional>
#include <utility>

namespace egp::native_world_test::cook_cache_cases {

using namespace documents;
using Outcome = SceneCookCache::Outcome;
namespace fixture = editor_cook_fixture;
namespace nested = cooked_scene_cases;
namespace launch = editor_cook_cases;

inline CookSelection request(const History &history, StableId actor = fixture::actor_id) {
	return CookSelection(history, history.revision(), nested::entry, nested::instance, nested::root,
			fixture::root_id, { { nested::root, fixture::root_id }, { nested::actor, actor } });
}

struct Retained {
	CookedScene cold;
	CookedScene warm;
	CookedScene edited;
	AuthoringImage saved_original;
	AuthoringImage saved_edit;
};

inline bool activation_trial(const Draft &live, const Snapshot &rows) {
	if (rows != fixture::expected_rows(fixture::pose_a) || live.activation_snapshot() != rows ||
			!live.matches_activation(rows) || live.id(nested::unassigned) != fixture::branch_id) {
		return false;
	}

	// The last stable row belongs to the unassigned intermediate placement.
	auto changed = rows;
	changed.pop_back();
	if (live.matches_activation(changed)) {
		return false;
	}
	changed = rows;
	changed.back().parent = 0;
	if (live.matches_activation(changed)) {
		return false;
	}
	changed = rows;
	changed.back().local.y = 4;
	if (live.matches_activation(changed)) {
		return false;
	}
	changed = rows;
	changed.back().id = 84;
	if (live.matches_activation(changed)) {
		return false;
	}
	changed = rows;
	std::swap(changed[0], changed[1]);
	if (live.matches_activation(changed)) {
		return false;
	}

	// A missing override leaves the effective rows intact but blocks activation.
	Draft trial = live;
	const Target missing{ { nested::instance, {}, Object{ 999 } }, Component::transform, Field::local, std::nullopt };
	if (!trial.matches_activation(rows) || trial.id(missing.key) || !trial.conflicts().empty()) {
		return false;
	}
	const auto inverse = trial.apply({ trial.revision(), missing, std::nullopt, Vec3{ 1, 2, 3 } });
	if (!inverse || trial.conflicts().size() != 1 ||
			trial.conflicts().front().reason != ConflictReason::MissingObject ||
			trial.activation_snapshot() || trial.matches_activation(rows)) {
		return false;
	}
	const Draft invalid(live.scene(), 0);
	return !invalid.activation_snapshot() && !invalid.matches_activation(Snapshot{}) &&
			trial.apply(*inverse) && trial.conflicts().empty() &&
			trial.activation_snapshot() == rows && trial.matches_activation(rows) &&
			live.matches_activation(rows);
}

inline std::optional<Retained> trace() {
	auto seed = nested::author();
	if (!seed || !seed->overrides.empty()) {
		return {};
	}
	seed->overrides.push_back({ nested::actor_local, fixture::pose_a.local });
	auto history = decode_authoring(*seed);
	if (!history || history->current().activation_snapshot() != fixture::expected_rows(fixture::pose_a)) {
		return {};
	}

	SceneCookCache cache;
	const auto refused = [&](const CookSelection &selection, std::uint64_t calls) {
		const auto result = cache.cook(*history, selection);
		return result.outcome == Outcome::Refused && !result.product && cache.producer_calls() == calls;
	};
	const auto hit = [&](const CookedScene &expected, std::uint64_t calls) {
		const auto result = cache.cook(*history, request(*history));
		return result.outcome == Outcome::Hit && result.product && expected.get() &&
				result.product->get() == expected.get() && cache.producer_calls() == calls;
	};

	const auto request_a = request(*history);
	if (cache.producer_calls() != 0) {
		return {};
	}
	const auto a = cache.cook(*history, request_a);
	if (a.outcome != Outcome::Produced || !a.product || cache.producer_calls() != 1 ||
			!fixture::matches_product(*a.product, fixture::pose_a)) {
		return {};
	}
	const auto warm = cache.cook(*history, request(*history));
	if (warm.outcome != Outcome::Hit || !warm.product || warm.product->get() != a.product->get() ||
			cache.producer_calls() != 1) {
		return {};
	}
	// Same actor key, but the intermediate unassigned node's ID. This is a
	// current miss that must run the producer and leave the previous slot intact.
	if (!refused(request(*history, fixture::branch_id), 2) || !hit(*a.product, 2)) {
		return {};
	}

	if (!a.product->get() || !activation_trial(history->current(), a.product->get()->scene)) {
		return {};
	}

	const auto revision_a = history->revision();
	if (!history->commit(revision_a, { Property{ nested::actor_local, fixture::pose_a.local, fixture::pose_b.local } }) ||
			history->revision() == revision_a || !refused(request_a, 2)) {
		return {};
	}
	const auto request_b = request(*history);
	const auto b = cache.cook(*history, request_b);
	if (b.outcome != Outcome::Produced || !b.product || cache.producer_calls() != 3 ||
			b.product->get() == a.product->get() || !fixture::matches_product(*b.product, fixture::pose_b) ||
			!hit(*b.product, 3)) {
		return {};
	}
	const auto saved = encode_authoring(*history);
	const auto revision_b = history->revision();
	if (!saved || !history->undo(revision_b) || history->revision() == revision_b ||
			!refused(request_b, 3) || !refused(request_a, 3)) {
		return {};
	}
	// Undo restores A's values, but neither the resident B request nor the
	// original A request is current at this new History revision.
	const auto request_undo = request(*history);
	const auto undo = cache.cook(*history, request_undo);
	if (undo.outcome != Outcome::Produced || !undo.product || cache.producer_calls() != 4 ||
			undo.product->get() == a.product->get() || !fixture::matches_product(*undo.product, fixture::pose_a) ||
			!hit(*undo.product, 4)) {
		return {};
	}
	const auto revision_undo = history->revision();
	if (!history->redo(revision_undo) || history->revision() == revision_undo ||
			!refused(request_undo, 4) || !refused(request_b, 4)) {
		return {};
	}
	const auto redo = cache.cook(*history, request(*history));
	if (redo.outcome != Outcome::Produced || !redo.product || cache.producer_calls() != 5 ||
			redo.product->get() == b.product->get() || !fixture::matches_product(*redo.product, fixture::pose_b) ||
			!hit(*redo.product, 5) || !fixture::matches_product(*a.product, fixture::pose_a) ||
			!fixture::matches_product(*b.product, fixture::pose_b)) {
		return {};
	}
	return Retained{ *a.product, *warm.product, *b.product, std::move(*seed), *saved };
}

inline bool exercise(std::size_t workers) {
	const auto products = trace();
	if (!products || products->cold.get() != products->warm.get() || products->cold.get() == products->edited.get()) {
		return false;
	}
	const auto original = decode_authoring(products->saved_original);
	const auto reopened = decode_authoring(products->saved_edit);
	const auto original_rows = fixture::expected_rows(fixture::pose_a);
	const auto rows = fixture::expected_rows(fixture::pose_b);
	if (!original || original->current().activation_snapshot() != original_rows ||
			!reopened || reopened->current().activation_snapshot() != rows) {
		return false;
	}
	RuntimeConfig config;
	config.workers = workers;
	Standalone cold, warm;
	if (!cold.start_cooked(products->cold, config) || !warm.start_cooked(products->warm, config) ||
			cold.cooked_scene() != products->cold.get() || warm.cooked_scene() != products->warm.get() ||
			!launch::at_tick_zero(cold) || !launch::at_tick_zero(warm) ||
			!launch::matches_reopened(cold, original->current(), original_rows) ||
			!launch::matches_reopened(warm, original->current(), original_rows) ||
			!launch::matches_launch(cold, fixture::pose_a) || !launch::matches_launch(warm, fixture::pose_a)) {
		return false;
	}
	const auto first = cold.world()->find(fixture::actor_id);
	const auto second = warm.world()->find(fixture::actor_id);
	if (first.epoch == second.epoch || cold.world()->alive(second) || warm.world()->alive(first)) {
		return false;
	}
	cold.stop();
	Standalone edited;
	if (cold.world() || cold.cooked_scene() || !warm.world()->alive(second) ||
			!edited.start_cooked(products->edited, std::move(config)) || edited.cooked_scene() != products->edited.get() ||
			!launch::at_tick_zero(edited) || !launch::matches_launch(edited, fixture::pose_b) ||
			!launch::matches_reopened(edited, reopened->current(), rows) ||
			launch::matches_reopened(warm, reopened->current(), rows)) {
		return false;
	}
	const auto third = edited.world()->find(fixture::actor_id);
	if (third.epoch == first.epoch || third.epoch == second.epoch || edited.world()->alive(first) ||
			edited.world()->alive(second) || warm.world()->alive(third)) {
		return false;
	}
	edited.stop();
	return !edited.world() && !edited.cooked_scene() && warm.world()->alive(second) &&
			launch::at_tick_zero(warm) && launch::matches_launch(warm, fixture::pose_a);
}

} // namespace egp::native_world_test::cook_cache_cases

inline bool run_cook_cache_cases() {
	namespace cases = egp::native_world_test::cook_cache_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
