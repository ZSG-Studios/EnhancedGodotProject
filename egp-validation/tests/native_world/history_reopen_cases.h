#pragma once

#include "core/egp_world/document_migration.h"
#include "core/egp_world/scene_operations.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <limits>
#include <map>
#include <optional>
#include <string_view>
#include <vector>

namespace egp::native_world_test::history_reopen_cases {

using namespace documents;

inline constexpr Pin pin{ Doc{ 1 }, 1 };
inline constexpr Instance owner{ 1 };
inline constexpr Object a{ 1 };
inline constexpr Object b{ 2 };
inline constexpr Object c{ 3 };
inline constexpr Field extension{ 99 };
inline constexpr Vec3 inherited{ 0, 3, 0 };
inline constexpr Vec3 migrated{ 0, 5, 0 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world history reopen: " << description << '\n';
	}
	return condition;
}

inline Scene source_scene() {
	return { pin, owner, { { pin, {
		{ a, {}, inherited, "A" }, { b, a, { 1, 0, 0 }, "B" }, { c, {}, {}, "C" },
	}, {} } } };
}

inline std::map<Key, StableId> sparse_ids() {
	return { { { owner, {}, a }, 90 }, { { owner, {}, b }, 7 }, { { owner, {}, c }, 42 } };
}

inline Snapshot source_records() {
	return { { 7, 90, { 1, 0, 0 } }, { 42, 0, {} }, { 90, 0, inherited } };
}

inline bool sparse_state(const Draft &draft) {
	return draft.id({ owner, {}, a }) == StableId{ 90 } && draft.id({ owner, {}, b }) == StableId{ 7 } &&
			draft.id({ owner, {}, c }) == StableId{ 42 } && draft.activation_snapshot() == source_records();
}

inline bool fresh_cursor(const History &history) {
	return history.revision() == 1 && history.undo_count() == 0 && history.redo_count() == 0;
}

inline bool check_allocation_reopen() {
	const auto draft = Draft::rehydrate(source_scene(), sparse_ids(), {}, 104);
	if (!check(draft && sparse_state(*draft), "import the sparse root and child bindings at floor 104")) {
		return false;
	}

	std::optional<Checkpoint> undone;
	std::optional<Checkpoint> branched;
	std::optional<SceneCandidate> pending_prior_owner;
	const InsertNode insert{ {}, "New root" };
	{
		History source(*draft);
		const auto allocated = stage_scene(source, 1, 0, insert, 204);
		const auto foreign = stage_scene(source, 1, 0, insert, 205);
		if (!check(allocated && allocated->selection_after == 205 && foreign && foreign->selection_after == 206,
					"stage the committed allocation and a comparable pending prior-owner candidate")) {
			return false;
		}
		pending_prior_owner.emplace(*foreign);
		if (!check(source.commit_bound_scene(1, *allocated) && source.current().high_water() == 205 &&
						source.undo(2) && sparse_state(source.current()) && source.current().high_water() == 104,
					"undo returns to the sparse Draft floor while History retains the reservation")) {
			return false;
		}
		undone = source.save_authoring();
		if (!check(undone && source.revision() == 3 && source.undo_count() == 0 && source.redo_count() == 1 &&
						source.current().high_water() == 104 && source.redo(3) &&
						source.current().id({ owner, {}, Object{ 4 } }) == StableId{ 205 } && source.undo(4),
					"owner capture preserves source redo and its original allocation") ||
				!check(source.commit(5, { Rename{ pin, a, "Branched" } }) && source.revision() == 6 &&
								source.undo_count() == 1 && source.redo_count() == 0 &&
								source.current().high_water() == 104 && sparse_state(source.current()),
						"a name-only branch discards redo without changing the selected Draft floor")) {
			return false;
		}
		branched = source.save_authoring();
	}

	const auto verify = [&](const Checkpoint &checkpoint, std::string_view name, std::uint64_t draft_revision,
								const SceneCandidate *foreign) {
		auto reopened = History::reopen_authoring(checkpoint, 0);
		if (!check(reopened && fresh_cursor(*reopened) && reopened->retained_field_limit() == 0 &&
						sparse_state(reopened->current()) && reopened->current().high_water() == 205 &&
						reopened->current().revision() == draft_revision &&
						std::string_view(reopened->current().scene().definitions[0].nodes[0].label) == name,
					"fresh owner retains the saved branch and allocation floor at zero metadata budget")) {
			return false;
		}

		const auto next = stage_scene(*reopened, 1, 0, insert);
		if (!check(next && next->selection_after == 206 && next->high_water == 206 &&
						next->records.back() == Record{ 206, 0, {} },
					"reopen allocates 206 instead of reusing the undone ID")) {
			return false;
		}
		if (foreign && !check(foreign->revision == next->revision && foreign->records == next->records &&
						!reopened->commit_bound_scene(1, *foreign) && fresh_cursor(*reopened) &&
						sparse_state(reopened->current()), "matching pending candidate from the prior owner is rejected")) {
			return false;
		}
		return check(reopened->commit_bound_scene(1, *next) &&
							reopened->current().id({ owner, {}, Object{ 4 } }) == StableId{ 206 } &&
							reopened->current().activation_snapshot() == next->records,
				"fresh owner publishes its own candidate with the reopened sparse identity intact");
	};
	if (!check(undone && branched && pending_prior_owner, "both owned checkpoints survive the source") ||
			!verify(*undone, "A", 1, &*pending_prior_owner) || !verify(*branched, "Branched", 2, nullptr)) {
		return false;
	}
	constexpr auto maximum = (std::numeric_limits<StableId>::max)();
	const auto exhausted = Draft::rehydrate(source_scene(), sparse_ids(), {}, maximum);
	if (!check(exhausted.has_value(), "a maximum floor still permits an exact Draft")) {
		return false;
	}
	const History exhausted_source(*exhausted);
	const auto saved = exhausted_source.save_authoring();
	if (!check(saved.has_value(), "save an exhausted ID range without incrementing it")) {
		return false;
	}
	auto reopened = History::reopen_authoring(*saved, 0);
	return check(reopened && reopened->current().high_water() == maximum && sparse_state(reopened->current()) &&
						!stage_scene(*reopened, 1, 0, insert) && fresh_cursor(*reopened),
			"an exhausted allocation floor reopens and rejects insertion without wrapping");
}

