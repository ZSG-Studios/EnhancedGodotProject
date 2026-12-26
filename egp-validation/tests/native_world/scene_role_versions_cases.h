#pragma once

#include "scene_role_record_cases.h"

#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>

namespace egp::native_world_test::scene_role_versions_cases {

using namespace documents;
namespace images = authoring_image_cases;
namespace records = scene_role_record_cases;

inline bool reopens_and_projects(const AuthoringImage &input, std::uint32_t version, bool has_roles) {
	if (input.version != version || input.scene.roles.has_value() != has_roles) {
		return false;
	}
	const auto record = make_authoring_record(input);
	const auto reversed = make_authoring_image(record);
	if (record.version != version || record.scene.roles.has_value() != has_roles ||
			!reversed || !images::same_image(input, *reversed)) {
		return false;
	}
	const auto reopened = decode_authoring(*reversed);
	if (!reopened || !records::membership(reopened->current()) ||
			reopened->current().scene().roles.has_value() != has_roles) {
		return false;
	}
	const auto projected = encode_authoring(*reopened);
	if (!projected || projected->version != version || !images::same_image(input, *projected)) {
		return false;
	}
	const auto projected_record = make_authoring_record(*projected);
	return projected_record.version == version && projected_record.scene.roles.has_value() == has_roles;
}

inline bool refuses_at_both_boundaries(const AuthoringImage &candidate, const char *description) {
	const auto record = make_authoring_record(candidate);
	if (record.version == candidate.version && images::same_scene(record.scene, candidate.scene) &&
			!make_authoring_image(record) && !decode_authoring(candidate)) {
		return true;
	}
	std::cerr << "native_world scene role versions: " << description << '\n';
	return false;
}

inline bool run() {
	const auto authored = records::author();
	const auto populated = authored ? make_authoring_image(*authored) : std::nullopt;
	if (!populated || !records::roles_match(populated->scene, {}) ||
			!reopens_and_projects(*populated, 2, true)) {
		std::cerr << "native_world scene role versions: populated v2 must reopen and project as v2\n";
		return false;
	}

	// Use the same valid members and retained values for both versions.
	auto plain = *populated;
	plain.version = 1;
	plain.scene.roles.reset();
	if (!reopens_and_projects(plain, 1, false)) {
		std::cerr << "native_world scene role versions: role-free v1 must reopen and project as v1\n";
		return false;
	}

	auto wrong = *populated;
	wrong.version = 1;
	if (!refuses_at_both_boundaries(wrong, "v1 must refuse populated roles")) {
		return false;
	}
	wrong = plain;
	wrong.scene.roles.emplace();
	if (!refuses_at_both_boundaries(wrong, "v1 must refuse an engaged empty role section")) {
		return false;
	}
	wrong = plain;
	wrong.version = 2;
	if (!refuses_at_both_boundaries(wrong, "v2 must refuse absent roles")) {
		return false;
	}
	wrong.scene.roles.emplace();
	if (!refuses_at_both_boundaries(wrong, "v2 must refuse an empty role section")) {
		return false;
	}
	wrong = *populated;
	wrong.scene.roles->nodes.clear();
	if (!refuses_at_both_boundaries(wrong, "v2 resources without node membership must refuse")) {
		return false;
	}

	constexpr std::array<std::uint32_t, 3> unknown_versions{ 0, 3, std::numeric_limits<std::uint32_t>::max() };
	for (const auto version : unknown_versions) {
		wrong = plain;
		wrong.version = version;
		if (!refuses_at_both_boundaries(wrong, "unknown version without roles must refuse")) {
			return false;
		}
		wrong.scene.roles.emplace();
		if (!refuses_at_both_boundaries(wrong, "unknown version with empty roles must refuse")) {
			return false;
		}
		wrong = *populated;
		wrong.version = version;
		if (!refuses_at_both_boundaries(wrong, "unknown version with populated roles must refuse")) {
			return false;
		}
	}
	return true;
}

} // namespace egp::native_world_test::scene_role_versions_cases

inline bool run_scene_role_versions_cases() {
	return egp::native_world_test::scene_role_versions_cases::run();
}
