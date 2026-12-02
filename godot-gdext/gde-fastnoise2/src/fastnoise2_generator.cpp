#include "fastnoise2_generator.h"

#include <godot_cpp/core/class_db.hpp>

#include <cmath>
#include <cstdint>
#include <limits>
#include <string>
#include <vector>

using namespace godot;

namespace {

template <typename TNode>
Error configure_basic_node(FastNoise::SmartNode<> &r_out, int p_seed, float p_frequency) {
	FastNoise::SmartNode<TNode> node = FastNoise::New<TNode>();
	if (!node) {
		return ERR_CANT_CREATE;
	}
	node->SetSeedOffset(p_seed);
	node->SetScale(1.0f / p_frequency);
	r_out = node;
	return OK;
}

} // namespace

Error FastNoise2Generator::load_node_tree(const String &p_encoded) {
	if (p_encoded.is_empty()) {
		return ERR_INVALID_PARAMETER;
	}

	CharString utf8 = p_encoded.utf8();
	if (utf8.length() <= 0 || utf8.get_data() == nullptr) {
		return ERR_INVALID_PARAMETER;
	}

	std::string encoded(utf8.get_data(), static_cast<size_t>(utf8.length()));
	FastNoise::SmartNode<> node = FastNoise::NewFromEncodedNodeTree(encoded.c_str());
	if (!node) {
		return ERR_INVALID_PARAMETER;
	}

	generator = node;
	last_output_min = 0.0f;
	last_output_max = 0.0f;
	return OK;
}

Error FastNoise2Generator::create_basic(BasicType p_type, int p_seed, float p_frequency) {
	if (!std::isfinite(p_frequency) || p_frequency <= 0.0f) {
		return ERR_INVALID_PARAMETER;
	}

	FastNoise::SmartNode<> node;
	Error err = ERR_INVALID_PARAMETER;

	switch (static_cast<BasicType>(p_type)) {
		case SIMPLEX:
			err = configure_basic_node<FastNoise::Simplex>(node, p_seed, p_frequency);
			break;
		case OPENSIMPLEX2:
			// FastNoise2 exposes OpenSimplex2S as FastNoise::SuperSimplex.
			err = configure_basic_node<FastNoise::SuperSimplex>(node, p_seed, p_frequency);
			break;
		case PERLIN:
			err = configure_basic_node<FastNoise::Perlin>(node, p_seed, p_frequency);
			break;
		case VALUE:
			err = configure_basic_node<FastNoise::Value>(node, p_seed, p_frequency);
			break;
		default:
			return ERR_INVALID_PARAMETER;
	}

	if (err != OK) {
		return err;
	}

	generator = node;
	last_output_min = 0.0f;
	last_output_max = 0.0f;
	return OK;
}

float FastNoise2Generator::get_noise_2d(float p_x, float p_y, int p_seed) const {
	if (!generator) {
		return 0.0f;
	}
	return generator->GenSingle2D(p_x, p_y, p_seed);
}

float FastNoise2Generator::get_noise_3d(float p_x, float p_y, float p_z, int p_seed) const {
	if (!generator) {
		return 0.0f;
	}
	return generator->GenSingle3D(p_x, p_y, p_z, p_seed);
}

float FastNoise2Generator::get_noise_4d(float p_x, float p_y, float p_z, float p_w, int p_seed) const {
	if (!generator) {
		return 0.0f;
	}
	return generator->GenSingle4D(p_x, p_y, p_z, p_w, p_seed);
}

PackedFloat32Array FastNoise2Generator::sample_grid_2d(
		int p_width, int p_height,
		float p_x_start, float p_y_start,
		float p_x_step, float p_y_step,
		int p_seed) {
	PackedFloat32Array out;
	if (!generator || p_width <= 0 || p_height <= 0) {
		return out;
	}

	int64_t total = static_cast<int64_t>(p_width) * static_cast<int64_t>(p_height);
	if (total <= 0 || total > std::numeric_limits<int32_t>::max()) {
		return out;
	}

	out.resize(total);
	FastNoise::OutputMinMax mm = generator->GenUniformGrid2D(
			out.ptrw(),
			p_x_start, p_y_start,
			p_width, p_height,
			p_x_step, p_y_step,
			p_seed);
	last_output_min = mm.min;
	last_output_max = mm.max;
	return out;
}

