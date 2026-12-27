#pragma once

#include "cook_cache_prefab_setup.h"
#include "core/egp_world/scene_cook_cache.h"

#include <cstdint>
#include <optional>

namespace egp::native_world_test::cook_cache_prefab_cases {

using namespace documents;
namespace setup = cook_cache_prefab_setup;
namespace nested = cooked_scene_cases;
namespace lamps = prefab_definition_cases;
using Outcome = SceneCookCache::Outcome;
using Product = std::optional<CookedScene>;
using Select = CookSelection (*)(const History &);

inline bool refused(SceneCookCache &cache, const History &history, const CookSelection &selection, std::uint64_t calls) {
	const auto result = cache.cook(history, selection);
	return result.outcome == Outcome::Refused && !result.product && cache.producer_calls() == calls;
}

// Reissue the request each time. Both hits must share the retained immutable data.
inline bool hits(SceneCookCache &cache, const History &history, Select select, const Product &held, std::uint64_t calls) {
	if (!held || !held->get()) {
		return false;
	}
	for (int attempt = 0; attempt < 2; ++attempt) {
		const auto result = cache.cook(history, select(history));
		if (result.outcome != Outcome::Hit || cache.producer_calls() != calls ||
				!result.product || result.product->get() != held->get()) {
			return false;
		}
	}
	return true;
}

inline Product produce(SceneCookCache &cache, const History &history, Select select, std::uint64_t calls) {
	const auto result = cache.cook(history, select(history));
	if (result.outcome != Outcome::Produced || cache.producer_calls() != calls ||
			!hits(cache, history, select, result.product, calls)) {
		return {};
	}
	return result.product;
}

inline bool independent_owners() {
	auto a = setup::author_local(setup::retained);
	auto b = setup::author_local(setup::discarded);
	if (!a || !b || a->revision() != 2 || b->revision() != 2) {
		return false;
	}
	const auto left = encode_authoring(*a);
	const auto right = encode_authoring(*b);
	if (!left || !right || left->overrides.size() != 1 || right->overrides.size() != 1 ||
			left->overrides.front().value != setup::retained || right->overrides.front().value != setup::discarded ||
			!setup::images::same_ordered_key(left->overrides.front().target, nested::actor_local)) {
		return false;
	}
	auto normalized = *left;
	normalized.overrides.front().value = setup::discarded;
	if (!setup::images::same_image(normalized, *right)) {
		return false;
	}

	SceneCookCache cache;
	const auto first = setup::select_local(*a);
	const auto second = setup::select_local(*b);
	const auto six = produce(cache, *a, setup::select_local, 1);
	// A foreign request equal to the resident request must fail before lookup.
	if (!setup::matches_local(six, setup::retained) || !refused(cache, *b, first, 1) ||
			!refused(cache, *a, second, 1) || !hits(cache, *a, setup::select_local, six, 1)) {
		return false;
	}

	// Current owner, correct key, wrong ID (the unassigned parent). The rejected
	// producer call must neither return the resident product nor evict it.
	const CookSelection wrong(*a, 2, nested::entry, nested::instance, nested::root, 71,
			{ { nested::root, 71 }, { nested::actor, 83 } });
	if (!refused(cache, *a, wrong, 2) || !hits(cache, *a, setup::select_local, six, 2)) {
		return false;
	}
	const auto eight = produce(cache, *b, setup::select_local, 3);
	if (!setup::matches_local(eight, setup::discarded) || six->get() == eight->get() ||
			!b->undo(2) || b->revision() != 3 || b->current().explicit_value(nested::actor_local) ||
			!refused(cache, *b, second, 3)) {
		return false;
	}
	const auto undone = setup::select_local(*b);
	const auto inherited = produce(cache, *b, setup::select_local, 4);
	if (!setup::matches_local(inherited, nested::original_local) || !b->redo(3) || b->revision() != 4 ||
			!refused(cache, *b, undone, 4) || !refused(cache, *b, second, 4)) {
		return false;
	}
	const auto redone = produce(cache, *b, setup::select_local, 5);
	const auto restored = encode_authoring(*b);
	if (!setup::matches_local(redone, setup::discarded) || eight->get() == redone->get() ||
			!restored || !setup::images::same_image(*right, *restored)) {
		return false;
	}

	auto reopened_b = decode_authoring(*right);
	auto reopened_a = decode_authoring(*left);
	if (!reopened_b || !reopened_a || reopened_b->revision() != 1 || reopened_a->revision() != 1) {
		return false;
	}
	const auto fresh_b = produce(cache, *reopened_b, setup::select_local, 6);
	if (!setup::matches_local(fresh_b, setup::discarded) ||
			!refused(cache, *reopened_a, setup::select_local(*reopened_b), 6) ||
			!hits(cache, *reopened_b, setup::select_local, fresh_b, 6)) {
		return false;
	}
	const auto fresh_a = produce(cache, *reopened_a, setup::select_local, 7);
	a.reset();
	b.reset();
	reopened_a.reset();
	reopened_b.reset();
	return setup::matches_local(fresh_a, setup::retained) && setup::matches_local(fresh_b, setup::discarded) &&
			setup::matches_local(six, setup::retained) && setup::matches_local(eight, setup::discarded) &&
			setup::matches_local(inherited, nested::original_local) && setup::matches_local(redone, setup::discarded);
}

inline bool masked_inheritance() {
	auto history = setup::author_masked();
	if (!history || !lamps::committed_state(*history, 2, 1, 0, false)) {
		return false;
	}
	SceneCookCache cache;
	const auto before = setup::select_masked(*history);
	const auto original = produce(cache, *history, setup::select_masked, 1);
	if (!setup::matches_masked(*history, original, false) || !setup::promote(*history) ||
			!lamps::committed_state(*history, 3, 2, 0, true) || !refused(cache, *history, before, 1)) {
		return false;
	}
	const auto after = setup::select_masked(*history);
	const auto changed = produce(cache, *history, setup::select_masked, 2);
	if (!setup::matches_masked(*history, changed, true) || !history->undo(3) ||
			!lamps::committed_state(*history, 4, 1, 1, false) || !refused(cache, *history, after, 2) ||
			!refused(cache, *history, before, 2) || !setup::matches_masked(*history, original, false)) {
		return false;
	}
	const auto rollback = setup::select_masked(*history);
	const auto restored = produce(cache, *history, setup::select_masked, 3);
	if (!setup::matches_masked(*history, restored, false) || restored->get() == original->get() ||
			!history->redo(4) || !lamps::committed_state(*history, 5, 2, 0, true) ||
			!refused(cache, *history, rollback, 3) || !refused(cache, *history, after, 3)) {
		return false;
	}
	const auto redone = produce(cache, *history, setup::select_masked, 4);
	return setup::matches_masked(*history, redone, true) && setup::matches_masked(*history, changed, true) &&
			redone->get() != changed->get() && original->get()->scene == restored->get()->scene &&
			original->get()->scene[8] == Record{ 9, 8, lamps::old_local } &&
			original->get()->scene[11] == Record{ 12, 11, lamps::old_local };
}

} // namespace egp::native_world_test::cook_cache_prefab_cases

inline bool run_cook_cache_prefab_cases() {
	namespace cases = egp::native_world_test::cook_cache_prefab_cases;
	const bool owners = cases::independent_owners();
	const bool masks = cases::masked_inheritance();
	return owners && masks;
}
