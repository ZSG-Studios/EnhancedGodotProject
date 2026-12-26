#pragma once

#include "core/egp_world/tag_snapshot.h"

#include <iostream>
#include <optional>
#include <vector>

namespace egp::native_world_test::tag_snapshot_cases {

inline constexpr TagId visible{ 41 };
inline constexpr TagId selected{ 42 };
inline constexpr TagId empty{ 43 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world tag snapshot: " << description << '\n';
	}
	return condition;
}

inline bool check_transfer() {
	TypeRegistry registry;
	World source;
	World replacement;
	const Handle high = source.create(20);
	const Handle low = source.create(10);
	if (!check(source.alive(high) && source.alive(low) &&
						registry.register_type({ 50, "test.payload", 1, ValueKind::StableId }) == RegistrationResult::Added &&
						registry.freeze() && replacement.restore(source.snapshot()),
				"freeze the payload registry and restore the entities into a distinct World")) {
		return false;
	}

	auto active = TagState::create(source, registry, { empty, visible, selected }, 3);
	if (!check(active && active->store().add(high, visible) && active->store().add(low, visible) &&
						active->store().add(low, selected),
				"populate three pairs in reverse owner order with an explicitly empty tag")) {
		return false;
	}

	const TagSnapshot expected{ { visible, { 10, 20 } }, { selected, { 10 } }, { empty, {} } };
	const auto saved = active->capture();
	const auto source_events = source.events();
	const auto replacement_events = replacement.events();
	const auto replacement_snapshot = replacement.snapshot();
	const auto replacement_epoch = replacement.epoch();
	const auto unchanged = [&] {
		return active->capture() == expected && saved == expected && active->store().revision() == 3 &&
				active->store().revision(visible) == 2 && active->store().revision(selected) == 1 &&
				source.events() == source_events && replacement.events() == replacement_events &&
				replacement.epoch() == replacement_epoch && replacement.snapshot() == replacement_snapshot;
	};
	if (!check(unchanged(), "repeated capture orders tags and stable IDs without pruning or changing revisions")) {
		return false;
	}

	const auto rejects = [&](const std::optional<TagSnapshot> &candidate, const char *description) {
		return check(!active->stage(replacement, candidate) && unchanged(), description);
	};
	if (!rejects(std::nullopt, "a configured source rejects absent snapshot data") ||
			!rejects(TagSnapshot{}, "a configured source rejects explicitly empty declarations") ||
			!rejects(TagSnapshot{ { visible, { 10, 20 } }, { selected, { 10 } } },
					"an empty member list is still a required column") ||
			!rejects(TagSnapshot{ { selected, { 10 } }, { visible, { 10, 20 } }, { empty, {} } },
					"reject shuffled declaration order") ||
			!rejects(TagSnapshot{ { visible, { 10, 10 } }, { selected, { 10 } }, { empty, {} } },
					"reject duplicate stable IDs instead of coalescing members") ||
			!rejects(TagSnapshot{ { visible, { 20, 10 } }, { selected, { 10 } }, { empty, {} } },
					"reject descending member IDs") ||
			!rejects(TagSnapshot{ { visible, { 10 } }, { selected, { 10 } }, { empty, { 99 } } },
					"reject the unresolved final member after two valid columns without publishing either") ||
			!rejects(TagSnapshot{ { visible, { 10, 20 } }, { selected, { 10 } }, { empty, { 20 } } },
					"reject a fourth pair even though every member resolves") ||
			!check(!active->stage(source, saved) && unchanged(), "reject staging into the live World")) {
		return false;
	}

	auto candidate = active->stage(replacement, saved);
	const Handle new_low = replacement.find(10);
	const Handle new_high = replacement.find(20);
	if (!check(candidate && candidate->capture() == expected && candidate->store().capacity() == 3 &&
						candidate->store().revision() == 3 && replacement.alive(new_low) &&
						replacement.alive(new_high) && new_low.epoch != low.epoch &&
						candidate->store().contains(new_low, selected) && candidate->store().contains(new_high, visible) &&
						!candidate->store().contains(low, selected) && !candidate->store().remove(high, visible) &&
						!candidate->store().add(new_high, selected) && candidate->capture() == expected && unchanged(),
				"after rejection rebind the exact pairs to fresh handles with no leaked claims or extra capacity") ||
			!check(candidate->store().remove(new_low, selected) && candidate->store().add(new_high, selected) &&
							candidate->capture() == TagSnapshot{ { visible, { 10, 20 } }, { selected, { 20 } }, { empty, {} } } &&
							unchanged(),
					"releasing a pair allows a replacement member without changing the source") ||
			!check(!active->stage(replacement, saved) && unchanged(),
					"a live staged owner prevents a second writer for the same destination")) {
		return false;
	}

	candidate.reset();
	candidate = active->stage(replacement, saved);
	if (!check(candidate && candidate->capture() == expected && unchanged(),
				"discarding a candidate releases its declaration for a clean retry")) {
		return false;
	}

	if (!check(source.destroy(high) && !source.alive(high) && !active->store().contains(high, visible) &&
						active->capture() == TagSnapshot{ { visible, { 10 } }, { selected, { 10 } }, { empty, {} } } &&
						active->store().revision() == 3 && saved == expected && candidate->capture() == expected,
				"a stale member disappears only from fresh captures, with no revision or detached-copy change")) {
		return false;
	}

	active.reset();
	auto reclaimed = TagState::create(source, registry, { visible }, 1);
	return check(reclaimed && reclaimed->capture() == TagSnapshot{ { visible, {} } } &&
							reclaimed->store().add(low, visible) && candidate->capture() == expected,
					"releasing the old owner frees its declaration and leaves the staged World independent");
}

inline bool check_empty_snapshots() {
	TypeRegistry registry;
	World source;
	World replacement;
	const Handle source_owner = source.create(10);
	if (!check(registry.freeze() && source.alive(source_owner) && replacement.restore(source.snapshot()),
				"prepare live Worlds for explicit empty snapshots")) {
		return false;
	}
	const auto no_columns = TagState::create(source, registry, {}, 0);
	const auto zero_pairs = TagState::create(source, registry, { visible }, 0);
	const TagSnapshot empty_column{ { visible, {} } };
	if (!check(no_columns && zero_pairs && no_columns->capture().empty() && zero_pairs->capture() == empty_column &&
						!no_columns->stage(replacement, std::nullopt) &&
						!zero_pairs->stage(replacement, TagSnapshot{}) &&
						!zero_pairs->stage(replacement, TagSnapshot{ { visible, { 10 } } }),
				"distinguish absent data, zero columns, and a declared column with zero pair capacity")) {
		return false;
	}
	const auto staged_no_columns = no_columns->stage(replacement, TagSnapshot{});
	const auto staged_zero_pairs = zero_pairs->stage(replacement, empty_column);
	return check(staged_no_columns && staged_no_columns->capture().empty() &&
							staged_zero_pairs && staged_zero_pairs->capture() == empty_column &&
							staged_zero_pairs->store().capacity() == 0 && staged_zero_pairs->store().revision() == 0,
					"stage each explicit empty form under its matching declaration");
}

} // namespace egp::native_world_test::tag_snapshot_cases

inline bool run_tag_snapshot_cases() {
	using namespace egp::native_world_test::tag_snapshot_cases;
	const bool transfer = check_transfer();
	const bool empty_snapshots = check_empty_snapshots();
	return transfer && empty_snapshots;
}