PackedFloat32Array FastNoise2Generator::sample_grid_3d(
		int p_width, int p_height, int p_depth,
		float p_x_start, float p_y_start, float p_z_start,
		float p_x_step, float p_y_step, float p_z_step,
		int p_seed) {
	PackedFloat32Array out;
	if (!generator || p_width <= 0 || p_height <= 0 || p_depth <= 0) {
		return out;
	}

	int64_t xy = static_cast<int64_t>(p_width) * static_cast<int64_t>(p_height);
	if (xy <= 0 || xy > std::numeric_limits<int32_t>::max() / p_depth) {
		return out;
	}
	int64_t total = xy * static_cast<int64_t>(p_depth);

	out.resize(total);
	FastNoise::OutputMinMax mm = generator->GenUniformGrid3D(
			out.ptrw(),
			p_x_start, p_y_start, p_z_start,
			p_width, p_height, p_depth,
			p_x_step, p_y_step, p_z_step,
			p_seed);
	last_output_min = mm.min;
	last_output_max = mm.max;
	return out;
}

PackedFloat32Array FastNoise2Generator::sample_tileable_2d(
		int p_width, int p_height,
		float p_x_step, float p_y_step,
		int p_seed) {
	PackedFloat32Array out;
	if (!generator || p_width <= 0 || p_height <= 0) {
		return out;
	}

	int64_t total = static_cast<int64_t>(p_width) * static_cast<int64_t>(p_height);
	if (total <= 0 || total > std::numeric_limits<int32_t>::max()) {
		return out;
	}

	out.resize(total);
	FastNoise::OutputMinMax mm = generator->GenTileable2D(
			out.ptrw(),
			p_width, p_height,
			p_x_step, p_y_step,
			p_seed);
	last_output_min = mm.min;
	last_output_max = mm.max;
	return out;
}

PackedFloat32Array FastNoise2Generator::sample_positions_2d(const PackedVector2Array &p_positions, int p_seed) {
	PackedFloat32Array out;
	if (!generator || p_positions.is_empty()) {
		return out;
	}

	int64_t count = p_positions.size();
	if (count <= 0 || count > std::numeric_limits<int>::max()) {
		return out;
	}

	std::vector<float> xs(static_cast<size_t>(count));
	std::vector<float> ys(static_cast<size_t>(count));
	const Vector2 *src = p_positions.ptr();
	for (int64_t i = 0; i < count; ++i) {
		xs[static_cast<size_t>(i)] = static_cast<float>(src[i].x);
		ys[static_cast<size_t>(i)] = static_cast<float>(src[i].y);
	}

	out.resize(count);
	FastNoise::OutputMinMax mm = generator->GenPositionArray2D(
			out.ptrw(),
			static_cast<int>(count),
			xs.data(), ys.data(),
			0.0f, 0.0f,
			p_seed);
	last_output_min = mm.min;
	last_output_max = mm.max;
	return out;
}

PackedFloat32Array FastNoise2Generator::sample_positions_3d(const PackedVector3Array &p_positions, int p_seed) {
	PackedFloat32Array out;
	if (!generator || p_positions.is_empty()) {
		return out;
	}

	int64_t count = p_positions.size();
	if (count <= 0 || count > std::numeric_limits<int>::max()) {
		return out;
	}

	std::vector<float> xs(static_cast<size_t>(count));
	std::vector<float> ys(static_cast<size_t>(count));
	std::vector<float> zs(static_cast<size_t>(count));
	const Vector3 *src = p_positions.ptr();
	for (int64_t i = 0; i < count; ++i) {
		xs[static_cast<size_t>(i)] = static_cast<float>(src[i].x);
		ys[static_cast<size_t>(i)] = static_cast<float>(src[i].y);
		zs[static_cast<size_t>(i)] = static_cast<float>(src[i].z);
	}

	out.resize(count);
	FastNoise::OutputMinMax mm = generator->GenPositionArray3D(
			out.ptrw(),
			static_cast<int>(count),
			xs.data(), ys.data(), zs.data(),
			0.0f, 0.0f, 0.0f,
			p_seed);
	last_output_min = mm.min;
	last_output_max = mm.max;
	return out;
}

