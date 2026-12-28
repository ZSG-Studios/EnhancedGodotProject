/**************************************************************************/
/*  rasterizer_scene_dummy.h                                              */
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

#include "core/templates/paged_allocator.h"
#include "servers/rendering/dummy/storage/utilities.h"
#include "servers/rendering/renderer_scene_render.h"

class Image;

template <typename T>
class TypedArray;

class RasterizerSceneDummy : public RendererSceneRender {
public:
	class GeometryInstanceDummy : public RenderGeometryInstance {
	public:
		GeometryInstanceDummy() {}

		virtual void _mark_dirty() override {}

		virtual void set_skeleton([[maybe_unused]] RID p_skeleton) override {}
		virtual void set_material_override([[maybe_unused]] RID p_override) override {}
		virtual void set_material_overlay([[maybe_unused]] RID p_overlay) override {}
		virtual void set_surface_materials([[maybe_unused]] const Vector<RID> &p_materials) override {}
		virtual void set_mesh_instance([[maybe_unused]] RID p_mesh_instance) override {}
		virtual void set_transform([[maybe_unused]] const Transform3D &p_transform, [[maybe_unused]] const AABB &p_aabb, [[maybe_unused]] const AABB &p_transformed_aabb) override {}
		virtual void reset_motion_vectors() override {}
		virtual void set_pivot_data([[maybe_unused]] float p_sorting_offset, [[maybe_unused]] bool p_use_aabb_center) override {}
		virtual void set_lod_bias([[maybe_unused]] float p_lod_bias) override {}
		virtual void set_layer_mask([[maybe_unused]] uint32_t p_layer_mask) override {}
		virtual void set_fade_range([[maybe_unused]] bool p_enable_near, [[maybe_unused]] float p_near_begin, [[maybe_unused]] float p_near_end, [[maybe_unused]] bool p_enable_far, [[maybe_unused]] float p_far_begin, [[maybe_unused]] float p_far_end) override {}
		virtual void set_parent_fade_alpha([[maybe_unused]] float p_alpha) override {}
		virtual void set_transparency([[maybe_unused]] float p_transparency) override {}
		virtual void set_use_baked_light([[maybe_unused]] bool p_enable) override {}
		virtual void set_use_dynamic_gi([[maybe_unused]] bool p_enable) override {}
		virtual void set_use_lightmap([[maybe_unused]] RID p_lightmap_instance, [[maybe_unused]] const Rect2 &p_lightmap_uv_scale, [[maybe_unused]] int p_lightmap_slice_index) override {}
		virtual void set_lightmap_capture([[maybe_unused]] const Color *p_sh9) override {}
		virtual void set_instance_shader_uniforms_offset([[maybe_unused]] int32_t p_offset) override {}
		virtual void set_cast_double_sided_shadows([[maybe_unused]] bool p_enable) override {}

		virtual Transform3D get_transform() override { return Transform3D(); }
		virtual AABB get_aabb() override { return AABB(); }

		virtual void clear_light_instances() override {}
		virtual void pair_light_instance([[maybe_unused]] const RID p_light_instance, [[maybe_unused]] RSE::LightType light_type, [[maybe_unused]] uint32_t placement_idx) override {}
		virtual void pair_reflection_probe_instances([[maybe_unused]] const RID *p_reflection_probe_instances, [[maybe_unused]] uint32_t p_reflection_probe_instance_count) override {}
		virtual void pair_decal_instances([[maybe_unused]] const RID *p_decal_instances, [[maybe_unused]] uint32_t p_decal_instance_count) override {}
		virtual void pair_voxel_gi_instances([[maybe_unused]] const RID *p_voxel_gi_instances, [[maybe_unused]] uint32_t p_voxel_gi_instance_count) override {}

		virtual void set_softshadow_projector_pairing([[maybe_unused]] bool p_softshadow, [[maybe_unused]] bool p_projector) override {}
	};

	PagedAllocator<GeometryInstanceDummy> geometry_instance_alloc;

public:
	RenderGeometryInstance *geometry_instance_create(RID p_base) override {
		RSE::InstanceType type = RendererDummy::Utilities::get_singleton()->get_base_type(p_base);
		ERR_FAIL_COND_V(!((1 << type) & RSE::INSTANCE_GEOMETRY_MASK), nullptr);

		GeometryInstanceDummy *ginstance = geometry_instance_alloc.alloc();

		return ginstance;
	}

	void geometry_instance_free(RenderGeometryInstance *p_geometry_instance) override {
		GeometryInstanceDummy *ginstance = static_cast<GeometryInstanceDummy *>(p_geometry_instance);
		ERR_FAIL_NULL(ginstance);

		geometry_instance_alloc.free(ginstance);
	}

	uint32_t geometry_instance_get_pair_mask() override { return 0; }

	virtual uint32_t get_max_lights_total() override { return 0; }
	virtual uint32_t get_max_lights_per_mesh() override { return 0; }

	/* PIPELINES */

