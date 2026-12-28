/**************************************************************************/
/*  light_storage.h                                                       */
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

#include "core/templates/rid_owner.h"
#include "servers/rendering/storage/light_storage.h"

namespace RendererDummy {

class LightStorage : public RendererLightStorage {
private:
	static LightStorage *singleton;
	/* LIGHTMAP */
	struct Lightmap {
		// dummy lightmap, no data
	};

	mutable RID_Owner<Lightmap, true> lightmap_owner;
	/* LIGHTMAP INSTANCE */

	struct LightmapInstance {
		RID lightmap;
	};

	mutable RID_Owner<LightmapInstance> lightmap_instance_owner;

public:
	static LightStorage *get_singleton();

	LightStorage();
	virtual ~LightStorage();

	bool free(RID p_rid);
	/* Light API */

	virtual RID directional_light_allocate() override { return RID(); }
	virtual void directional_light_initialize([[maybe_unused]] RID p_rid) override {}
	virtual RID omni_light_allocate() override { return RID(); }
	virtual void omni_light_initialize([[maybe_unused]] RID p_rid) override {}
	virtual RID spot_light_allocate() override { return RID(); }
	virtual void spot_light_initialize([[maybe_unused]] RID p_rid) override {}
	virtual RID area_light_allocate() override { return RID(); }
	virtual void area_light_initialize([[maybe_unused]] RID p_rid) override {}

	virtual void light_free([[maybe_unused]] RID p_rid) override {}

	virtual void light_set_color([[maybe_unused]] RID p_light, [[maybe_unused]] const Color &p_color) override {}
	virtual void light_set_param([[maybe_unused]] RID p_light, [[maybe_unused]] RSE::LightParam p_param, [[maybe_unused]] float p_value) override {}
	virtual void light_set_shadow([[maybe_unused]] RID p_light, [[maybe_unused]] bool p_enabled) override {}
	virtual void light_set_projector([[maybe_unused]] RID p_light, [[maybe_unused]] RID p_texture) override {}
	virtual void light_set_negative([[maybe_unused]] RID p_light, [[maybe_unused]] bool p_enable) override {}
	virtual void light_set_cull_mask([[maybe_unused]] RID p_light, [[maybe_unused]] uint32_t p_mask) override {}
	virtual void light_set_distance_fade([[maybe_unused]] RID p_light, [[maybe_unused]] bool p_enabled, [[maybe_unused]] float p_begin, [[maybe_unused]] float p_shadow, [[maybe_unused]] float p_length) override {}
	virtual void light_set_reverse_cull_face_mode([[maybe_unused]] RID p_light, [[maybe_unused]] bool p_enabled) override {}
	virtual void light_set_shadow_caster_mask([[maybe_unused]] RID p_light, [[maybe_unused]] uint32_t p_caster_mask) override {}
	virtual uint32_t light_get_shadow_caster_mask([[maybe_unused]] RID p_light) const override { return 0xFFFFFFFF; }
	virtual void light_set_bake_mode([[maybe_unused]] RID p_light, [[maybe_unused]] RSE::LightBakeMode p_bake_mode) override {}
	virtual void light_set_max_sdfgi_cascade([[maybe_unused]] RID p_light, [[maybe_unused]] uint32_t p_cascade) override {}
	virtual void light_set_allow_contact_shadows([[maybe_unused]] RID p_light, [[maybe_unused]] bool p_enable) override {}
	virtual bool light_get_allow_contact_shadows([[maybe_unused]] RID p_light) const override { return false; }

	virtual void light_omni_set_shadow_mode([[maybe_unused]] RID p_light, [[maybe_unused]] RSE::LightOmniShadowMode p_mode) override {}

	virtual void light_directional_set_shadow_mode([[maybe_unused]] RID p_light, [[maybe_unused]] RSE::LightDirectionalShadowMode p_mode) override {}
	virtual void light_directional_set_blend_splits([[maybe_unused]] RID p_light, [[maybe_unused]] bool p_enable) override {}
	virtual bool light_directional_get_blend_splits([[maybe_unused]] RID p_light) const override { return false; }
	virtual void light_directional_set_sky_mode([[maybe_unused]] RID p_light, [[maybe_unused]] RSE::LightDirectionalSkyMode p_mode) override {}
	virtual RSE::LightDirectionalSkyMode light_directional_get_sky_mode([[maybe_unused]] RID p_light) const override { return RSE::LIGHT_DIRECTIONAL_SKY_MODE_LIGHT_AND_SKY; }

	virtual RSE::LightDirectionalShadowMode light_directional_get_shadow_mode([[maybe_unused]] RID p_light) override { return RSE::LIGHT_DIRECTIONAL_SHADOW_ORTHOGONAL; }
	virtual RSE::LightOmniShadowMode light_omni_get_shadow_mode([[maybe_unused]] RID p_light) override { return RSE::LIGHT_OMNI_SHADOW_DUAL_PARABOLOID; }

