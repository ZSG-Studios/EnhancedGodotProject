#pragma once

#include "authoring_record_cases.h"
#include "core/egp_world/authoring_json_writer.h"
#include "utility_data_cases.h"

#include <exception>
#include <iostream>
#include <limits>
#include <string_view>

namespace egp::native_world_test::authoring_json_writer_cases {

using namespace documents;
using egp::data::write_authoring_json;

// Independent fixed text for the wide-ID scene. The placement array is in
// authored order, while the bindings are ordered by the full instance path.
inline constexpr std::string_view expected =
		R"({"version":1,"scene":{"entry":{"doc":18446744073709551614,"revision":9007199254740993},)"
		R"("instance":18446744073709551615,"definitions":[)"
		R"({"pin":{"doc":18446744073709551614,"revision":9007199254740993},"nodes":[],"placements":[)"
		R"({"id":18446744073709551614,"source":{"doc":9007199254740993,"revision":9007199254740992},)"
		R"("cell":9007199254740993}]},)"
		R"({"pin":{"doc":9007199254740993,"revision":9007199254740992},"nodes":[)"
		R"({"id":9007199254740993,"local":{"x":0,"y":0,"z":0},"label":"Frame"}],"placements":[)"
		R"({"id":9007199254740993,"source":{"doc":9007199254740992,"revision":18446744073709551614},)"
		R"("parent":9007199254740993,"cell":9007199254740992},)"
		R"({"id":9007199254740992,"source":{"doc":9007199254740992,"revision":18446744073709551614},)"
		R"("parent":9007199254740993,"cell":9007199254740993}]},)"
		R"({"pin":{"doc":9007199254740992,"revision":18446744073709551614},"nodes":[)"
		R"({"id":9007199254740993,"local":{"x":1.25,"y":-2,"z":3},"label":"Nested leaf"}],"placements":[]}]},)"
		R"("revision":9007199254740993,"high_water":18446744073709551615,"bindings":[)"
		R"({"key":{"scene":18446744073709551615,"path":[18446744073709551614],"object":9007199254740993},)"
		R"("id":18446744073709551614},)"
		R"({"key":{"scene":18446744073709551615,"path":[18446744073709551614,9007199254740992],)"
		R"("object":9007199254740993},"id":9007199254740992},)"
		R"({"key":{"scene":18446744073709551615,"path":[18446744073709551614,9007199254740993],)"
		R"("object":9007199254740993},"id":9007199254740993}],"overrides":[)"
		R"({"target":{"key":{"scene":18446744073709551615,"path":[18446744073709551614,9007199254740993],)"
		R"("object":9007199254740993},"component":1,"field":1},"value":{"x":1.25,"y":-2,"z":3}},)"
		R"({"target":{"key":{"scene":18446744073709551615,"path":[18446744073709551614,9007199254740993],)"
		R"("object":9007199254740993},"component":1,"field":1,"element":0},"value":{"x":0,"y":0,"z":0}},)"
		R"({"target":{"key":{"scene":18446744073709551615,"path":[18446744073709551614,9007199254740993],)"
		R"("object":18446744073709551614},"component":9007199254740993,"field":18446744073709551614,)"
		R"("element":9007199254740993},"value":{"x":4,"y":5,"z":6}}],"retained":[)"
		R"({"owner":9007199254740992,"version":2,"local_required":true,"optional":[]},)"
		R"({"owner":9007199254740993,"version":3,"local_required":false,"optional":[)"
		R"({"id":2,"required":false,"integer":0},{"id":3,"required":false,"real":0},)"
		R"({"id":4,"required":false,"vector":{"x":0,"y":0,"z":0}},)"
		R"({"id":5,"required":false,"opaque":{"type":18446744073709551615,"bytes":[]}},)"
		R"({"id":9007199254740992,"required":false,"vector":{"x":-1.5,"y":0,"z":2.25}},)"
		R"({"id":9007199254740993,"required":false,"opaque":{"type":9007199254740993,"bytes":[0,255,0,128]}}]}]})";

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring JSON writer: " << description << '\n';
	}
	return condition;
}