	virtual void mesh_generate_pipelines([[maybe_unused]] RID p_mesh, [[maybe_unused]] bool p_background_compilation) override {}
	virtual uint32_t get_pipeline_compilations([[maybe_unused]] RSE::PipelineSource p_source) override { return 0; }

	/* SDFGI UPDATE */

	void sdfgi_update([[maybe_unused]] const Ref<RenderSceneBuffers> &p_render_buffers, [[maybe_unused]] RID p_environment, [[maybe_unused]] const Vector3 &p_world_position) override {}
	int sdfgi_get_pending_region_count([[maybe_unused]] const Ref<RenderSceneBuffers> &p_render_buffers) const override { return 0; }
	AABB sdfgi_get_pending_region_bounds([[maybe_unused]] const Ref<RenderSceneBuffers> &p_render_buffers, [[maybe_unused]] int p_region) const override { return AABB(); }
	uint32_t sdfgi_get_pending_region_cascade([[maybe_unused]] const Ref<RenderSceneBuffers> &p_render_buffers, [[maybe_unused]] int p_region) const override { return 0; }

	/* SKY API */

	RID sky_allocate() override { return RID(); }
	void sky_initialize([[maybe_unused]] RID p_rid) override {}
	void sky_set_radiance_size([[maybe_unused]] RID p_sky, [[maybe_unused]] int p_radiance_size) override {}
	void sky_set_mode([[maybe_unused]] RID p_sky, [[maybe_unused]] RSE::SkyMode p_samples) override {}
	void sky_set_material([[maybe_unused]] RID p_sky, [[maybe_unused]] RID p_material) override {}
	Ref<Image> sky_bake_panorama([[maybe_unused]] RID p_sky, [[maybe_unused]] float p_energy, [[maybe_unused]] bool p_bake_irradiance, [[maybe_unused]] const Size2i &p_size) override { return Ref<Image>(); }

	/* ENVIRONMENT API */

	void environment_glow_set_use_bicubic_upscale([[maybe_unused]] bool p_enable) override {}

	void environment_set_ssr_half_size([[maybe_unused]] bool p_half_size) override {}
	void environment_set_ssr_roughness_quality([[maybe_unused]] RSE::EnvironmentSSRRoughnessQuality p_quality) override {}

	void environment_set_ssao_quality([[maybe_unused]] RSE::EnvironmentSSAOQuality p_quality, [[maybe_unused]] bool p_half_size, [[maybe_unused]] float p_adaptive_target, [[maybe_unused]] int p_blur_passes, [[maybe_unused]] float p_fadeout_from, [[maybe_unused]] float p_fadeout_to) override {}

	void environment_set_ssil_quality([[maybe_unused]] RSE::EnvironmentSSILQuality p_quality, [[maybe_unused]] bool p_half_size, [[maybe_unused]] float p_adaptive_target, [[maybe_unused]] int p_blur_passes, [[maybe_unused]] float p_fadeout_from, [[maybe_unused]] float p_fadeout_to) override {}

	void environment_set_sdfgi_ray_count([[maybe_unused]] RSE::EnvironmentSDFGIRayCount p_ray_count) override {}
	void environment_set_sdfgi_frames_to_converge([[maybe_unused]] RSE::EnvironmentSDFGIFramesToConverge p_frames) override {}
	void environment_set_sdfgi_frames_to_update_light([[maybe_unused]] RSE::EnvironmentSDFGIFramesToUpdateLight p_update) override {}

	void environment_set_volumetric_fog_volume_size([[maybe_unused]] int p_size, [[maybe_unused]] int p_depth) override {}
	void environment_set_volumetric_fog_filter_active([[maybe_unused]] bool p_enable) override {}

	Ref<Image> environment_bake_panorama([[maybe_unused]] RID p_env, [[maybe_unused]] bool p_bake_irradiance, [[maybe_unused]] const Size2i &p_size) override { return Ref<Image>(); }

	void positional_soft_shadow_filter_set_quality([[maybe_unused]] RSE::ShadowQuality p_quality) override {}
	void directional_soft_shadow_filter_set_quality([[maybe_unused]] RSE::ShadowQuality p_quality) override {}

	RID fog_volume_instance_create([[maybe_unused]] RID p_fog_volume) override { return RID(); }
	void fog_volume_instance_set_transform([[maybe_unused]] RID p_fog_volume_instance, [[maybe_unused]] const Transform3D &p_transform) override {}
	void fog_volume_instance_set_active([[maybe_unused]] RID p_fog_volume_instance, [[maybe_unused]] bool p_active) override {}
	RID fog_volume_instance_get_volume([[maybe_unused]] RID p_fog_volume_instance) const override { return RID(); }
	Vector3 fog_volume_instance_get_position([[maybe_unused]] RID p_fog_volume_instance) const override { return Vector3(); }

	RID voxel_gi_instance_create([[maybe_unused]] RID p_voxel_gi) override { return RID(); }
	void voxel_gi_instance_set_transform_to_data([[maybe_unused]] RID p_probe, [[maybe_unused]] const Transform3D &p_xform) override {}
	bool voxel_gi_needs_update([[maybe_unused]] RID p_probe) const override { return false; }
	void voxel_gi_update([[maybe_unused]] RID p_probe, [[maybe_unused]] bool p_update_light_instances, [[maybe_unused]] const Vector<RID> &p_light_instances, [[maybe_unused]] const PagedArray<RenderGeometryInstance *> &p_dynamic_objects) override {}