	virtual void light_area_set_size([[maybe_unused]] RID p_light, [[maybe_unused]] const Vector2 &p_size) override {}
	virtual Vector2 light_area_get_size([[maybe_unused]] RID p_light) const override { return Vector2(); }
	virtual void light_area_set_normalize_energy([[maybe_unused]] RID p_light, [[maybe_unused]] bool p_enabled) override {}
	virtual bool light_area_get_normalize_energy([[maybe_unused]] RID p_light) const override { return true; }
	virtual void light_area_set_texture([[maybe_unused]] RID p_light, [[maybe_unused]] RID p_texture) override {}
	virtual RID light_area_get_texture([[maybe_unused]] RID p_light) const override { return RID(); }

	virtual bool light_has_shadow([[maybe_unused]] RID p_light) const override { return false; }
	virtual bool light_has_projector([[maybe_unused]] RID p_light) const override { return false; }

	virtual RSE::LightType light_get_type([[maybe_unused]] RID p_light) const override { return RSE::LIGHT_OMNI; }
	virtual AABB light_get_aabb([[maybe_unused]] RID p_light) const override { return AABB(); }
	virtual float light_get_param([[maybe_unused]] RID p_light, [[maybe_unused]] RSE::LightParam p_param) override { return 0.0; }
	virtual Color light_get_color([[maybe_unused]] RID p_light) override { return Color(); }
	virtual bool light_get_reverse_cull_face_mode([[maybe_unused]] RID p_light) const override { return false; }
	virtual RSE::LightBakeMode light_get_bake_mode([[maybe_unused]] RID p_light) override { return RSE::LIGHT_BAKE_DISABLED; }
	virtual uint32_t light_get_max_sdfgi_cascade([[maybe_unused]] RID p_light) override { return 0; }
	virtual uint64_t light_get_version([[maybe_unused]] RID p_light) const override { return 0; }
	virtual uint32_t light_get_cull_mask([[maybe_unused]] RID p_light) const override { return 0; }

	/* LIGHT INSTANCE API */

	RID light_instance_create([[maybe_unused]] RID p_light) override { return RID(); }
	void light_instance_free([[maybe_unused]] RID p_light) override {}
	void light_instance_set_transform([[maybe_unused]] RID p_light_instance, [[maybe_unused]] const Transform3D &p_transform) override {}
	void light_instance_set_aabb([[maybe_unused]] RID p_light_instance, [[maybe_unused]] const AABB &p_aabb) override {}
	void light_instance_set_shadow_transform([[maybe_unused]] RID p_light_instance, [[maybe_unused]] const Projection &p_projection, [[maybe_unused]] const Transform3D &p_transform, [[maybe_unused]] float p_far, [[maybe_unused]] float p_split, [[maybe_unused]] int p_pass, [[maybe_unused]] float p_shadow_texel_size, [[maybe_unused]] float p_bias_scale = 1.0, [[maybe_unused]] float p_range_begin = 0, [[maybe_unused]] const Vector2 &p_uv_scale = Vector2()) override {}
	void light_instance_mark_visible([[maybe_unused]] RID p_light_instance) override {}
	virtual bool light_instance_is_shadow_visible_at_position([[maybe_unused]] RID p_light_instance, [[maybe_unused]] const Vector3 &p_position) const override { return false; }

	/* PROBE API */
	virtual RID reflection_probe_allocate() override { return RID(); }
	virtual void reflection_probe_initialize([[maybe_unused]] RID p_rid) override {}
	virtual void reflection_probe_free([[maybe_unused]] RID p_rid) override {}

