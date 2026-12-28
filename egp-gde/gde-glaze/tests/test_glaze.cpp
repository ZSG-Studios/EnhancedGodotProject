// Exercises Glaze through glz::generic_u64, the same path src/variant_glaze.cpp uses.
#include <array>
#include <cstdio>
#include <limits>
#include <string>
#include <variant>
#include <vector>

#include <glaze/beve.hpp>
#include <glaze/json.hpp>
#include <glaze/json/jmespath.hpp>
#include <glaze/json/json_ptr.hpp>
#include <glaze/json/patch.hpp>

struct SaveV1 {
	int version = 1;
	int64_t id = 0;
	std::string name;
	bool operator==(const SaveV1 &) const = default;
};

struct LegacyProfile {
	uint64_t account = 0;
	std::string label;
	std::vector<int32_t> scores;
	bool operator==(const LegacyProfile &) const = default;
};

template <typename Check>
void check_legacy_profile(const Check &check) {
	// Fixed wire bytes independent of the current writer. The v1 tag selects alternative 1.
	constexpr auto fixture = std::to_array<uint8_t>({
		0x0e, 0x04, 0x03, 0x0c,
		0x1c, 'a', 'c', 'c', 'o', 'u', 'n', 't',
		0x71, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x80,
		0x14, 'l', 'a', 'b', 'e', 'l', 0x02, 0x08, 0xce, 0x94,
		0x18, 's', 'c', 'o', 'r', 'e', 's',
		0x4c, 0x08, 0xf7, 0xff, 0xff, 0xff, 0x0c, 0x00, 0x00, 0x00,
	});
	const LegacyProfile expected{ 0x8000000000000001ull, "\xce\x94", { -9, 12 } };
	std::variant<std::string, LegacyProfile> original;
	const auto legacy = glz::read_beve(original, fixture);
	const LegacyProfile *profile = std::get_if<LegacyProfile>(&original);
	check(!legacy && legacy.count == fixture.size() && profile && *profile == expected,
			"v1 structured variant preserves uint64, UTF-8 and packed numbers");

	bool short_inputs_rejected = true;
	for (size_t size = 0; size < fixture.size(); ++size) {
		std::variant<std::string, LegacyProfile> partial;
		short_inputs_rejected &= bool(glz::read_beve(partial, std::span(fixture).first(size)));
	}
	check(short_inputs_rejected, "all truncated prefixes of the v1 structured variant fail");

	std::variant<LegacyProfile, std::string> reordered;
	check(bool(glz::read_beve(reordered, fixture)), "v1 positional tags require the original alternative order");
	if (!profile) {
		return;
	}
	const auto migrated = glz::write_beve(original);
	check(migrated && !migrated->empty() && uint8_t(migrated->front()) == 0x03,
			"v2 rewrites the v1 structured alternative as a string-keyed object");
	if (migrated) {
		const auto result = glz::read_beve(reordered, *migrated);
		const LegacyProfile *modern = std::get_if<LegacyProfile>(&reordered);
		check(!result && result.count == migrated->size() && modern && *modern == expected,
				"v2 structured alternative reads with reordered C++ alternatives");
	}
}