float FastNoise2Generator::get_output_min() const {
	return last_output_min;
}

float FastNoise2Generator::get_output_max() const {
	return last_output_max;
}

String FastNoise2Generator::get_simd_level() const {
	if (!generator) {
		return String();
	}
	const char *name = FastSIMD::GetFeatureSetString(generator->GetActiveFeatureSet());
	return name != nullptr ? String(name) : String();
}

void FastNoise2Generator::_bind_methods() {
	ClassDB::bind_method(D_METHOD("load_node_tree", "encoded"), &FastNoise2Generator::load_node_tree);
	ClassDB::bind_method(D_METHOD("create_basic", "type", "seed", "frequency"), &FastNoise2Generator::create_basic);

	ClassDB::bind_method(D_METHOD("get_noise_2d", "x", "y", "seed"), &FastNoise2Generator::get_noise_2d);
	ClassDB::bind_method(D_METHOD("get_noise_3d", "x", "y", "z", "seed"), &FastNoise2Generator::get_noise_3d);
	ClassDB::bind_method(D_METHOD("get_noise_4d", "x", "y", "z", "w", "seed"), &FastNoise2Generator::get_noise_4d);

	ClassDB::bind_method(
			D_METHOD("sample_grid_2d", "width", "height", "x_start", "y_start", "x_step", "y_step", "seed"),
			&FastNoise2Generator::sample_grid_2d);
	ClassDB::bind_method(
			D_METHOD("sample_grid_3d", "width", "height", "depth", "x_start", "y_start", "z_start", "x_step", "y_step", "z_step", "seed"),
			&FastNoise2Generator::sample_grid_3d);
	ClassDB::bind_method(
			D_METHOD("sample_tileable_2d", "width", "height", "x_step", "y_step", "seed"),
			&FastNoise2Generator::sample_tileable_2d);

	ClassDB::bind_method(D_METHOD("sample_positions_2d", "positions", "seed"), &FastNoise2Generator::sample_positions_2d);
	ClassDB::bind_method(D_METHOD("sample_positions_3d", "positions", "seed"), &FastNoise2Generator::sample_positions_3d);

	ClassDB::bind_method(D_METHOD("get_output_min"), &FastNoise2Generator::get_output_min);
	ClassDB::bind_method(D_METHOD("get_output_max"), &FastNoise2Generator::get_output_max);
	ClassDB::bind_method(D_METHOD("get_simd_level"), &FastNoise2Generator::get_simd_level);

	ClassDB::bind_method(D_METHOD("_set_read_only", "value"), &FastNoise2Generator::_set_read_only);
	ClassDB::bind_method(D_METHOD("_set_read_only_string", "value"), &FastNoise2Generator::_set_read_only_string);
	ADD_PROPERTY(PropertyInfo(Variant::FLOAT, "output_min", PROPERTY_HINT_NONE, "", PROPERTY_USAGE_READ_ONLY), "_set_read_only", "get_output_min");
	ADD_PROPERTY(PropertyInfo(Variant::FLOAT, "output_max", PROPERTY_HINT_NONE, "", PROPERTY_USAGE_READ_ONLY), "_set_read_only", "get_output_max");
	ADD_PROPERTY(PropertyInfo(Variant::STRING, "simd_level", PROPERTY_HINT_NONE, "", PROPERTY_USAGE_READ_ONLY), "_set_read_only_string", "get_simd_level");

	BIND_ENUM_CONSTANT(SIMPLEX);
	BIND_ENUM_CONSTANT(OPENSIMPLEX2);
	BIND_ENUM_CONSTANT(PERLIN);
	BIND_ENUM_CONSTANT(VALUE);
}