	void voxel_gi_set_quality(RSE::VoxelGIQuality) override {}

	void render_scene([[maybe_unused]] const Ref<RenderSceneBuffers> &p_render_buffers, [[maybe_unused]] const CameraData *p_camera_data, [[maybe_unused]] const CameraData *p_prev_camera_data, [[maybe_unused]] const PagedArray<RenderGeometryInstance *> &p_instances, [[maybe_unused]] const PagedArray<RID> &p_lights, [[maybe_unused]] const PagedArray<RID> &p_reflection_probes, [[maybe_unused]] const PagedArray<RID> &p_voxel_gi_instances, [[maybe_unused]] const PagedArray<RID> &p_decals, [[maybe_unused]] const PagedArray<RID> &p_lightmaps, [[maybe_unused]] const PagedArray<RID> &p_fog_volumes, [[maybe_unused]] RID p_environment, [[maybe_unused]] RID p_camera_attributes, [[maybe_unused]] RID p_compositor, [[maybe_unused]] RID p_shadow_atlas, [[maybe_unused]] RID p_occluder_debug_tex, [[maybe_unused]] RID p_reflection_atlas, [[maybe_unused]] RID p_reflection_probe, [[maybe_unused]] int p_reflection_probe_pass, [[maybe_unused]] float p_screen_mesh_lod_threshold, [[maybe_unused]] const RenderShadowData *p_render_shadows, [[maybe_unused]] int p_render_shadow_count, [[maybe_unused]] const RenderSDFGIData *p_render_sdfgi_regions, [[maybe_unused]] int p_render_sdfgi_region_count, [[maybe_unused]] float p_window_output_max_value, [[maybe_unused]] const RenderSDFGIUpdateData *p_sdfgi_update_data = nullptr, [[maybe_unused]] RenderingServerTypes::RenderInfo *r_info = nullptr) override {}
	void render_material([[maybe_unused]] const Transform3D &p_cam_transform, [[maybe_unused]] const Projection &p_cam_projection, [[maybe_unused]] bool p_cam_orthogonal, [[maybe_unused]] const PagedArray<RenderGeometryInstance *> &p_instances, [[maybe_unused]] RID p_framebuffer, [[maybe_unused]] const Rect2i &p_region) override {}
	void render_particle_collider_heightfield([[maybe_unused]] RID p_collider, [[maybe_unused]] const Transform3D &p_transform, [[maybe_unused]] const PagedArray<RenderGeometryInstance *> &p_instances) override {}

	void set_scene_pass([[maybe_unused]] uint64_t p_pass) override {}
	void set_time([[maybe_unused]] double p_time, [[maybe_unused]] double p_step) override {}
	void set_debug_draw_mode([[maybe_unused]] RSE::ViewportDebugDraw p_debug_draw) override {}

	Ref<RenderSceneBuffers> render_buffers_create() override { return Ref<RenderSceneBuffers>(); }
	void gi_set_use_half_resolution([[maybe_unused]] bool p_enable) override {}

	void screen_space_roughness_limiter_set_active([[maybe_unused]] bool p_enable, [[maybe_unused]] float p_amount, [[maybe_unused]] float p_curve) override {}
	bool screen_space_roughness_limiter_is_active() const override { return false; }

	void sub_surface_scattering_set_quality([[maybe_unused]] RSE::SubSurfaceScatteringQuality p_quality) override {}
	void sub_surface_scattering_set_scale([[maybe_unused]] float p_scale, [[maybe_unused]] float p_depth_scale) override {}

	TypedArray<Image> bake_render_uv2(RID p_base, const TypedArray<RID> &p_material_overrides, const Size2i &p_image_size) override;
	PackedByteArray bake_render_area_light_atlas([[maybe_unused]] const TypedArray<RID> &p_area_light_textures, [[maybe_unused]] const TypedArray<Rect2> &p_area_light_atlas_texture_rects, [[maybe_unused]] const Size2i &p_size, [[maybe_unused]] int p_mipmaps) override { return PackedByteArray(); }

	bool free(RID p_rid) override;
	void update() override {}
	void sdfgi_set_debug_probe_select([[maybe_unused]] const Vector3 &p_position, [[maybe_unused]] const Vector3 &p_dir) override {}

	virtual void decals_set_filter([[maybe_unused]] RSE::DecalFilter p_filter) override {}
	virtual void light_projectors_set_filter([[maybe_unused]] RSE::LightProjectorFilter p_filter) override {}
	virtual void lightmaps_set_bicubic_filter([[maybe_unused]] bool p_enable) override {}
	virtual void material_set_use_debanding([[maybe_unused]] bool p_enable) override {}

	RasterizerSceneDummy() {}
	~RasterizerSceneDummy() {}
};