int main() {
	int failures = 0;
	const auto check = [&](bool success, const char *label) {
		if (!success) {
			std::printf("FAIL %s\n", label);
			++failures;
		}
	};
	const char *json = R"({"name":"glaze","count":42,"big":18446744073709551615,"negative":-7,"ratio":0.5,"ok":true,"nothing":null,"tags":["a","b"],"nested":{"x":[1,2,{"y":false}]}})";

	glz::generic_u64 tree;
	auto ec = glz::read_json(tree, json);
	if (ec) {
		std::printf("FAIL read: %s\n", glz::format_error(ec, json).c_str());
		failures++;
		return failures;
	}
	check(tree.is_object(), "object");
	check(tree["count"].get_if<uint64_t>() && *tree["count"].get_if<uint64_t>() == 42, "integer");
	check(tree["big"].get_if<uint64_t>() && *tree["big"].get_if<uint64_t>() == UINT64_MAX, "unsigned maximum");
	check(tree["negative"].get_if<int64_t>() && *tree["negative"].get_if<int64_t>() == -7, "negative integer");
	check(tree["ratio"].get_if<double>() && *tree["ratio"].get_if<double>() == 0.5, "fractional number");
	check(tree["ok"].get_if<bool>() && *tree["ok"].get_if<bool>(), "boolean");
	check(tree["nothing"].is_null(), "null");
	check(tree["tags"].is_array() && tree["tags"].get_array().size() == 2, "array");
	check(tree["nested"]["x"][2]["y"].get_if<bool>() && !*tree["nested"]["x"][2]["y"].get_if<bool>(), "nested boolean");

	// Minified round trip
	std::string out;
	ec = glz::write_json(tree, out);
	if (ec) {
		std::printf("FAIL write: %s\n", glz::format_error(ec, out).c_str());
		failures++;
	} else {
		glz::generic_u64 again;
		auto ec2 = glz::read_json(again, out);
		if (ec2) {
			std::printf("FAIL re-read: %s\n", glz::format_error(ec2, out).c_str());
			failures++;
		} else {
			std::string out2;
			if (glz::write_json(again, out2) || out != out2) {
				std::printf("FAIL round trip mismatch\n  %s\n  %s\n", out.c_str(), out2.c_str());
				failures++;
			} else {
				std::printf("round trip ok: %s\n", out.c_str());
			}
		}
	}

	// Prettified output
	std::string pretty;
	constexpr glz::opts options{ .prettify = true };
	ec = glz::write<options>(tree, pretty);
	if (ec || pretty.find('\n') == std::string::npos) {
		std::printf("FAIL prettify\n");
		failures++;
	} else {
		std::printf("prettify ok (%zu bytes)\n", pretty.size());
	}

	// Compile-time struct reflection, the README example
	struct my_struct {
		int i = 287;
		double d = 3.14;
		std::string hello = "Hello World";
	};
	my_struct s;
	std::string sbuf;
	if (glz::write_json(s, sbuf)) {
		std::printf("FAIL struct write\n");
		failures++;
	} else {
		my_struct back;
		if (glz::read_json(back, sbuf) || back.i != 287 || back.hello != "Hello World") {
			std::printf("FAIL struct read: %s\n", sbuf.c_str());
			failures++;
		} else {
			std::printf("struct reflection ok: %s (reflect<my_struct>::size = %zu, keys[0] = %s)\n", sbuf.c_str(), glz::reflect<my_struct>::size, glz::reflect<my_struct>::keys[0].data());
		}
	}

	// Invalid input reports an error
	glz::generic_u64 bad;
	ec = glz::read_json(bad, std::string_view("{\"a\":}"));
	if (!ec) {
		std::printf("FAIL invalid input accepted\n");
		failures++;
	} else {
		std::printf("invalid input rejected: %s\n", glz::format_error(ec, std::string_view("{\"a\":}")).c_str());
	}

	constexpr std::string_view known_save = R"({"version":1,"id":-9223372036854775808,"name":"\uD83D\uDE80"})";
	const SaveV1 expected{ 1, std::numeric_limits<int64_t>::min(), "\xF0\x9F\x9A\x80" };
	SaveV1 from_json;
	check(!glz::read_json(from_json, known_save) && from_json == expected, "saved version 1 JSON");
	std::vector<uint8_t> binary;
	check(!glz::write_beve(expected, binary) && !binary.empty(), "version 1 BEVE write");
	if (!binary.empty()) {
		SaveV1 restored;
		const auto read = glz::read_beve(restored, binary);
		check(!read && read.count == binary.size() && restored == expected, "version 1 BEVE round trip");
		check(bool(glz::read_beve(restored, std::span(binary).first(binary.size() - 1))), "truncated BEVE object");
	}

	const std::vector<int64_t> packed{ INT64_MIN, -1, 0, INT64_MAX };
	binary.clear();
	check(!glz::write_beve(packed, binary), "packed BEVE write");
	std::vector<int64_t> unpacked;
	check(!glz::read_beve(unpacked, binary) && unpacked == packed, "packed signed extremes");

	// BEVE v1 used extension 0x0e followed by the compressed positional index.
	// The second alternative here is the string "hi".
	const std::vector<uint8_t> legacy_variant{ 0x0e, 0x04, 0x02, 0x08, 'h', 'i' };
	std::variant<int64_t, std::string> variant;
	check(!glz::read_beve(variant, legacy_variant) && std::get_if<std::string>(&variant) &&
			std::get<std::string>(variant) == "hi", "legacy BEVE version 1 typed variant");
	binary.clear();
	check(!glz::write_beve(variant, binary) && !binary.empty() && binary.front() != 0x0e,
			"current BEVE writes discriminated alternatives without the legacy type tag");
	std::variant<int64_t, std::string> current_variant;
	check(!glz::read_beve(current_variant, binary) && current_variant == variant, "current BEVE typed variant");
	const std::vector<uint8_t> invalid_variant{ 0x0e, 0x08, 0x00 };
	check(bool(glz::read_beve(current_variant, invalid_variant)), "legacy BEVE invalid alternative rejected");
	check_legacy_profile(check);

	std::string stream;
	unpacked.clear();
	check(!glz::write_beve_delimited(packed, stream) && !glz::read_beve_delimited(unpacked, stream) &&
			unpacked == packed, "BEVE delimited stream");

	const auto patched = glz::patch_json(R"({"hp":10})", R"([{"op":"replace","path":"/hp","value":12}])");
	check(patched && *patched == R"({"hp":12})", "JSON Patch");
	const auto merged = glz::merge_patch_json(R"({"hp":10,"keep":true})", R"({"hp":12})");
	const auto field = merged ? glz::get_view_json("/keep", *merged).value_or(std::span<const char>{}) : std::span<const char>{};
	check(std::string_view(field.begin(), field.end()) == "true", "JSON Merge Patch and Pointer");
	int projected = 0;
	check(!glz::read_jmespath<"party[0].hp">(projected, std::string_view(R"({"party":[{"hp":12}]})")) &&
			projected == 12, "JMESPath typed projection");

	std::printf("%s (%d failure%s)\n", failures ? "FAILED" : "PASSED", failures, failures == 1 ? "" : "s");
	return failures;
}
