/**************************************************************************/
/*  texture_storage.h                                                     */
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
#include "servers/rendering/storage/texture_storage.h"

namespace RendererDummy {

class TextureStorage : public RendererTextureStorage {
private:
	static inline TextureStorage *singleton = nullptr;

	struct DummyTexture {
		Ref<Image> image;
	};
	mutable RID_PtrOwner<DummyTexture, true> texture_owner;

public:
	static TextureStorage *get_singleton() { return singleton; }

	TextureStorage() { singleton = this; }
	~TextureStorage() { singleton = nullptr; }

	/* Canvas Texture API */

	virtual RID canvas_texture_allocate() override { return RID(); }
	virtual void canvas_texture_initialize([[maybe_unused]] RID p_rid) override {}
	virtual void canvas_texture_free([[maybe_unused]] RID p_rid) override {}

	virtual void canvas_texture_set_channel([[maybe_unused]] RID p_canvas_texture, [[maybe_unused]] RSE::CanvasTextureChannel p_channel, [[maybe_unused]] RID p_texture) override {}
	virtual void canvas_texture_set_shading_parameters([[maybe_unused]] RID p_canvas_texture, [[maybe_unused]] const Color &p_base_color, [[maybe_unused]] float p_shininess) override {}

	virtual void canvas_texture_set_texture_filter([[maybe_unused]] RID p_item, [[maybe_unused]] RSE::CanvasItemTextureFilter p_filter) override {}
	virtual void canvas_texture_set_texture_repeat([[maybe_unused]] RID p_item, [[maybe_unused]] RSE::CanvasItemTextureRepeat p_repeat) override {}

	/* Texture API */

	bool owns_texture(RID p_rid) { return texture_owner.owns(p_rid); }

	virtual RID texture_allocate() override {
		DummyTexture *texture = memnew(DummyTexture);
		ERR_FAIL_NULL_V(texture, RID());
		return texture_owner.make_rid(texture);
	}

	virtual void texture_free(RID p_rid) override {
		// delete the texture
		DummyTexture *texture = texture_owner.get_or_null(p_rid);
		ERR_FAIL_NULL(texture);
		texture_owner.free(p_rid);
		memdelete(texture);
	}

	virtual void texture_2d_initialize(RID p_texture, const Ref<Image> &p_image) override {
		DummyTexture *t = texture_owner.get_or_null(p_texture);
		ERR_FAIL_NULL(t);
		t->image = p_image->duplicate();
	}
	virtual void texture_2d_layered_initialize([[maybe_unused]] RID p_texture, [[maybe_unused]] const Vector<Ref<Image>> &p_layers, [[maybe_unused]] RSE::TextureLayeredType p_layered_type) override {}
	virtual void texture_3d_initialize([[maybe_unused]] RID p_texture, Image::Format, [[maybe_unused]] int p_width, [[maybe_unused]] int p_height, [[maybe_unused]] int p_depth, [[maybe_unused]] bool p_mipmaps, [[maybe_unused]] const Vector<Ref<Image>> &p_data) override {}
	virtual void texture_external_initialize([[maybe_unused]] RID p_texture, [[maybe_unused]] int p_width, [[maybe_unused]] int p_height, [[maybe_unused]] uint64_t p_external_buffer) override {}
	virtual void texture_proxy_initialize([[maybe_unused]] RID p_texture, [[maybe_unused]] RID p_base) override {} //all slices, then all the mipmaps, must be coherent
	virtual void texture_drawable_initialize([[maybe_unused]] RID p_texture, [[maybe_unused]] int p_width, [[maybe_unused]] int p_height, [[maybe_unused]] RSE::TextureDrawableFormat p_format, [[maybe_unused]] const Color &p_color, [[maybe_unused]] bool p_with_mipmaps) override {}

	virtual RID texture_create_from_native_handle([[maybe_unused]] RSE::TextureType p_type, [[maybe_unused]] Image::Format p_format, [[maybe_unused]] uint64_t p_native_handle, [[maybe_unused]] int p_width, [[maybe_unused]] int p_height, [[maybe_unused]] int p_depth, [[maybe_unused]] int p_layers = 1, [[maybe_unused]] RSE::TextureLayeredType p_layered_type = RSE::TEXTURE_LAYERED_2D_ARRAY) override { return RID(); }

	virtual void texture_2d_update([[maybe_unused]] RID p_texture, [[maybe_unused]] const Ref<Image> &p_image, [[maybe_unused]] int p_layer = 0) override {}
	virtual void texture_3d_update([[maybe_unused]] RID p_texture, [[maybe_unused]] const Vector<Ref<Image>> &p_data) override {}
	virtual void texture_external_update([[maybe_unused]] RID p_texture, [[maybe_unused]] int p_width, [[maybe_unused]] int p_height, [[maybe_unused]] uint64_t p_external_buffer) override {}
	virtual void texture_proxy_update([[maybe_unused]] RID p_proxy, [[maybe_unused]] RID p_base) override {}

