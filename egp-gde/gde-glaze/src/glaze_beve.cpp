#include "glaze_beve.h"

#include "variant_glaze.h"

#include <glaze/beve.hpp>
#include <godot_cpp/variant/packed_float32_array.hpp>
#include <godot_cpp/variant/packed_float64_array.hpp>
#include <godot_cpp/variant/packed_int32_array.hpp>
#include <godot_cpp/variant/packed_int64_array.hpp>

#include <algorithm>
#include <vector>

// Write dynamic arrays and objects as ordinary BEVE values without a C++ variant discriminator.
namespace glz {
template <>
struct to<BEVE, generic_u64> {
	template <auto Opts>
	static void op(const generic_u64 &value, is_context auto &&ctx, auto &&buffer, auto &index) {
		std::visit([&](const auto &item) {
			serialize<BEVE>::template op<Opts>(item, ctx, buffer, index);
		}, *value);
	}
};

// Keep the original numeric kind by reading BEVE directly through Glaze's typed decoders.
template <>
struct from<BEVE, generic_u64> {
	template <auto Opts>
	static void op(generic_u64 &value, is_context auto &&ctx, auto &it, auto end) {
		if (invalid_end(ctx, it, end)) {
			return;
		}
		auto read = [&]<typename T>(T item) {
			parse<BEVE>::template op<Opts>(item, ctx, it, end);
			if (!bool(ctx.error)) {
				value = std::move(item);
			}
		};
		const uint8_t header = uint8_t(*it);
		switch (header) {
			case tag::null:
				++it;
				value = generic_u64{};
				return;
			case tag::bool_false:
			case tag::bool_true:
				read(bool{});
				return;
			case tag::f32:
			case tag::f64:
				read(double{});
				return;
			case tag::i8:
			case tag::i16:
			case tag::i32:
			case tag::i64:
				read(int64_t{});
				return;
			case tag::u8:
			case tag::u16:
			case tag::u32:
			case tag::u64:
				read(uint64_t{});
				return;
			case tag::string:
				read(std::string{});
				return;
			case tag::generic_array:
				read(generic_u64::array_t{});
				return;
			case tag::object:
				read(generic_u64::object_t{});
				return;
			default:
				ctx.error = error_code::syntax_error;
		}
	}
};
} // namespace glz

