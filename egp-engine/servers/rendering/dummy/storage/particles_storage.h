/**************************************************************************/
/*  particles_storage.h                                                   */
/**************************************************************************/
/*                         This file is part of:                          */
/*                             GODOT ENGINE                               */
/*                        https://godotengine.org                         */
/**************************************************************************/
/* Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md). */
/* Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.                  */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#pragma once

#include "core/math/transform_3d.h"
#include "core/templates/rid.h"
#include "servers/rendering/storage/particles_storage.h"

namespace RendererDummy {

class ParticlesStorage : public RendererParticlesStorage {
public:
	/* PARTICLES */

	virtual RID particles_allocate() override { return RID(); }
	virtual void particles_initialize([[maybe_unused]] RID p_rid) override {}
	virtual void particles_free([[maybe_unused]] RID p_rid) override {}

	virtual void particles_set_mode([[maybe_unused]] RID p_particles, [[maybe_unused]] RSE::ParticlesMode p_mode) override {}
	virtual void particles_emit([[maybe_unused]] RID p_particles, [[maybe_unused]] const Transform3D &p_transform, [[maybe_unused]] const Vector3 &p_velocity, [[maybe_unused]] const Color &p_color, [[maybe_unused]] const Color &p_custom, [[maybe_unused]] uint32_t p_emit_flags) override {}
	virtual void particles_set_emitting([[maybe_unused]] RID p_particles, [[maybe_unused]] bool p_emitting) override {}
	virtual void particles_set_amount([[maybe_unused]] RID p_particles, [[maybe_unused]] int p_amount) override {}
	virtual void particles_set_amount_ratio([[maybe_unused]] RID p_particles, [[maybe_unused]] float p_amount_ratio) override {}
	virtual void particles_set_lifetime([[maybe_unused]] RID p_particles, [[maybe_unused]] double p_lifetime) override {}
	virtual void particles_set_one_shot([[maybe_unused]] RID p_particles, [[maybe_unused]] bool p_one_shot) override {}
	virtual void particles_set_pre_process_time([[maybe_unused]] RID p_particles, [[maybe_unused]] double p_time) override {}
	virtual void particles_request_process_time([[maybe_unused]] RID p_particles, [[maybe_unused]] real_t p_request_process_time, [[maybe_unused]] real_t p_particles_request_process_time) override {}
	virtual void particles_set_explosiveness_ratio([[maybe_unused]] RID p_particles, [[maybe_unused]] real_t p_ratio) override {}
	virtual void particles_set_randomness_ratio([[maybe_unused]] RID p_particles, [[maybe_unused]] real_t p_ratio) override {}
	virtual void particles_set_seed([[maybe_unused]] RID p_particles, [[maybe_unused]] uint32_t p_seed) override {}
	virtual void particles_set_custom_aabb([[maybe_unused]] RID p_particles, [[maybe_unused]] const AABB &p_aabb) override {}
	virtual void particles_set_speed_scale([[maybe_unused]] RID p_particles, [[maybe_unused]] double p_scale) override {}
	virtual void particles_set_use_local_coordinates([[maybe_unused]] RID p_particles, [[maybe_unused]] bool p_enable) override {}
	virtual void particles_set_process_material([[maybe_unused]] RID p_particles, [[maybe_unused]] RID p_material) override {}
	virtual RID particles_get_process_material([[maybe_unused]] RID p_particles) const override { return RID(); }
	virtual void particles_set_fixed_fps([[maybe_unused]] RID p_particles, [[maybe_unused]] int p_fps) override {}
	virtual void particles_set_interpolate([[maybe_unused]] RID p_particles, [[maybe_unused]] bool p_enable) override {}
	virtual void particles_set_fractional_delta([[maybe_unused]] RID p_particles, [[maybe_unused]] bool p_enable) override {}
	virtual void particles_set_subemitter([[maybe_unused]] RID p_particles, [[maybe_unused]] RID p_subemitter_particles) override {}
	virtual void particles_set_view_axis([[maybe_unused]] RID p_particles, [[maybe_unused]] const Vector3 &p_axis, [[maybe_unused]] const Vector3 &p_up_axis) override {}
	virtual void particles_set_collision_base_size([[maybe_unused]] RID p_particles, [[maybe_unused]] real_t p_size) override {}

	virtual void particles_set_transform_align([[maybe_unused]] RID p_particles, [[maybe_unused]] RSE::ParticlesTransformAlign p_transform_align) override {}
	virtual void particles_set_transform_align_channel_filter([[maybe_unused]] RID p_particles, [[maybe_unused]] RSE::ParticlesTransformAlignCustomSrc p_transform_align_channel_filter) override {}
	virtual void particles_set_transform_align_axis([[maybe_unused]] RID p_particles, [[maybe_unused]] RSE::ParticlesTransformAlignAxis p_rotation_axis) override {}