	virtual void texture_drawable_blit_rect([[maybe_unused]] const TypedArray<RID> &p_textures, [[maybe_unused]] const Rect2i &p_rect, [[maybe_unused]] RID p_material, [[maybe_unused]] const Color &p_modulate, [[maybe_unused]] const TypedArray<RID> &p_source_textures, [[maybe_unused]] int p_to_mipmap) override {}

	//these two APIs can be used together or in combination with the others.
	virtual void texture_2d_placeholder_initialize([[maybe_unused]] RID p_texture) override {}
	virtual void texture_2d_layered_placeholder_initialize([[maybe_unused]] RID p_texture, [[maybe_unused]] RSE::TextureLayeredType p_layered_type) override {}
	virtual void texture_3d_placeholder_initialize([[maybe_unused]] RID p_texture) override {}

	virtual Ref<Image> texture_2d_get(RID p_texture) const override {
		DummyTexture *t = texture_owner.get_or_null(p_texture);
		ERR_FAIL_NULL_V(t, Ref<Image>());
		return t->image;
	}
	virtual Ref<Image> texture_2d_layer_get([[maybe_unused]] RID p_texture, [[maybe_unused]] int p_layer) const override { return Ref<Image>(); }
	virtual Vector<Ref<Image>> texture_3d_get([[maybe_unused]] RID p_texture) const override { return Vector<Ref<Image>>(); }

	virtual void texture_drawable_generate_mipmaps([[maybe_unused]] RID p_texture) override {}
	virtual RID texture_drawable_get_default_material() const override { return RID(); }

	virtual void texture_replace([[maybe_unused]] RID p_texture, RID p_by_texture) override { texture_free(p_by_texture); }
	virtual void texture_replace_compatible([[maybe_unused]] RID p_texture, RID p_by_texture) override { texture_free(p_by_texture); }
	virtual void texture_set_size_override([[maybe_unused]] RID p_texture, [[maybe_unused]] int p_width, [[maybe_unused]] int p_height) override {}

	virtual void texture_set_path([[maybe_unused]] RID p_texture, [[maybe_unused]] const String &p_path) override {}
	virtual String texture_get_path([[maybe_unused]] RID p_texture) const override { return String(); }

	virtual Image::Format texture_get_format([[maybe_unused]] RID p_texture) const override { return Image::FORMAT_MAX; }

	virtual void texture_set_detect_3d_callback([[maybe_unused]] RID p_texture, [[maybe_unused]] RenderingServerTypes::TextureDetectCallback p_callback, [[maybe_unused]] void *p_userdata) override {}
	virtual void texture_set_detect_normal_callback([[maybe_unused]] RID p_texture, [[maybe_unused]] RenderingServerTypes::TextureDetectCallback p_callback, [[maybe_unused]] void *p_userdata) override {}
	virtual void texture_set_detect_roughness_callback([[maybe_unused]] RID p_texture, [[maybe_unused]] RenderingServerTypes::TextureDetectRoughnessCallback p_callback, [[maybe_unused]] void *p_userdata) override {}

	virtual void texture_debug_usage([[maybe_unused]] List<RenderingServerTypes::TextureInfo> *r_info) override {}

	virtual void texture_set_force_redraw_if_visible([[maybe_unused]] RID p_texture, [[maybe_unused]] bool p_enable) override {}

	virtual Size2 texture_size_with_proxy([[maybe_unused]] RID p_proxy) override { return Size2(); }

	virtual void texture_rd_initialize([[maybe_unused]] RID p_texture, [[maybe_unused]] const RID &p_rd_texture, [[maybe_unused]] const RSE::TextureLayeredType p_layer_type = RSE::TEXTURE_LAYERED_2D_ARRAY) override {}
	virtual RID texture_get_rd_texture([[maybe_unused]] RID p_texture, [[maybe_unused]] bool p_srgb = false) const override { return RID(); }
	virtual uint64_t texture_get_native_handle([[maybe_unused]] RID p_texture, [[maybe_unused]] bool p_srgb = false) const override { return 0; }

	/* AREA LIGHT ATLAS API */
	virtual void texture_add_to_area_light_atlas([[maybe_unused]] RID p_texture) override {}
	virtual void texture_remove_from_area_light_atlas([[maybe_unused]] RID p_texture) override {}

	/* DECAL API */
	virtual RID decal_allocate() override { return RID(); }
	virtual void decal_initialize([[maybe_unused]] RID p_rid) override {}
	virtual void decal_free([[maybe_unused]] RID p_rid) override {}

