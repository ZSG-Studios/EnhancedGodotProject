#pragma once

#include "authoring_image_conflict_cases.h"

#include <iostream>

namespace egp::native_world_test::authoring_discard_rejection_cases {

using namespace documents;
namespace seed = authoring_image_conflict_cases;
namespace fixture = authoring_snapshot_cases;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world discard rejection: " << description << '\n';
	}
	return condition;
}

inline bool run() {
	const auto image = seed::capture_conflicted_image();
	const auto history = image ? decode_authoring(*image) : nullptr;
	const Conflict missing{ seed::missing, ConflictReason::MissingObject };
	const Conflict unsupported{ seed::unsupported, ConflictReason::UnsupportedField };
	const Target local = fixture::translation(fixture::selected);
	if (!check(history && image->bindings.size() == 4 && seed::conflict_state(history->current()) &&
						history->discard_conflict(1, missing, seed::missing_value) &&
						!history->current().explicit_value(seed::missing) && history->undo(2),
				"create a real pending redo that would remove the missing object override")) {
		return false;
	}

	const auto preserved = [&] {
		const Draft &draft = history->current();
		for (const auto &binding : image->bindings) {
			if (draft.id(binding.key) != binding.id) {
				return false;
			}
		}
		return draft.high_water() == 100 && draft.explicit_value(local) == fixture::migrated;
	};
	const auto pending = [&] {
		return history->revision() == 3 && history->undo_count() == 0 && history->redo_count() == 1 &&
				seed::conflict_state(history->current()) && preserved();
	};
	const auto reject = [&](std::uint64_t revision, const Conflict &request, Vec3 before, const char *description) {
		return check(!history->discard_conflict(revision, request, before) && pending(), description);
	};
	if (!check(pending(), "undo restores both conflicts, their explicit values and all bindings") ||
			!check(!history->commit(history->revision(), { Property{ local, fixture::migrated, Vec3{ 0, 8, 0 } } }) &&
							pending(),
					"ordinary local edit on a conflicted draft preserves the pending redo") ||
			!reject(1, missing, seed::missing_value, "the original revision stays stale after undo") ||
			!reject(3, missing, { 4, 5, 7 }, "wrong prior value") ||
			!reject(3, { seed::missing, unsupported.reason }, seed::missing_value, "wrong reason") ||
			!reject(3, { local, unsupported.reason }, fixture::migrated, "valid explicit local on the same object")) {
		return false;
	}

	// Change one Target coordinate at a time while retaining the real reason and prior.
	const auto mismatch = [&](Target target, const char *description) {
		return reject(3, { target, missing.reason }, seed::missing_value, description);
	};
	Target wrong = seed::missing;
	wrong.key.scene = Instance{ 2 };
	if (!mismatch(wrong, "wrong instance")) {
		return false;
	}
	wrong = seed::missing;
	wrong.key.path.front() = fixture::right;
	if (!mismatch(wrong, "wrong outer placement with the same inner path")) {
		return false;
	}
	wrong = seed::missing;
	wrong.key.path.back() = Placement{ 31 };
	if (!mismatch(wrong, "wrong inner placement with the same instance and outer placement")) {
		return false;
	}
	wrong = seed::missing;
	wrong.key.object = Object{ 998 };
	if (!mismatch(wrong, "wrong object")) {
		return false;
	}
	wrong = seed::missing;
	wrong.component = Component{ 2 };
	if (!mismatch(wrong, "wrong component")) {
		return false;
	}
	wrong = seed::missing;
	wrong.field = Field{ 77 };
	if (!mismatch(wrong, "wrong field")) {
		return false;
	}
	wrong = seed::missing;
	wrong.element = Element{ 1 };
	if (!mismatch(wrong, "unexpected element")) {
		return false;
	}

	const auto alternate = [&] {
		const Draft &draft = history->current();
		const auto &conflicts = draft.conflicts();
		return draft.revision() == 5 && history->undo_count() == 1 && history->redo_count() == 0 &&
				conflicts.size() == 1 && conflicts.front().reason == missing.reason &&
				seed::same_target(conflicts.front().target, missing.target) &&
				draft.explicit_value(missing.target) == seed::missing_value &&
				!draft.explicit_value(unsupported.target) && !draft.activation_snapshot() && preserved();
	};
	return check(history->discard_conflict(3, unsupported, seed::unsupported_value) &&
							history->revision() == 4 && alternate() && !history->redo(4) &&
							history->revision() == 4 && alternate(),
					"alternate discard removes the old redo and preserves the unrelated conflict") &&
			check(history->undo(4) && history->revision() == 5 && seed::conflict_state(history->current()) &&
							history->redo(5) && history->revision() == 6 && alternate(),
					"redo now restores only the alternate branch");
}

} // namespace egp::native_world_test::authoring_discard_rejection_cases

inline bool run_authoring_discard_rejection_cases() {
	return egp::native_world_test::authoring_discard_rejection_cases::run();
}
