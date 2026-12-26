#pragma once

#include "core/egp_world/document_history.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <optional>

namespace egp::native_world_test::history_branch_cases {

using namespace documents;

inline constexpr Pin pin{ Doc{ 1 }, 1 };
inline constexpr Instance owner{ 1 };
inline constexpr Object root{ 1 };
inline const Key key{ owner, {}, root };
inline const Target translation{ key, Component::transform, Field::local, {} };
inline constexpr StableId stable = 41;
inline constexpr StableId floor = 91;
inline constexpr Vec3 initial_edit{ 2, 0, 0 };
inline constexpr Vec3 redo_edit{ 5, 0, 0 };
inline constexpr Vec3 refused_edit{ 7, 0, 0 };
inline constexpr Vec3 branch_edit{ 9, 0, 0 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world history branch: " << description << '\n';
	}
	return condition;
}

inline bool exact_state(const History &history, std::uint64_t revision, std::size_t undo, std::size_t redo,
		std::uint64_t draft_revision, Vec3 local) {
	const Draft &draft = history.current();
	return history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo &&
			draft.revision() == draft_revision && draft.high_water() == floor && draft.id(key) == stable &&
			draft.explicit_value(translation) == local && draft.conflicts().empty() &&
			draft.activation_snapshot() == Snapshot{ { stable, 0, local } };
}

inline std::optional<Checkpoint> seed_checkpoint() {
	const Scene scene{ pin, owner, { { pin, { { root, {}, {}, "Root" } }, {} } } };
	const auto draft = Draft::rehydrate(scene, { { key, stable } }, {}, floor);
	if (!draft) {
		return {};
	}
	History source(*draft);
	if (!source.commit(1, { Property{ translation, {}, initial_edit } })) {
		return {};
	}
	return source.save_authoring();
}

inline bool run() {
	const auto seed = seed_checkpoint();
	if (!check(seed.has_value(), "save the initial override from a scoped History")) {
		return false;
	}
	auto reopened = History::reopen_authoring(*seed);
	if (!check(reopened && exact_state(*reopened, 1, 0, 0, 2, initial_edit),
				"reopen the initial exact state with a fresh cursor") ||
			!check(reopened->commit(1, { Property{ translation, initial_edit, redo_edit } }) &&
						exact_state(*reopened, 2, 1, 0, 3, redo_edit) && reopened->undo(2) &&
						exact_state(*reopened, 3, 0, 1, 2, initial_edit),
				"create a redo entry after reopening, then select its predecessor")) {
		return false;
	}

	if (!check(!reopened->commit(3, {
						Property{ translation, initial_edit, refused_edit },
						Property{ translation, initial_edit, branch_edit },
				}) && exact_state(*reopened, 3, 0, 1, 2, initial_edit),
				"refuse a stale second edit without publishing its valid prefix or discarding redo")) {
		return false;
	}
	const auto after_refusal = reopened->save_authoring();
	auto refusal_reopen = after_refusal ? History::reopen_authoring(*after_refusal) : nullptr;
	if (!check(refusal_reopen && exact_state(*refusal_reopen, 1, 0, 0, 2, initial_edit),
				"save and reopen immediately after refusal with no speculative override") ||
			!check(reopened->redo(3) && exact_state(*reopened, 4, 1, 0, 3, redo_edit) &&
						reopened->undo(4) && exact_state(*reopened, 5, 0, 1, 2, initial_edit),
				"the original redo value survives both refusal and intervening capture") ||
			!check(reopened->commit(5, { Property{ translation, initial_edit, branch_edit } }) &&
						!reopened->redo(6) && exact_state(*reopened, 6, 1, 0, 3, branch_edit),
				"a successful replacement branch alone removes the old redo entry")) {
		return false;
	}

	const auto branch = reopened->save_authoring();
	reopened.reset();
	auto branch_reopen = branch ? History::reopen_authoring(*branch) : nullptr;
	auto seed_reopen = History::reopen_authoring(*seed);
	return check(branch_reopen && seed_reopen && exact_state(*branch_reopen, 1, 0, 0, 3, branch_edit) &&
						exact_state(*seed_reopen, 1, 0, 0, 2, initial_edit),
			"the replacement branch reopens exactly while the original checkpoint remains unchanged");
}

} // namespace egp::native_world_test::history_branch_cases

inline bool run_history_branch_cases() {
	return egp::native_world_test::history_branch_cases::run();
}