namespace godot {
namespace {

constexpr int64_t MAX_BEVE_BYTES = 64 * 1024 * 1024;

bool check_bytes(const PackedByteArray &bytes, String &error) {
	if (bytes.is_empty() || bytes.size() > MAX_BEVE_BYTES) {
		error = "BEVE input must contain between 1 byte and 64 MiB.";
		return false;
	}
	return true;
}

PackedByteArray packed_bytes(const std::vector<uint8_t> &buffer, String &error) {
	PackedByteArray bytes;
	if (buffer.size() > MAX_BEVE_BYTES) {
		error = "BEVE output exceeds 64 MiB.";
		return bytes;
	}
	bytes.resize(buffer.size());
	std::copy(buffer.begin(), buffer.end(), bytes.ptrw());
	return bytes;
}

template <typename T>
PackedByteArray write_binary(const T &value, String &error) {
	std::vector<uint8_t> buffer;
	const auto result = glz::write_beve(value, buffer);
	if (result) {
		error = String::utf8(glz::format_error(result).c_str());
		return {};
	}
	return packed_bytes(buffer, error);
}

template <typename T>
PackedByteArray write_packed(const Variant &value, String &error) {
	const T array = value;
	using Item = std::remove_cvref_t<decltype(*array.ptr())>;
	return write_binary(std::span<const Item>(array.ptr(), array.size()), error);
}

template <typename T>
Variant read_packed(const PackedByteArray &bytes, String &error) {
	using Item = std::remove_cvref_t<decltype(*T{}.ptr())>;
	constexpr uint8_t number_kind = std::floating_point<Item> ? 0 : (std::is_signed_v<Item> ? 0x08 : 0x10);
	constexpr uint8_t expected_header = glz::tag::typed_array | number_kind | (glz::byte_count<Item> << 5);
	const uint8_t *header = bytes.ptr();
	if (*header == glz::tag::aligned_typed_array && bytes.size() > 1) {
		++header;
	}
	if (*header != expected_header) {
		error = "BEVE numeric array type does not match the requested Variant type.";
		return {};
	}
	std::vector<Item> decoded;
	const auto result = glz::read_beve(decoded, std::span<const uint8_t>(bytes.ptr(), bytes.size()));
	if (result || result.count != static_cast<size_t>(bytes.size())) {
		error = result ? String::utf8(glz::format_error(result).c_str()) : String("BEVE input contains trailing bytes.");
		return {};
	}
	T array;
	array.resize(decoded.size());
	std::copy(decoded.begin(), decoded.end(), array.ptrw());
	return array;
}

} // namespace

void GlazeBEVE::_bind_methods() {
	ClassDB::bind_method(D_METHOD("encode", "value"), &GlazeBEVE::encode);
	ClassDB::bind_method(D_METHOD("decode", "bytes"), &GlazeBEVE::decode);
	ClassDB::bind_method(D_METHOD("encode_packed", "array"), &GlazeBEVE::encode_packed);
	ClassDB::bind_method(D_METHOD("decode_packed", "bytes", "variant_type"), &GlazeBEVE::decode_packed);
	ClassDB::bind_method(D_METHOD("get_last_error"), &GlazeBEVE::get_last_error);
}

PackedByteArray GlazeBEVE::encode(const Variant &value) {
	last_error = String();
	glz::generic_u64 tree;
	return gde::variant_to_generic(value, tree, last_error) ? write_binary(tree, last_error) : PackedByteArray();
}

Variant GlazeBEVE::decode(const PackedByteArray &bytes) {
	last_error = String();
	if (!check_bytes(bytes, last_error)) {
		return {};
	}
	glz::generic_u64 tree;
	const auto result = glz::read_beve(tree, std::span<const uint8_t>(bytes.ptr(), bytes.size()));
	if (result || result.count != static_cast<size_t>(bytes.size())) {
		last_error = result ? String::utf8(glz::format_error(result).c_str()) : String("Expected exactly one BEVE document.");
		return {};
	}
	Variant value;
	return gde::generic_to_variant(tree, value, last_error) ? value : Variant();
}

PackedByteArray GlazeBEVE::encode_packed(const Variant &array) {
	last_error = String();
	switch (array.get_type()) {
		case Variant::PACKED_BYTE_ARRAY: return write_packed<PackedByteArray>(array, last_error);
		case Variant::PACKED_INT32_ARRAY: return write_packed<PackedInt32Array>(array, last_error);
		case Variant::PACKED_INT64_ARRAY: return write_packed<PackedInt64Array>(array, last_error);
		case Variant::PACKED_FLOAT32_ARRAY: return write_packed<PackedFloat32Array>(array, last_error);
		case Variant::PACKED_FLOAT64_ARRAY: return write_packed<PackedFloat64Array>(array, last_error);
		default:
			last_error = "Expected a packed numeric array.";
			return {};
	}
}

Variant GlazeBEVE::decode_packed(const PackedByteArray &bytes, int variant_type) {
	last_error = String();
	if (!check_bytes(bytes, last_error)) {
		return {};
	}
	switch (variant_type) {
		case Variant::PACKED_BYTE_ARRAY: return read_packed<PackedByteArray>(bytes, last_error);
		case Variant::PACKED_INT32_ARRAY: return read_packed<PackedInt32Array>(bytes, last_error);
		case Variant::PACKED_INT64_ARRAY: return read_packed<PackedInt64Array>(bytes, last_error);
		case Variant::PACKED_FLOAT32_ARRAY: return read_packed<PackedFloat32Array>(bytes, last_error);
		case Variant::PACKED_FLOAT64_ARRAY: return read_packed<PackedFloat64Array>(bytes, last_error);
		default:
			last_error = "Expected a packed numeric Variant type.";
			return {};
	}
}

} // namespace godot