	virtual void particles_set_trails([[maybe_unused]] RID p_particles, [[maybe_unused]] bool p_enable, [[maybe_unused]] double p_length) override {}
	virtual void particles_set_trail_bind_poses([[maybe_unused]] RID p_particles, [[maybe_unused]] const Vector<Transform3D> &p_bind_poses) override {}

	virtual void particles_restart([[maybe_unused]] RID p_particles) override {}

	virtual void particles_set_draw_order([[maybe_unused]] RID p_particles, [[maybe_unused]] RSE::ParticlesDrawOrder p_order) override {}

	virtual void particles_set_draw_passes([[maybe_unused]] RID p_particles, [[maybe_unused]] int p_count) override {}
	virtual void particles_set_draw_pass_mesh([[maybe_unused]] RID p_particles, [[maybe_unused]] int p_pass, [[maybe_unused]] RID p_mesh) override {}

	virtual void particles_request_process([[maybe_unused]] RID p_particles) override {}
	virtual AABB particles_get_current_aabb([[maybe_unused]] RID p_particles) override { return AABB(); }
	virtual AABB particles_get_aabb([[maybe_unused]] RID p_particles) const override { return AABB(); }

	virtual void particles_set_emission_transform([[maybe_unused]] RID p_particles, [[maybe_unused]] const Transform3D &p_transform) override {}
	virtual void particles_set_emitter_velocity([[maybe_unused]] RID p_particles, [[maybe_unused]] const Vector3 &p_velocity) override {}
	virtual void particles_set_interp_to_end([[maybe_unused]] RID p_particles, [[maybe_unused]] float p_interp) override {}

	virtual bool particles_get_emitting([[maybe_unused]] RID p_particles) override { return false; }
	virtual int particles_get_draw_passes([[maybe_unused]] RID p_particles) const override { return 0; }
	virtual RID particles_get_draw_pass_mesh([[maybe_unused]] RID p_particles, [[maybe_unused]] int p_pass) const override { return RID(); }

	virtual void particles_add_collision([[maybe_unused]] RID p_particles, [[maybe_unused]] RID p_instance) override {}
	virtual void particles_remove_collision([[maybe_unused]] RID p_particles, [[maybe_unused]] RID p_instance) override {}

	virtual void update_particles() override {}

	/* PARTICLES COLLISION */

	virtual RID particles_collision_allocate() override { return RID(); }
	virtual void particles_collision_initialize([[maybe_unused]] RID p_rid) override {}
	virtual void particles_collision_free([[maybe_unused]] RID p_rid) override {}

	virtual void particles_collision_set_collision_type([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] RSE::ParticlesCollisionType p_type) override {}
	virtual void particles_collision_set_cull_mask([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] uint32_t p_cull_mask) override {}
	virtual void particles_collision_set_sphere_radius([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] real_t p_radius) override {}
	virtual void particles_collision_set_box_extents([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] const Vector3 &p_extents) override {}
	virtual void particles_collision_set_attractor_strength([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] real_t p_strength) override {}
	virtual void particles_collision_set_attractor_directionality([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] real_t p_directionality) override {}
	virtual void particles_collision_set_attractor_attenuation([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] real_t p_curve) override {}
	virtual void particles_collision_set_field_texture([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] RID p_texture) override {}
	virtual void particles_collision_height_field_update([[maybe_unused]] RID p_particles_collision) override {}
	virtual void particles_collision_set_height_field_resolution([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] RSE::ParticlesCollisionHeightfieldResolution p_resolution) override {}
	virtual AABB particles_collision_get_aabb([[maybe_unused]] RID p_particles_collision) const override { return AABB(); }
	virtual bool particles_collision_is_heightfield([[maybe_unused]] RID p_particles_collision) const override { return false; }
	virtual uint32_t particles_collision_get_height_field_mask([[maybe_unused]] RID p_particles_collision) const override { return 0; }
	virtual void particles_collision_set_height_field_mask([[maybe_unused]] RID p_particles_collision, [[maybe_unused]] uint32_t p_heightfield_mask) override {}
	virtual uint32_t particles_collision_get_cull_mask([[maybe_unused]] RID p_particles_collision) const override { return 0; }

	virtual RID particles_collision_instance_create([[maybe_unused]] RID p_collision) override { return RID(); }
	virtual void particles_collision_instance_free([[maybe_unused]] RID p_rid) override {}
	virtual void particles_collision_instance_set_transform([[maybe_unused]] RID p_collision_instance, [[maybe_unused]] const Transform3D &p_transform) override {}
	virtual void particles_collision_instance_set_active([[maybe_unused]] RID p_collision_instance, [[maybe_unused]] bool p_active) override {}

	virtual bool particles_is_inactive([[maybe_unused]] RID p_particles) const override { return false; }
};

} // namespace RendererDummy
