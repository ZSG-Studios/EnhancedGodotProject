#pragma once

#include "core/egp_world/play_session.h"
#include "scene_role_record_cases.h"

#include <iostream>
#include <optional>

namespace egp::native_world_test::scene_role_play_cases {

using namespace documents;
namespace records = scene_role_record_cases;
namespace images = authoring_image_cases;

// Only the deep image crosses the save/reopen boundary.
inline std::optional<AuthoringImage> capture() {
	const auto record = records::author();
	if (!record) {
		return {};
	}
	const auto source = records::reopen(*record);
	if (!source || !records::membership(source->current())) {
		return {};
	}
	return encode_authoring(*source);
}

inline bool empty_session(const PlaySession &play) {
	return !play.active() && !play.source_revision() && !play.runtime().epoch() &&
			play.runtime().snapshot().empty() && play.runtime().find(19) == Handle{} &&
			play.runtime().find(71) == Handle{};
}

inline bool rejects_conflict(PlaySession &play, AuthoringImage image) {
	const Target missing{ { records::instance, {}, Object{ 999 } }, Component::transform, Field::local, {} };
	const Vec3 value{ 8, 9, 10 };
	image.overrides.push_back({ missing, value });
	const auto author = decode_authoring(image);
	if (!author) {
		return false;
	}
	const auto &draft = author->current();
	if (draft.conflicts().size() != 1 || draft.conflicts().front().reason != ConflictReason::MissingObject ||
			!images::same_ordered_key(draft.conflicts().front().target, missing) ||
			draft.explicit_value(missing) != value || draft.activation_snapshot() ||
			play.start(*author) || !empty_session(play)) {
		return false;
	}
	const auto after = encode_authoring(*author);
	return author->revision() == 1 && !author->undo_count() && !author->redo_count() &&
			after && images::same_image(*after, image);
}

inline bool run() {
	const auto saved = capture();
	if (!saved || saved->version != 2 || !records::roles_match(saved->scene, {})) {
		return false;
	}
	const auto expected = *saved;
	auto author = decode_authoring(*saved);
	const Property branch{ records::local, records::edited, Vec3{ 0, 9, 0 } };
	if (!author || !author->commit(1, { branch }) || !author->undo(2)) {
		return false;
	}
	const auto unchanged = [&] {
		const auto current = encode_authoring(*author);
		return author->revision() == 3 && author->undo_count() == 0 && author->redo_count() == 1 &&
				records::membership(author->current()) && records::roles_match(author->current().scene(), {}) &&
				current && images::same_image(*current, expected) && images::same_image(*saved, expected);
	};

	World reference;
	const Snapshot rows{ { 19, 71, records::edited }, { 71, 0, { 2, 0, 0 } } };
	PlaySession play;
	auto &runtime = play.runtime();
	const auto published = [&] {
		return play.active() && play.source_revision() == 3 && runtime.epoch() != reference.epoch() &&
				runtime.snapshot() == rows && runtime.alive(runtime.find(19)) && runtime.alive(runtime.find(71)) &&
				!runtime.alive(reference.find(19)) && !reference.alive(runtime.find(71)) &&
				reference.snapshot() == rows && unchanged();
	};
	if (!unchanged() || !author->current().spawn(reference) || !empty_session(play) ||
			!rejects_conflict(play, *saved) || !play.start(*author) || !published()) {
		return false;
	}
	const auto epoch = runtime.epoch();
	const auto actor = runtime.find(19);
	const auto root = runtime.find(71);
	const Snapshot detached{ { 19, 0, { 2, 4, 0 } } };
	if (!runtime.reparent(actor, {}, Preserve::World) || !runtime.destroy(root) ||
			runtime.snapshot() != detached || reference.snapshot() != rows || !unchanged() ||
			!play.cancel(epoch) || !empty_session(play) || runtime.alive(actor) || !unchanged()) {
		return false;
	}

	if (!play.start(*author) || runtime.epoch() == epoch || runtime.alive(actor) || runtime.alive(root) ||
			play.cancel(epoch) || runtime.destroy(actor) || !published()) {
		return false;
	}
	const auto second = runtime.find(19);
	return play.cancel(runtime.epoch()) && empty_session(play) && !runtime.alive(second) &&
			reference.snapshot() == rows && unchanged();
}

} // namespace egp::native_world_test::scene_role_play_cases

inline bool run_scene_role_play_cases() {
	if (!egp::native_world_test::scene_role_play_cases::run()) {
		std::cerr << "native_world scene role Play: reopen, conflict or lifetime mismatch\n";
		return false;
	}
	return true;
}