inline bool migrated_scene() {
	const auto source = authoring_image_cases::prepare_source();
	const auto image = source ? encode_authoring(*source) : std::nullopt;
	if (!image) {
		return false;
	}
	const auto text = write_authoring_json(*image);
	constexpr std::string_view suffix =
			R"("retained":[{"owner":7,"version":2,"local_required":true,"optional":[)"
			R"({"id":99,"required":false,"opaque":{"type":7,"bytes":[0,255,0,128]}}]},)"
			R"({"owner":42,"version":2,"local_required":true,"optional":[)"
			R"({"id":77,"required":false,"opaque":{"type":13,"bytes":[17,0,255]}},)"
			R"({"id":99,"required":false,"opaque":{"type":11,"bytes":[128,0,1]}}]}]})";
	return text && text->contains(R"("revision":5,"high_water":141,"bindings":[)") && text->ends_with(suffix);
}

inline bool run() {
	const auto image = authoring_record_cases::expected_image();
	const auto text = write_authoring_json(image);
	if (!check(text && *text == expected, "exact compact scene, keys, targets, named payloads and bytes") ||
			!check(migrated_scene(), "real migrated owners, sorted field IDs and reserved allocation floor")) {
		return false;
	}

	auto changed = image;
	changed.scene.definitions[1].nodes[0].label = "A\"B\\C\nD";
	const auto escaped = write_authoring_json(changed);
	if (!check(escaped && escaped->contains(R"("label":"A\"B\\C\nD"}],"placements":[)"),
				"escape quotes, backslashes and line breaks inside the label")) {
		return false;
	}

	const auto control_label = [&](const char *label, std::string_view field) {
		changed.scene.definitions[1].nodes[0].label = label;
		const auto json = write_authoring_json(changed);
		return json && !json->contains('\001') && json->contains(field);
	};
	const bool short_ok = check(control_label("A\001B", R"("label":"A\u0001B"})"), "escape embedded U+0001 in a short label");
	const bool long_ok = check(control_label("A\001B \"Caf\xC3\xA9\"\\notes\nsecond line of the longer label",
								  R"("label":"A\u0001B \"Caf)" "\xC3\xA9" R"(\"\\notes\nsecond line of the longer label"})"),
			"escape embedded U+0001 alongside quotes, UTF-8, backslash and newline in a long label");
	if (!short_ok || !long_ok) {
		return false;
	}

	const auto refuses = [&](auto mutate, const char *description) {
		auto invalid = image;
		mutate(invalid);
		return check(!write_authoring_json(invalid), description);
	};
	constexpr double infinity = std::numeric_limits<double>::infinity();
	constexpr double nan_value = std::numeric_limits<double>::quiet_NaN();
	return refuses([](auto &bad) { bad.version = 2; }, "unsupported envelope version") &&
			refuses([](auto &bad) { bad.scene.definitions.back().nodes[0].label = "\xC3"; }, "incomplete UTF-8 label") &&
			refuses([&](auto &bad) { bad.scene.definitions.back().nodes[0].local.z = infinity; }, "infinite node local") &&
			refuses([&](auto &bad) { bad.overrides.back().value.y = nan_value; }, "NaN override") &&
			refuses([&](auto &bad) { bad.retained.back().optional[1].value = -infinity; }, "infinite real payload") &&
			refuses([&](auto &bad) { bad.retained.back().optional[4].value = Vec3{ nan_value, 0, 0 }; }, "NaN vector payload") &&
			check(write_authoring_json(image) == text && *text == expected, "repeat the valid write after refusals");
}

} // namespace egp::native_world_test::authoring_json_writer_cases

inline bool run_authoring_json_writer_cases() {
	std::exception_ptr first;
	const auto invoke = [&first](bool (*run)()) {
		try {
			return run();
		} catch (...) {
			if (!first) {
				first = std::current_exception();
			}
			return false;
		}
	};
	const bool writer = invoke(egp::native_world_test::authoring_json_writer_cases::run);
	const bool lifecycle = invoke(::run_utility_data_cases);
	if (first) {
		std::rethrow_exception(first);
	}
	return writer && lifecycle;
}