	virtual void reflection_probe_set_update_mode([[maybe_unused]] RID p_probe, [[maybe_unused]] RSE::ReflectionProbeUpdateMode p_mode) override {}
	virtual void reflection_probe_set_intensity([[maybe_unused]] RID p_probe, [[maybe_unused]] float p_intensity) override {}
	virtual void reflection_probe_set_blend_distance([[maybe_unused]] RID p_probe, [[maybe_unused]] float p_blend_distance) override {}
	virtual void reflection_probe_set_ambient_mode([[maybe_unused]] RID p_probe, [[maybe_unused]] RSE::ReflectionProbeAmbientMode p_mode) override {}
	virtual void reflection_probe_set_ambient_color([[maybe_unused]] RID p_probe, [[maybe_unused]] const Color &p_color) override {}
	virtual void reflection_probe_set_ambient_energy([[maybe_unused]] RID p_probe, [[maybe_unused]] float p_energy) override {}
	virtual void reflection_probe_set_max_distance([[maybe_unused]] RID p_probe, [[maybe_unused]] float p_distance) override {}
	virtual void reflection_probe_set_size([[maybe_unused]] RID p_probe, [[maybe_unused]] const Vector3 &p_size) override {}
	virtual void reflection_probe_set_origin_offset([[maybe_unused]] RID p_probe, [[maybe_unused]] const Vector3 &p_offset) override {}
	virtual void reflection_probe_set_as_interior([[maybe_unused]] RID p_probe, [[maybe_unused]] bool p_enable) override {}
	virtual void reflection_probe_set_enable_box_projection([[maybe_unused]] RID p_probe, [[maybe_unused]] bool p_enable) override {}
	virtual void reflection_probe_set_enable_shadows([[maybe_unused]] RID p_probe, [[maybe_unused]] bool p_enable) override {}
	virtual void reflection_probe_set_cull_mask([[maybe_unused]] RID p_probe, [[maybe_unused]] uint32_t p_layers) override {}
	virtual void reflection_probe_set_reflection_mask([[maybe_unused]] RID p_probe, [[maybe_unused]] uint32_t p_layers) override {}
	virtual void reflection_probe_set_resolution([[maybe_unused]] RID p_probe, [[maybe_unused]] int p_resolution) override {}
	virtual void reflection_probe_set_mesh_lod_threshold([[maybe_unused]] RID p_probe, [[maybe_unused]] float p_ratio) override {}
	virtual float reflection_probe_get_mesh_lod_threshold([[maybe_unused]] RID p_probe) const override { return 0.0; }

	virtual AABB reflection_probe_get_aabb([[maybe_unused]] RID p_probe) const override { return AABB(); }
	virtual RSE::ReflectionProbeUpdateMode reflection_probe_get_update_mode([[maybe_unused]] RID p_probe) const override { return RSE::REFLECTION_PROBE_UPDATE_ONCE; }
	virtual uint32_t reflection_probe_get_cull_mask([[maybe_unused]] RID p_probe) const override { return 0; }
	virtual uint32_t reflection_probe_get_reflection_mask([[maybe_unused]] RID p_probe) const override { return 0; }
	virtual Vector3 reflection_probe_get_size([[maybe_unused]] RID p_probe) const override { return Vector3(); }
	virtual Vector3 reflection_probe_get_origin_offset([[maybe_unused]] RID p_probe) const override { return Vector3(); }
	virtual float reflection_probe_get_origin_max_distance([[maybe_unused]] RID p_probe) const override { return 0.0; }
	virtual bool reflection_probe_renders_shadows([[maybe_unused]] RID p_probe) const override { return false; }

	/* REFLECTION ATLAS */

	virtual RID reflection_atlas_create() override { return RID(); }
	virtual void reflection_atlas_free([[maybe_unused]] RID p_ref_atlas) override {}
	virtual int reflection_atlas_get_size([[maybe_unused]] RID p_ref_atlas) const override { return 0; }
	virtual void reflection_atlas_set_size([[maybe_unused]] RID p_ref_atlas, [[maybe_unused]] int p_reflection_size, [[maybe_unused]] int p_reflection_count) override {}

	/* REFLECTION PROBE INSTANCE */

	virtual RID reflection_probe_instance_create([[maybe_unused]] RID p_probe) override { return RID(); }
	virtual void reflection_probe_instance_free([[maybe_unused]] RID p_instance) override {}
	virtual void reflection_probe_instance_set_transform([[maybe_unused]] RID p_instance, [[maybe_unused]] const Transform3D &p_transform) override {}
	virtual bool reflection_probe_has_atlas_index([[maybe_unused]] RID p_instance) override { return false; }
	virtual void reflection_probe_release_atlas_index([[maybe_unused]] RID p_instance) override {}
	virtual bool reflection_probe_instance_needs_redraw([[maybe_unused]] RID p_instance) override { return false; }
	virtual bool reflection_probe_instance_has_reflection([[maybe_unused]] RID p_instance) override { return false; }
	virtual bool reflection_probe_instance_begin_render([[maybe_unused]] RID p_instance, [[maybe_unused]] RID p_reflection_atlas) override { return false; }
	virtual bool reflection_probe_instance_end_render([[maybe_unused]] RID p_instance, [[maybe_unused]] RID p_reflection_atlas) override { return false; }
	virtual Ref<RenderSceneBuffers> reflection_probe_atlas_get_render_buffers([[maybe_unused]] RID p_reflection_atlas) override { return Ref<RenderSceneBuffers>(); }
	virtual bool reflection_probe_instance_postprocess_step([[maybe_unused]] RID p_instance) override { return true; }

	/* LIGHTMAP CAPTURE */

	bool owns_lightmap(RID p_rid) { return lightmap_owner.owns(p_rid); }

	virtual RID lightmap_allocate() override;
	virtual void lightmap_initialize(RID p_rid) override;
	virtual void lightmap_free(RID p_rid) override;

