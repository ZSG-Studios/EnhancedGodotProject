#pragma once

#include "authoring_image_conflict_cases.h"
#include "core/egp_world/inspector.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <memory>
#include <optional>

namespace egp::native_world_test::authoring_discard_panel_cases {

using namespace documents;
namespace seed = authoring_image_conflict_cases;
using View = std::shared_ptr<const Hierarchy>;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world discard panel: " << description << '\n';
	}
	return condition;
}

inline bool unsupported_row(const Conflict &row) {
	return row.reason == ConflictReason::UnsupportedField && seed::same_target(row.target, seed::unsupported);
}

// Resolve the displayed row by its full target and reason, independent of list order.
inline std::optional<std::size_t> missing_index(const View &view, std::uint64_t revision) {
	if (!view || view->revision != revision || view->conflicts.size() != 2) {
		return {};
	}
	for (std::size_t i = 0; i < 2; ++i) {
		const auto &row = view->conflicts[i];
		if (row.reason == ConflictReason::MissingObject && seed::same_target(row.target, seed::missing) &&
				unsupported_row(view->conflicts[1 - i])) {
			return i;
		}
	}
	return {};
}

inline bool run() {
	const auto image = seed::capture_conflicted_image();
	const auto owner = image ? decode_authoring(*image) : nullptr;
	const auto other = image ? decode_authoring(*image) : nullptr;
	if (!check(owner && other && owner.get() != other.get() && seed::conflict_state(owner->current()) &&
						seed::conflict_state(other->current()),
				"load two independent histories with both explicit conflicts")) {
		return false;
	}

	// Histories outlive the panels. Keep owned views across edits, never references into current().
	Inspector panel(*owner);
	Inspector foreign(*other);
	const auto original = panel.conflict_view();
	const auto external = foreign.conflict_view();
	const auto missing = missing_index(original, 1);
	const auto foreign_missing = missing_index(external, 1);
	if (!check(missing && foreign_missing && !panel.inspect() && !owner->current().id(seed::missing.key),
				"find the orphan row without selecting a live object")) {
		return false;
	}
	const auto copied = std::make_shared<const Hierarchy>(*original);
	if (!check(!panel.discard_conflict(external, *foreign_missing) && !panel.discard_conflict(copied, *missing) &&
						!panel.discard_conflict({}, 0) && !panel.discard_conflict(original, original->conflicts.size()) &&
						owner->revision() == 1 && owner->undo_count() == 0 && owner->redo_count() == 0 &&
						other->revision() == 1 && other->undo_count() == 0 &&
						seed::conflict_state(owner->current()) && seed::conflict_state(other->current()),
				"reject foreign, copied, null and out-of-range choices without editing either owner")) {
		return false;
	}

	// Before refresh the cached pointer can still match. The surviving row has
	// a valid prior value, so only checking that the override exists is insufficient.
	if (!check(panel.discard_conflict(original, *missing) && !panel.discard_conflict(original, 1 - *missing),
				"discard the orphan once and reject the old list before refresh")) {
		return false;
	}
	const auto partial = panel.conflict_view();
	if (!check(partial && partial != original && partial->revision == 2 && partial->conflicts.size() == 1 &&
						unsupported_row(partial->conflicts.front()) && missing_index(original, 1) == missing &&
						owner->revision() == 2 && owner->undo_count() == 1 && owner->redo_count() == 0 &&
						owner->current().revision() == 5 && !owner->current().explicit_value(seed::missing) &&
						owner->current().explicit_value(seed::unsupported) == seed::unsupported_value &&
						!owner->current().activation_snapshot(),
				"retain only the unsupported override and keep the original view intact")) {
		return false;
	}

	if (!check(panel.undo(partial->revision) && !panel.discard_conflict(partial, 0),
				"undo through the panel and refuse the pre-undo choice")) {
		return false;
	}
	const auto restored = panel.conflict_view();
	return check(missing_index(restored, 3).has_value() && restored != original && restored != partial &&
					!panel.discard_conflict(original, *missing) && owner->revision() == 3 &&
					owner->undo_count() == 0 && owner->redo_count() == 1 && seed::conflict_state(owner->current()) &&
					other->revision() == 1 && seed::conflict_state(other->current()),
			"restore both exact rows and values without reviving stale views or consuming redo");
}

} // namespace egp::native_world_test::authoring_discard_panel_cases

inline bool run_authoring_discard_panel_cases() {
	return egp::native_world_test::authoring_discard_panel_cases::run();
}