	virtual void decal_set_size([[maybe_unused]] RID p_decal, [[maybe_unused]] const Vector3 &p_size) override {}
	virtual void decal_set_texture([[maybe_unused]] RID p_decal, [[maybe_unused]] RSE::DecalTexture p_type, [[maybe_unused]] RID p_texture) override {}
	virtual void decal_set_emission_energy([[maybe_unused]] RID p_decal, [[maybe_unused]] float p_energy) override {}
	virtual void decal_set_albedo_mix([[maybe_unused]] RID p_decal, [[maybe_unused]] float p_mix) override {}
	virtual void decal_set_modulate([[maybe_unused]] RID p_decal, [[maybe_unused]] const Color &p_modulate) override {}
	virtual void decal_set_cull_mask([[maybe_unused]] RID p_decal, [[maybe_unused]] uint32_t p_layers) override {}
	virtual void decal_set_distance_fade([[maybe_unused]] RID p_decal, [[maybe_unused]] bool p_enabled, [[maybe_unused]] float p_begin, [[maybe_unused]] float p_length) override {}
	virtual void decal_set_fade([[maybe_unused]] RID p_decal, [[maybe_unused]] float p_above, [[maybe_unused]] float p_below) override {}
	virtual void decal_set_normal_fade([[maybe_unused]] RID p_decal, [[maybe_unused]] float p_fade) override {}

	virtual AABB decal_get_aabb([[maybe_unused]] RID p_decal) const override { return AABB(); }
	virtual uint32_t decal_get_cull_mask([[maybe_unused]] RID p_decal) const override { return 0; }

	virtual void texture_add_to_decal_atlas([[maybe_unused]] RID p_texture, [[maybe_unused]] bool p_panorama_to_dp = false) override {}
	virtual void texture_remove_from_decal_atlas([[maybe_unused]] RID p_texture, [[maybe_unused]] bool p_panorama_to_dp = false) override {}

	/* DECAL INSTANCE */

	virtual RID decal_instance_create([[maybe_unused]] RID p_decal) override { return RID(); }
	virtual void decal_instance_free([[maybe_unused]] RID p_decal_instance) override {}
	virtual void decal_instance_set_transform([[maybe_unused]] RID p_decal, [[maybe_unused]] const Transform3D &p_transform) override {}
	virtual void decal_instance_set_sorting_offset([[maybe_unused]] RID p_decal_instance, [[maybe_unused]] float p_sorting_offset) override {}

	/* RENDER TARGET */

	virtual RID render_target_create() override { return RID(); }
	virtual void render_target_free([[maybe_unused]] RID p_rid) override {}
	virtual void render_target_set_position([[maybe_unused]] RID p_render_target, [[maybe_unused]] int p_x, [[maybe_unused]] int p_y) override {}
	virtual Point2i render_target_get_position([[maybe_unused]] RID p_render_target) const override { return Point2i(); }
	virtual void render_target_set_size([[maybe_unused]] RID p_render_target, [[maybe_unused]] int p_width, [[maybe_unused]] int p_height, [[maybe_unused]] uint32_t p_view_count) override {}
	virtual Size2i render_target_get_size([[maybe_unused]] RID p_render_target) const override { return Size2i(); }
	virtual void render_target_set_transparent([[maybe_unused]] RID p_render_target, [[maybe_unused]] bool p_is_transparent) override {}
	virtual bool render_target_get_transparent([[maybe_unused]] RID p_render_target) const override { return false; }
	virtual void render_target_set_direct_to_screen([[maybe_unused]] RID p_render_target, [[maybe_unused]] bool p_direct_to_screen) override {}
	virtual bool render_target_get_direct_to_screen([[maybe_unused]] RID p_render_target) const override { return false; }
	virtual bool render_target_was_used([[maybe_unused]] RID p_render_target) const override { return false; }
	virtual void render_target_set_as_unused([[maybe_unused]] RID p_render_target) override {}
	virtual void render_target_set_msaa([[maybe_unused]] RID p_render_target, [[maybe_unused]] RSE::ViewportMSAA p_msaa) override {}
	virtual RSE::ViewportMSAA render_target_get_msaa([[maybe_unused]] RID p_render_target) const override { return RSE::VIEWPORT_MSAA_DISABLED; }
	virtual void render_target_set_msaa_needs_resolve([[maybe_unused]] RID p_render_target, [[maybe_unused]] bool p_needs_resolve) override {}
	virtual bool render_target_get_msaa_needs_resolve([[maybe_unused]] RID p_render_target) const override { return false; }
	virtual void render_target_do_msaa_resolve([[maybe_unused]] RID p_render_target) override {}
	virtual void render_target_set_use_hdr([[maybe_unused]] RID p_render_target, [[maybe_unused]] bool p_use_hdr_2d) override {}
	virtual bool render_target_is_using_hdr([[maybe_unused]] RID p_render_target) const override { return false; }
	virtual void render_target_set_use_debanding([[maybe_unused]] RID p_render_target, [[maybe_unused]] bool p_use_debanding) override {}
	virtual bool render_target_is_using_debanding([[maybe_unused]] RID p_render_target) const override { return false; }

