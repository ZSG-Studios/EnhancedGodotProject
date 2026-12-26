#pragma once

#include "core/egp_world/authoring_image.h"
#include "core/egp_world/authoring_json_writer.h"

#include <iostream>
#include <limits>
#include <optional>
#include <string>
#include <string_view>
#include <utility>

namespace egp::native_world_test::scene_role_writer_cases {

using namespace documents;
using egp::data::write_authoring_json;

// Independent wire expectations. The authored role order differs from binding order.
inline constexpr std::string_view v1 =
		R"({"version":1,"scene":{"entry":{"doc":31,"revision":4},"instance":9,"definitions":[)"
		R"({"pin":{"doc":31,"revision":4},"nodes":[)"
		R"({"id":40,"local":{"x":2,"y":0,"z":0},"label":"Game"},)"
		R"({"id":7,"parent":40,"local":{"x":0,"y":3,"z":0},"label":"Player"}],"placements":[]}]},)"
		R"("revision":1,"high_water":100,"bindings":[)"
		R"({"key":{"scene":9,"path":[],"object":7},"id":19},)"
		R"({"key":{"scene":9,"path":[],"object":40},"id":71}],"overrides":[],"retained":[]})";

inline constexpr std::string_view v2 =
		R"({"version":2,"scene":{"entry":{"doc":31,"revision":4},"instance":9,"definitions":[)"
		R"({"pin":{"doc":31,"revision":4},"nodes":[)"
		R"({"id":40,"local":{"x":2,"y":0,"z":0},"label":"Game"},)"
		R"({"id":7,"parent":40,"local":{"x":0,"y":3,"z":0},"label":"Player"}],"placements":[]}],)"
		R"("roles":{"nodes":[)"
		R"({"key":{"scene":9,"path":[],"object":40},"identity":"root","role":1},)"
		R"({"key":{"scene":9,"path":[],"object":7},"identity":"actor","role":2,"behavior_tree":"tree"}],)"
		R"("trees":[{"identity":"tree","root_task":"seq","child_ids":["leaf"],"override_names":["z","a"]}],)"
		R"("sequences":[{"identity":"seq","child_ids":["leaf"],"override_names":["step"]},)"
		R"({"identity":"leaf","child_ids":[],"override_names":[]}]}},)"
		R"("revision":1,"high_water":100,"bindings":[)"
		R"({"key":{"scene":9,"path":[],"object":7},"id":19},)"
		R"({"key":{"scene":9,"path":[],"object":40},"id":71}],"overrides":[],"retained":[]})";

inline constexpr Instance instance{ 9 };
inline const Key root{ instance, {}, Object{ 40 } };
inline const Key player{ instance, {}, Object{ 7 } };

inline SceneRoles graph() {
	return {
		{ { root, "root", SceneNodeRole::scene_root, {} },
				{ player, "actor", SceneNodeRole::behavior_player, SceneTreeId{ "tree" } } },
		{ { { "tree" }, { "seq" }, { "leaf" }, { "z", "a" } } },
		{ { { "seq" }, { "leaf" }, { "step" } }, { { "leaf" }, {}, {} } },
	};
}

inline std::optional<AuthoringImage> project(std::optional<SceneRoles> roles) {
	const Pin pin{ Doc{ 31 }, 4 };
	Scene scene{ pin, instance, { { pin, {
		{ root.object, {}, { 2, 0, 0 }, "Game" },
		{ player.object, root.object, { 0, 3, 0 }, "Player" },
	}, {} } }, std::move(roles) };
	auto draft = Draft::rehydrate(std::move(scene), { { root, 71 }, { player, 19 } }, {}, 100);
	if (!draft) {
		return {};
	}
	return encode_authoring(History(std::move(*draft)));
}

inline bool check(bool ok, const char *description) {
	if (!ok) {
		std::cerr << "native_world scene role writer: " << description << '\n';
	}
	return ok;
}

inline bool run() {
	const auto legacy = project(std::nullopt);
	const auto current = project(graph());
	if (!check(legacy && current, "project both valid authored scenes")) {
		return false;
	}
	const auto old_text = write_authoring_json(*legacy);
	const auto text = write_authoring_json(*current);
	if (!check(old_text && *old_text == v1 && old_text->find("\"roles\"") == std::string::npos,
				"preserve v1 without a roles member") ||
			!check(text && *text == v2, "preserve exact v2 roles, references and ordered arrays")) {
		return false;
	}

	// Link resolution belongs to Draft expansion, before the trusted writer.
	auto dangling = graph();
	dangling.nodes.back().behavior_tree = SceneTreeId{ "missing" };
	auto wrong_kind = graph();
	wrong_kind.trees.front().root_task = SceneSequenceId{ "tree" };
	if (!check(!project(dangling), "reject missing player tree before writing") ||
			!check(!project(wrong_kind), "reject tree as sequence before writing")) {
		return false;
	}

	const auto refuses = [&](auto change, const char *description) {
		auto bad = *current;
		change(bad);
		return check(!write_authoring_json(bad), description);
	};
	if (!refuses([](auto &bad) { bad.version = 1; }, "v1 with roles") ||
			!refuses([](auto &bad) { bad.version = 3; }, "unknown version") ||
			!refuses([](auto &bad) { bad.scene.roles.reset(); }, "v2 without roles") ||
			!refuses([](auto &bad) { bad.scene.roles.emplace(); }, "empty v2 role graph") ||
			!refuses([](auto &bad) { bad.scene.roles->nodes.clear(); }, "resources without membership") ||
			!refuses([](auto &bad) {
				bad.scene.definitions.front().nodes.front().local.x = std::numeric_limits<double>::infinity();
			}, "nonfinite v2 position")) {
		return false;
	}

	// Change exactly one string per call, including each typed reference.
	const auto invalid_text = [&](auto field, const char *description) {
		return refuses([&](AuthoringImage &bad) { field(*bad.scene.roles) = "\xC3"; }, description);
	};
	return invalid_text([](auto &r) -> auto & { return r.nodes.front().identity; }, "node identity") &&
			invalid_text([](auto &r) -> auto & { return r.nodes.back().behavior_tree->value; }, "tree reference") &&
			invalid_text([](auto &r) -> auto & { return r.trees.front().identity.value; }, "tree identity") &&
			invalid_text([](auto &r) -> auto & { return r.trees.front().root_task.value; }, "root task reference") &&
			invalid_text([](auto &r) -> auto & { return r.trees.front().child_ids.front(); }, "tree child") &&
			invalid_text([](auto &r) -> auto & { return r.trees.front().override_names.back(); }, "tree override") &&
			invalid_text([](auto &r) -> auto & { return r.sequences.front().identity.value; }, "sequence identity") &&
			invalid_text([](auto &r) -> auto & { return r.sequences.front().child_ids.front(); }, "sequence child") &&
			invalid_text([](auto &r) -> auto & { return r.sequences.front().override_names.front(); }, "sequence override") &&
			check(write_authoring_json(*legacy) == old_text && write_authoring_json(*current) == text,
					"repeat both valid outputs after refusals");
}

} // namespace egp::native_world_test::scene_role_writer_cases

inline bool run_scene_role_writer_cases() {
	return egp::native_world_test::scene_role_writer_cases::run();
}
