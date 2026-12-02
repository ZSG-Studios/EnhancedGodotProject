#pragma once

#include <FastNoise/FastNoise.h>

#include <godot_cpp/classes/global_constants.hpp>
#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/core/binder_common.hpp>
#include <godot_cpp/variant/packed_float32_array.hpp>
#include <godot_cpp/variant/packed_vector2_array.hpp>
#include <godot_cpp/variant/packed_vector3_array.hpp>
#include <godot_cpp/variant/string.hpp>

class FastNoise2Generator : public godot::RefCounted {
	GDCLASS(FastNoise2Generator, godot::RefCounted);

public:
	enum BasicType {
		SIMPLEX = 0,
		OPENSIMPLEX2 = 1,
		PERLIN = 2,
		VALUE = 3,
	};

	FastNoise2Generator() = default;
	~FastNoise2Generator() override = default;

	godot::Error load_node_tree(const godot::String &p_encoded);
	godot::Error create_basic(BasicType p_type, int p_seed, float p_frequency);

	float get_noise_2d(float p_x, float p_y, int p_seed) const;
	float get_noise_3d(float p_x, float p_y, float p_z, int p_seed) const;
	float get_noise_4d(float p_x, float p_y, float p_z, float p_w, int p_seed) const;

	godot::PackedFloat32Array sample_grid_2d(
			int p_width, int p_height,
			float p_x_start, float p_y_start,
			float p_x_step, float p_y_step,
			int p_seed);

	godot::PackedFloat32Array sample_grid_3d(
			int p_width, int p_height, int p_depth,
			float p_x_start, float p_y_start, float p_z_start,
			float p_x_step, float p_y_step, float p_z_step,
			int p_seed);

	godot::PackedFloat32Array sample_tileable_2d(
			int p_width, int p_height,
			float p_x_step, float p_y_step,
			int p_seed);

	godot::PackedFloat32Array sample_positions_2d(const godot::PackedVector2Array &p_positions, int p_seed);
	godot::PackedFloat32Array sample_positions_3d(const godot::PackedVector3Array &p_positions, int p_seed);

	float get_output_min() const;
	float get_output_max() const;
	godot::String get_simd_level() const;
	void _set_read_only(float p_value) {}
	void _set_read_only_string(const godot::String &p_value) {}

protected:
	static void _bind_methods();

private:
	FastNoise::SmartNode<> generator;
	float last_output_min = 0.0f;
	float last_output_max = 0.0f;
};

VARIANT_ENUM_CAST(FastNoise2Generator::BasicType);