	virtual void render_target_request_clear([[maybe_unused]] RID p_render_target, [[maybe_unused]] const Color &p_clear_color) override {}
	virtual bool render_target_is_clear_requested([[maybe_unused]] RID p_render_target) override { return false; }
	virtual Color render_target_get_clear_request_color([[maybe_unused]] RID p_render_target) override { return Color(); }
	virtual void render_target_disable_clear_request([[maybe_unused]] RID p_render_target) override {}
	virtual void render_target_do_clear_request([[maybe_unused]] RID p_render_target) override {}

	virtual void render_target_set_sdf_size_and_scale([[maybe_unused]] RID p_render_target, [[maybe_unused]] RSE::ViewportSDFOversize p_size, [[maybe_unused]] RSE::ViewportSDFScale p_scale) override {}
	virtual Rect2i render_target_get_sdf_rect([[maybe_unused]] RID p_render_target) const override { return Rect2i(); }
	virtual void render_target_mark_sdf_enabled([[maybe_unused]] RID p_render_target, [[maybe_unused]] bool p_enabled) override {}

	virtual void render_target_set_vrs_mode([[maybe_unused]] RID p_render_target, [[maybe_unused]] RSE::ViewportVRSMode p_mode) override {}
	virtual RSE::ViewportVRSMode render_target_get_vrs_mode([[maybe_unused]] RID p_render_target) const override { return RSE::VIEWPORT_VRS_DISABLED; }
	virtual void render_target_set_vrs_update_mode([[maybe_unused]] RID p_render_target, [[maybe_unused]] RSE::ViewportVRSUpdateMode p_mode) override {}
	virtual RSE::ViewportVRSUpdateMode render_target_get_vrs_update_mode([[maybe_unused]] RID p_render_target) const override { return RSE::VIEWPORT_VRS_UPDATE_DISABLED; }
	virtual void render_target_set_vrs_texture([[maybe_unused]] RID p_render_target, [[maybe_unused]] RID p_texture) override {}
	virtual RID render_target_get_vrs_texture([[maybe_unused]] RID p_render_target) const override { return RID(); }

	virtual void render_target_set_override([[maybe_unused]] RID p_render_target, [[maybe_unused]] RID p_color_texture, [[maybe_unused]] RID p_depth_texture, [[maybe_unused]] RID p_velocity_texture, [[maybe_unused]] RID p_velocity_depth_texture) override {}
	virtual RID render_target_get_override_color([[maybe_unused]] RID p_render_target) const override { return RID(); }
	virtual RID render_target_get_override_depth([[maybe_unused]] RID p_render_target) const override { return RID(); }
	virtual RID render_target_get_override_velocity([[maybe_unused]] RID p_render_target) const override { return RID(); }
	virtual RID render_target_get_override_velocity_depth([[maybe_unused]] RID p_render_target) const override { return RID(); }

	virtual void render_target_set_render_region([[maybe_unused]] RID p_render_target, [[maybe_unused]] const Rect2i &p_render_region) override {}
	virtual Rect2i render_target_get_render_region([[maybe_unused]] RID p_render_target) const override { return Rect2i(); }

	virtual void render_target_set_subsampled_enabled([[maybe_unused]] RID p_render_target, [[maybe_unused]] bool p_enabled) override {}
	virtual bool render_target_is_subsampled_enabled([[maybe_unused]] RID p_render_target) const override { return false; }

	virtual void render_target_set_subsampled_allowed([[maybe_unused]] RID p_render_target, [[maybe_unused]] bool p_allowed) override {}
	virtual bool render_target_is_subsampled_allowed([[maybe_unused]] RID p_render_target) const override { return false; }

	virtual RID render_target_get_texture([[maybe_unused]] RID p_render_target) override { return RID(); }

	virtual void render_target_set_velocity_target_size([[maybe_unused]] RID p_render_target, [[maybe_unused]] const Size2i &p_target_size) override {}
	virtual Size2i render_target_get_velocity_target_size([[maybe_unused]] RID p_render_target) const override { return Size2i(0, 0); }

	virtual void texture_2d_attach_streaming_state([[maybe_unused]] RID p_texture, [[maybe_unused]] RID p_streaming_state) override {}
};

} // namespace RendererDummy
