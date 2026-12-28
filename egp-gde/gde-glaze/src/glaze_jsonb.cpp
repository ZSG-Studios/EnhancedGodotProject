#include "glaze_json.h"
#include "variant_glaze.h"

#include <glaze/jsonb.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>

#include <cstring>

namespace godot {
namespace {

constexpr int64_t MAX_JSONB_BYTES = 64 * 1024 * 1024;

} // namespace

PackedByteArray GlazeJSON::encode_jsonb(const Variant &value) {
	last_error = String();
	glz::generic_u64 tree;
	if (!gde::variant_to_generic(value, tree, last_error)) {
		return {};
	}
	const auto bytes = glz::write_jsonb(tree);
	if (!bytes) {
		last_error = String::utf8(glz::format_error(bytes.error()).c_str());
		return {};
	}
	if (bytes->size() > MAX_JSONB_BYTES) {
		last_error = "JSONB output exceeds 64 MiB.";
		return {};
	}
	PackedByteArray result;
	if (result.resize(bytes->size()) != OK) {
		last_error = "Could not allocate the JSONB output buffer.";
		return {};
	}
	std::memcpy(result.ptrw(), bytes->data(), bytes->size());
	return result;
}

Variant GlazeJSON::decode_jsonb(const PackedByteArray &bytes) {
	last_error = String();
	if (bytes.is_empty() || bytes.size() > MAX_JSONB_BYTES) {
		last_error = "JSONB input must contain between 1 byte and 64 MiB.";
		return {};
	}
	glz::generic_u64 tree;
	const auto error = glz::read_jsonb(tree, std::span<const uint8_t>(bytes.ptr(), bytes.size()));
	if (error) {
		last_error = String::utf8(glz::format_error(error).c_str());
		return {};
	}
	Variant result;
	return gde::generic_to_variant(tree, result, last_error) ? result : Variant();
}

} // namespace godot
