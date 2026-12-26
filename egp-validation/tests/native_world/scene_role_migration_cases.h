#pragma once

#include "document_migration_cases.h"
#include "scene_role_record_cases.h"

#include <iostream>
#include <optional>
#include <vector>

namespace egp::native_world_test::scene_role_migration_cases {

using namespace documents;
namespace records = scene_role_record_cases;
namespace images = authoring_image_cases;

inline bool run() {
	const auto record = records::author();
	auto history = record ? records::reopen(*record) : nullptr;
	if (!history || !records::membership(history->current())) {
		return false;
	}

	// Migration only converts fields. Establish a real retained group before
	// attempting a structural edit that can invalidate the role relationship.
	const auto schemas = document_migration_cases::translation_schemas();
	const AuthoredField extension{ document_migration_cases::extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } };
	const AuthoredFields source{ records::player, Component::transform, 1,
		{ { Field::local, true, Vec3{ 0, 500, 0 } }, extension } };
	const Vec3 migrated{ 0, 5, 0 };
	const Vec3 pending{ 1, 6, 0 };
	const auto result = apply_document_migration(*history, 1, 19, source, schemas);
	const auto before = encode_authoring(*history);
	if (result.status != DocumentMigrationStatus::Applied || result.failure || !before || before->version != 2 ||
			!records::roles_match(before->scene, {}) || before->retained.size() != 1 ||
			before->retained.front().owner != 19 || before->retained.front().version != 2 ||
			before->retained.front().optional != std::vector<AuthoredField>{ extension } ||
			history->current().explicit_value(records::local) != migrated) {
		return false;
	}

	World world;
	if (!history->current().publish(world)) {
		return false;
	}
	const auto epoch = world.epoch();
	const auto player = world.find(19);
	const auto game = world.find(71);
	const auto events = world.events();
	const Snapshot rows{ { 19, 71, migrated }, { 71, 0, { 2, 0, 0 } } };
	const auto untouched = [&] {
		return world.epoch() == epoch && world.find(19) == player && world.find(71) == game &&
				world.alive(player) && world.alive(game) && world.parent(player) == game &&
				world.snapshot() == rows && world.events() == events;
	};

	const Property edit{ records::local, migrated, pending };
	const documents::Reparent detach{ records::entry, records::player.object, records::game.object,
		std::nullopt, Preserve::Local };
	const std::vector<Operation> batch{ edit, detach };
	if (!untouched() || !history->commit(2, { edit })) {
		return false;
	}
	const auto redo = encode_authoring(*history);
	if (!redo || history->current().explicit_value(records::local) != pending || !history->undo(3)) {
		return false;
	}
	const auto unchanged = [&] {
		const auto image = encode_authoring(*history);
		return history->revision() == 4 && history->undo_count() == 1 && history->redo_count() == 1 &&
				image && images::same_image(*image, *before) && records::roles_match(history->current().scene(), {}) &&
				history->current().activation_snapshot() == rows && untouched();
	};

	// The entry definition permits two spatial roots. Only the role-bearing
	// counterpart requires the player and game to have one placed root.
	auto plain = *before;
	plain.version = 1;
	plain.scene.roles.reset();
	auto control = decode_authoring(plain);
	const Snapshot detached{ { 19, 0, pending }, { 71, 0, { 2, 0, 0 } } };
	if (!control || !control->commit(control->revision(), batch) ||
			control->current().activation_snapshot() != detached || !unchanged() ||
			history->commit(4, batch) || !unchanged()) {
		return false;
	}

	// Recombine the accepted spatial result with the original roles. The
	// strict image path includes the override, sparse IDs and migrated bytes.
	auto mixed = encode_authoring(*control);
	if (!mixed || mixed->version != 1 || mixed->scene.roles || !decode_authoring(*mixed) ||
			mixed->retained.size() != 1 || mixed->retained.front().owner != 19 ||
			mixed->retained.front().version != 2 || mixed->retained.front().optional != before->retained.front().optional) {
		return false;
	}
	mixed->version = before->version;
	mixed->scene.roles = before->scene.roles;
	if (!valid_authoring_envelope(mixed->version, mixed->scene) || decode_authoring(*mixed) || !unchanged()) {
		return false;
	}
	// A failed strict reopen yields no Draft. Exercise the public publication
	// guard separately on the same invalid scene topology.
	const Draft invalid(mixed->scene);
	if (invalid.activation_snapshot() || invalid.publish(world) || !unchanged() || !history->redo(4)) {
		return false;
	}
	const auto replayed = encode_authoring(*history);
	return replayed && images::same_image(*replayed, *redo) && history->revision() == 5 &&
			history->undo_count() == 2 && !history->redo_count() && untouched();
}

} // namespace egp::native_world_test::scene_role_migration_cases

inline bool run_scene_role_migration_cases() {
	if (!egp::native_world_test::scene_role_migration_cases::run()) {
		std::cerr << "native_world scene role migration: mixed reparent rejection or publication mismatch\n";
		return false;
	}
	return true;
}