	virtual void lightmap_set_textures([[maybe_unused]] RID p_lightmap, [[maybe_unused]] RID p_light, [[maybe_unused]] bool p_uses_spherical_haromics) override {}
	virtual void lightmap_set_probe_bounds([[maybe_unused]] RID p_lightmap, [[maybe_unused]] const AABB &p_bounds) override {}
	virtual void lightmap_set_probe_interior([[maybe_unused]] RID p_lightmap, [[maybe_unused]] bool p_interior) override {}
	virtual void lightmap_set_probe_capture_data([[maybe_unused]] RID p_lightmap, [[maybe_unused]] const PackedVector3Array &p_points, [[maybe_unused]] const PackedColorArray &p_point_sh, [[maybe_unused]] const PackedInt32Array &p_tetrahedra, [[maybe_unused]] const PackedInt32Array &p_bsp_tree) override {}
	virtual void lightmap_set_baked_exposure_normalization([[maybe_unused]] RID p_lightmap, [[maybe_unused]] float p_exposure) override {}
	virtual PackedVector3Array lightmap_get_probe_capture_points([[maybe_unused]] RID p_lightmap) const override { return PackedVector3Array(); }
	virtual PackedColorArray lightmap_get_probe_capture_sh([[maybe_unused]] RID p_lightmap) const override { return PackedColorArray(); }
	virtual PackedInt32Array lightmap_get_probe_capture_tetrahedra([[maybe_unused]] RID p_lightmap) const override { return PackedInt32Array(); }
	virtual PackedInt32Array lightmap_get_probe_capture_bsp_tree([[maybe_unused]] RID p_lightmap) const override { return PackedInt32Array(); }
	virtual AABB lightmap_get_aabb([[maybe_unused]] RID p_lightmap) const override { return AABB(); }
	virtual void lightmap_tap_sh_light([[maybe_unused]] RID p_lightmap, [[maybe_unused]] const Vector3 &p_point, [[maybe_unused]] Color *r_sh) override {}
	virtual bool lightmap_is_interior([[maybe_unused]] RID p_lightmap) const override { return false; }
	virtual void lightmap_set_probe_capture_update_speed([[maybe_unused]] float p_speed) override {}
	virtual float lightmap_get_probe_capture_update_speed() const override { return 0; }

	virtual void lightmap_set_shadowmask_textures([[maybe_unused]] RID p_lightmap, [[maybe_unused]] RID p_shadow) override {}
	virtual RSE::ShadowmaskMode lightmap_get_shadowmask_mode([[maybe_unused]] RID p_lightmap) override { return RSE::SHADOWMASK_MODE_NONE; }
	virtual void lightmap_set_shadowmask_mode([[maybe_unused]] RID p_lightmap, [[maybe_unused]] RSE::ShadowmaskMode p_mode) override {}
	virtual float lightmap_get_specular_intensity([[maybe_unused]] RID p_lightmap) override { return 0.0f; }
	virtual void lightmap_set_specular_intensity([[maybe_unused]] RID p_lightmap, [[maybe_unused]] float p_intensity) override {}

	/* LIGHTMAP INSTANCE */

	bool owns_lightmap_instance(RID p_rid) { return lightmap_instance_owner.owns(p_rid); }

	RID lightmap_instance_create(RID p_lightmap) override;
	void lightmap_instance_free(RID p_lightmap) override;
	void lightmap_instance_set_transform([[maybe_unused]] RID p_lightmap, [[maybe_unused]] const Transform3D &p_transform) override {}

	/* SHADOW ATLAS API */
	virtual RID shadow_atlas_create() override { return RID(); }
	virtual void shadow_atlas_free([[maybe_unused]] RID p_atlas) override {}
	virtual void shadow_atlas_set_size([[maybe_unused]] RID p_atlas, [[maybe_unused]] int p_size, [[maybe_unused]] bool p_16_bits = true) override {}
	virtual void shadow_atlas_set_quadrant_subdivision([[maybe_unused]] RID p_atlas, [[maybe_unused]] int p_quadrant, [[maybe_unused]] int p_subdivision) override {}
	virtual bool shadow_atlas_update_light([[maybe_unused]] RID p_atlas, [[maybe_unused]] RID p_light_instance, [[maybe_unused]] float p_coverage, [[maybe_unused]] uint64_t p_light_version) override { return false; }

	virtual void shadow_atlas_update([[maybe_unused]] RID p_atlas) override {}

	virtual void directional_shadow_atlas_set_size([[maybe_unused]] int p_size, [[maybe_unused]] bool p_16_bits = true) override {}
	virtual int get_directional_light_shadow_size([[maybe_unused]] RID p_light_instance) override { return 0; }
	virtual void set_directional_shadow_count([[maybe_unused]] int p_count) override {}
};

} // namespace RendererDummy
