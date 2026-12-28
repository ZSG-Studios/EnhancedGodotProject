/**************************************************************************/
/*  rasterizer_canvas_dummy.h                                             */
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

#include "servers/rendering/renderer_canvas_render.h"

class RasterizerCanvasDummy : public RendererCanvasRender {
public:
	PolygonID request_polygon([[maybe_unused]] const Vector<int> &p_indices, [[maybe_unused]] const Vector<Point2> &p_points, [[maybe_unused]] const Vector<Color> &p_colors, [[maybe_unused]] const Vector<Point2> &p_uvs = Vector<Point2>(), [[maybe_unused]] const Vector<int> &p_bones = Vector<int>(), [[maybe_unused]] const Vector<float> &p_weights = Vector<float>(), [[maybe_unused]] int p_count = -1) override { return 0; }
	void free_polygon([[maybe_unused]] PolygonID p_polygon) override {}

	void canvas_render_items([[maybe_unused]] RID p_to_render_target, [[maybe_unused]] Item *p_item_list, [[maybe_unused]] const Color &p_modulate, [[maybe_unused]] Light *p_light_list, [[maybe_unused]] Light *p_directional_list, [[maybe_unused]] const Transform2D &p_canvas_transform, [[maybe_unused]] RSE::CanvasItemTextureFilter p_default_filter, [[maybe_unused]] RSE::CanvasItemTextureRepeat p_default_repeat, [[maybe_unused]] bool p_snap_2d_vertices_to_pixel, [[maybe_unused]] bool &r_sdf_used, [[maybe_unused]] RenderingServerTypes::RenderInfo *r_render_info = nullptr) override {}

	RID light_create() override { return RID(); }
	void light_set_texture([[maybe_unused]] RID p_rid, [[maybe_unused]] RID p_texture) override {}
	void light_set_use_shadow([[maybe_unused]] RID p_rid, [[maybe_unused]] bool p_enable) override {}
	void light_update_shadow([[maybe_unused]] RID p_rid, [[maybe_unused]] int p_shadow_index, [[maybe_unused]] const Transform2D &p_light_xform, [[maybe_unused]] int p_light_mask, [[maybe_unused]] float p_near, [[maybe_unused]] float p_far, [[maybe_unused]] LightOccluderInstance *p_occluders, [[maybe_unused]] const Rect2 &p_light_rect) override {}
	void light_update_directional_shadow([[maybe_unused]] RID p_rid, [[maybe_unused]] int p_shadow_index, [[maybe_unused]] const Transform2D &p_light_xform, [[maybe_unused]] int p_light_mask, [[maybe_unused]] float p_cull_distance, [[maybe_unused]] const Rect2 &p_clip_rect, [[maybe_unused]] LightOccluderInstance *p_occluders) override {}

	void render_sdf([[maybe_unused]] RID p_render_target, [[maybe_unused]] LightOccluderInstance *p_occluders) override {}
	RID occluder_polygon_create() override { return RID(); }
	void occluder_polygon_set_shape([[maybe_unused]] RID p_occluder, [[maybe_unused]] const Vector<Vector2> &p_points, [[maybe_unused]] bool p_closed) override {}
	void occluder_polygon_set_cull_mode([[maybe_unused]] RID p_occluder, [[maybe_unused]] RSE::CanvasOccluderPolygonCullMode p_mode) override {}
	void set_shadow_texture_size([[maybe_unused]] int p_size) override {}

	bool free([[maybe_unused]] RID p_rid) override { return true; }
	void update() override {}

	virtual void set_debug_redraw([[maybe_unused]] bool p_enabled, [[maybe_unused]] double p_time, [[maybe_unused]] const Color &p_color) override {}
	virtual uint32_t get_pipeline_compilations([[maybe_unused]] RSE::PipelineSource p_source) override { return 0; }

	RasterizerCanvasDummy() {}
	~RasterizerCanvasDummy() {}
};