inline bool retained_identity(const History &history, std::optional<Vec3> explicit_local) {
	const Key key{ owner, {}, a };
	const Target target{ key, Component::transform, Field::local, {} };
	const Draft &draft = history.current();
	const auto group = draft.authored_fields(key);
	const std::vector<AuthoredField> fields{
		{ Field::local, true, inherited },
		{ extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
	};
	return sparse_state(draft) && draft.explicit_value(target) == explicit_local && group &&
			!(group->key < key) && !(key < group->key) && group->component == Component::transform &&
			group->version == 2 && group->fields == fields && !draft.authored_fields({ owner, {}, b }) &&
			!draft.authored_fields({ owner, {}, c });
}

inline bool check_override_reopen() {
	const auto draft = Draft::rehydrate(source_scene(), sparse_ids(), {}, 104);
	if (!check(draft.has_value(), "prepare sparse Draft for override identity")) {
		return false;
	}

	const Key key{ owner, {}, a };
	const Target target{ key, Component::transform, Field::local, {} };
	std::optional<Checkpoint> inherited_checkpoint;
	{
		History source(*draft);
		const AuthoredFields group{ key, Component::transform, 2, {
			{ Field::local, true, migrated }, { extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
		} };
		const std::vector<FieldSchema> schemas{
			{ Component::transform, 2, { { Field::local, "translation", Vec3{}, FieldUnit::Metres, true } }, {} },
		};
		if (!check(apply_document_migration(source, 1, 90, group, schemas).status == DocumentMigrationStatus::Applied &&
						source.commit(2, { Property{ target, migrated, {} } }) &&
						retained_identity(source, {}), "clear the explicit local while retaining the opaque bytes")) {
			return false;
		}
		inherited_checkpoint = source.save_authoring();
	}
	if (!check(inherited_checkpoint && !History::reopen_authoring(*inherited_checkpoint, 0),
				"zero budget rejects retained metadata without consuming the checkpoint")) {
		return false;
	}

	std::optional<Checkpoint> equal_checkpoint;
	{
		auto reopened = History::reopen_authoring(*inherited_checkpoint);
		if (!check(reopened && fresh_cursor(*reopened) && reopened->current().revision() == 3 &&
						retained_identity(*reopened, {}), "first reopen retains inheritance and the exact extension") ||
				!check(reopened->commit(1, { Property{ target, {}, inherited } }) &&
								reopened->revision() == 2 && reopened->undo_count() == 1 &&
								reopened->current().revision() == 4 && retained_identity(*reopened, inherited),
						"an equal-valued explicit local changes override presence, not the effective pose or bytes")) {
			return false;
		}
		equal_checkpoint = reopened->save_authoring();
	}

	if (!check(equal_checkpoint.has_value(), "capture the explicit equal-valued checkpoint")) {
		return false;
	}
	auto inherited_again = History::reopen_authoring(*inherited_checkpoint);
	auto explicit_again = History::reopen_authoring(*equal_checkpoint);
	return check(inherited_again && explicit_again && fresh_cursor(*inherited_again) && fresh_cursor(*explicit_again) &&
						inherited_again->current().revision() == 3 && explicit_again->current().revision() == 4 &&
						retained_identity(*inherited_again, {}) && retained_identity(*explicit_again, inherited),
			"second round trip keeps distinct override presence with identical poses and untouched optional bytes");
}

} // namespace egp::native_world_test::history_reopen_cases

inline bool run_history_reopen_cases() {
	using namespace egp::native_world_test::history_reopen_cases;
	return check_allocation_reopen() && check_override_reopen();
}
