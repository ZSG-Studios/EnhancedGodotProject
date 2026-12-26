#pragma once

#include "authoring_image_cases.h"
#include "scene_role_cases.h"
#include "core/egp_world/authoring_json_writer.h"
#include "core/egp_world/authoring_record.h"

#include <iostream>
#include <optional>
#include <string>
#include <utility>

namespace egp::native_world_test::scene_export_cases {

using namespace documents;
namespace fixture = scene_role_cases;
namespace images = authoring_image_cases;

static_assert(Component::transform == Component{ 1 } && Field::local == Field{ 1 });
inline const Target player_local{ fixture::player_key, Component::transform, Field::local, std::nullopt };
inline constexpr Vec3 edited{ 0, 4, 0 };
inline const scene_roles::Expected expected{ { Doc{ 31 }, 4 }, Instance{ 9 }, Object{ 40 }, Object{ 7 } };

struct Result {
	AuthoringImage image;
	std::string text;
	Snapshot activation;
	scene_roles::SceneObservation roles;
};

inline std::optional<Result> capture(const History &history, const scene_roles::Roles &roles) {
	auto image = encode_authoring(history);
	auto activation = history.current().activation_snapshot();
	auto observed = scene_roles::observe(history.current(), roles, expected);
	if (!image || !activation || !observed) {
		return {};
	}
	auto text = data::write_authoring_json(*image);
	if (!text || text->empty()) {
		return {};
	}
	return Result{ std::move(*image), std::move(*text), std::move(*activation), std::move(*observed) };
}

inline std::optional<Result> author() {
	auto draft = fixture::make_draft();
	if (!draft) {
		return {};
	}
	History history(std::move(*draft));
	if (!history.commit(history.revision(), { Property{ player_local, std::nullopt, edited } })) {
		return {};
	}
	auto result = capture(history, fixture::default_roles());
	const Snapshot pinned{ { 19, 71, edited }, { 71, 0, { 2, 0, 0 } } };
	if (!result || result->activation != pinned || !fixture::matches(result->roles, expected.identities, {}) ||
			history.current().id(fixture::game_key) != 71 || history.current().id(player_local.key) != 19) {
		return {};
	}
	const auto &image = result->image;
	if (image.high_water != 100 || image.bindings.size() != 2 || image.overrides.size() != 1 ||
			!images::same_ordered_key(image.overrides.front().target, player_local) ||
			image.overrides.front().value != edited || image.scene.definitions.size() != 1) {
		return {};
	}
	const auto &nodes = image.scene.definitions.front().nodes;
	if (nodes.size() != 2 || nodes.front().id != fixture::player || nodes.front().local != Vec3{ 0, 3, 0 }) {
		return {};
	}
	return result;
}

// Roles are independent fixture inputs. The typed record owns the document only.
inline std::optional<Result> reopen(const AuthoringRecord &record, const scene_roles::Roles &roles) {
	const auto image = make_authoring_image(record);
	if (!image) {
		return {};
	}
	const auto history = decode_authoring(*image);
	if (!history || history->undo_count() || history->redo_count()) {
		return {};
	}
	return capture(*history, roles);
}

inline bool agrees(const Result &editor, const Result &candidate) {
	return images::same_image(editor.image, candidate.image) && editor.text == candidate.text &&
			editor.activation == candidate.activation && fixture::matches(candidate.roles, expected.identities, {});
}

inline bool check(bool passed, const char *description) {
	if (!passed) {
		std::cerr << "native_world scene export comparison: " << description << '\n';
	}
	return passed;
}

inline bool run() {
	// The editor History is destroyed before any independent reopen.
	const auto editor = author();
	if (!check(editor.has_value(), "author the pinned Player override")) {
		return false;
	}
	const auto record = make_authoring_record(editor->image);
	const auto clean = [&] {
		const auto loaded = reopen(record, fixture::default_roles());
		return loaded && agrees(*editor, *loaded);
	};
	if (!check(clean(), "match independent typed reopen")) {
		return false;
	}

	auto changed = record;
	for (auto &binding : changed.bindings) {
		binding.id = binding.id == 71 ? 37 : 83;
	}
	const auto remapped = reopen(changed, fixture::default_roles());
	const Snapshot other_ids{ { 37, 0, { 2, 0, 0 } }, { 83, 37, edited } };
	if (!check(remapped && remapped->activation == other_ids &&
					fixture::matches(remapped->roles, expected.identities, {}) && !agrees(*editor, *remapped),
				"identical roles cannot hide remapped entity IDs")) {
		return false;
	}

	changed = record;
	changed.scene.definitions.front().nodes.front().local = edited;
	changed.overrides.clear();
	const auto folded = reopen(changed, fixture::default_roles());
	if (!check(folded && folded->activation == editor->activation &&
					fixture::matches(folded->roles, expected.identities, {}) && folded->image.overrides.empty() &&
					!images::same_image(editor->image, folded->image) && !agrees(*editor, *folded),
				"equal transforms cannot replace an explicit override with an inherited value")) {
		return false;
	}

	changed = record;
	changed.overrides.front().target.component = Component{ 99 };
	const auto unsupported = make_authoring_image(changed);
	if (!unsupported) {
		return check(false, "preserve the unsupported component in the typed image");
	}
	const auto conflicted = decode_authoring(*unsupported);
	if (!check(conflicted && conflicted->current().conflicts().size() == 1 &&
					conflicted->current().conflicts().front().reason == ConflictReason::UnsupportedField &&
					images::same_ordered_key(conflicted->current().conflicts().front().target, changed.overrides.front().target) &&
					!conflicted->current().activation_snapshot() && !capture(*conflicted, fixture::default_roles()),
				"an editable component conflict must block activation")) {
		return false;
	}

	auto roles = fixture::default_roles();
	roles.trees.front().override_names.push_back("tree_note");
	const auto extra = reopen(record, roles);
	return check(extra && images::same_image(editor->image, extra->image) && editor->text == extra->text &&
					editor->activation == extra->activation && fixture::matches(extra->roles, expected.identities, { "tree_note" }) &&
					!agrees(*editor, *extra), "unchanged document cannot hide an added tree override") &&
			check(clean(), "repeat the original comparison after all mutations");
}

} // namespace egp::native_world_test::scene_export_cases

inline bool run_scene_export_cases() {
	return egp::native_world_test::scene_export_cases::run();
}
