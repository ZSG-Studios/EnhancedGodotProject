/**************************************************************************/
/*  gi.h                                                                  */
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

#include "core/math/aabb.h"
#include "core/math/transform_3d.h"
#include "core/math/vector3i.h"
#include "core/templates/rid.h"
#include "servers/rendering/environment/renderer_gi.h"

namespace RendererDummy {

class GI : public RendererGI {
public:
	/* VOXEL GI API */

	virtual RID voxel_gi_allocate() override { return RID(); }
	virtual void voxel_gi_free([[maybe_unused]] RID p_rid) override {}
	virtual void voxel_gi_initialize([[maybe_unused]] RID p_rid) override {}
	virtual void voxel_gi_allocate_data([[maybe_unused]] RID p_voxel_gi, [[maybe_unused]] const Transform3D &p_to_cell_xform, [[maybe_unused]] const AABB &p_aabb, [[maybe_unused]] const Vector3i &p_octree_size, [[maybe_unused]] const Vector<uint8_t> &p_octree_cells, [[maybe_unused]] const Vector<uint8_t> &p_data_cells, [[maybe_unused]] const Vector<uint8_t> &p_distance_field, [[maybe_unused]] const Vector<int> &p_level_counts) override {}

	virtual AABB voxel_gi_get_bounds([[maybe_unused]] RID p_voxel_gi) const override { return AABB(); }
	virtual Vector3i voxel_gi_get_octree_size([[maybe_unused]] RID p_voxel_gi) const override { return Vector3i(); }
	virtual Vector<uint8_t> voxel_gi_get_octree_cells([[maybe_unused]] RID p_voxel_gi) const override { return Vector<uint8_t>(); }
	virtual Vector<uint8_t> voxel_gi_get_data_cells([[maybe_unused]] RID p_voxel_gi) const override { return Vector<uint8_t>(); }
	virtual Vector<uint8_t> voxel_gi_get_distance_field([[maybe_unused]] RID p_voxel_gi) const override { return Vector<uint8_t>(); }

	virtual Vector<int> voxel_gi_get_level_counts([[maybe_unused]] RID p_voxel_gi) const override { return Vector<int>(); }
	virtual Transform3D voxel_gi_get_to_cell_xform([[maybe_unused]] RID p_voxel_gi) const override { return Transform3D(); }

	virtual void voxel_gi_set_dynamic_range([[maybe_unused]] RID p_voxel_gi, [[maybe_unused]] float p_range) override {}
	virtual float voxel_gi_get_dynamic_range([[maybe_unused]] RID p_voxel_gi) const override { return 0; }

	virtual void voxel_gi_set_propagation([[maybe_unused]] RID p_voxel_gi, [[maybe_unused]] float p_range) override {}
	virtual float voxel_gi_get_propagation([[maybe_unused]] RID p_voxel_gi) const override { return 0; }

	virtual void voxel_gi_set_energy([[maybe_unused]] RID p_voxel_gi, [[maybe_unused]] float p_range) override {}
	virtual float voxel_gi_get_energy([[maybe_unused]] RID p_voxel_gi) const override { return 0.0; }

	virtual void voxel_gi_set_baked_exposure_normalization([[maybe_unused]] RID p_voxel_gi, [[maybe_unused]] float p_baked_exposure) override {}
	virtual float voxel_gi_get_baked_exposure_normalization([[maybe_unused]] RID p_voxel_gi) const override { return 1.0; }

	virtual void voxel_gi_set_bias([[maybe_unused]] RID p_voxel_gi, [[maybe_unused]] float p_range) override {}
	virtual float voxel_gi_get_bias([[maybe_unused]] RID p_voxel_gi) const override { return 0.0; }

	virtual void voxel_gi_set_normal_bias([[maybe_unused]] RID p_voxel_gi, [[maybe_unused]] float p_range) override {}
	virtual float voxel_gi_get_normal_bias([[maybe_unused]] RID p_voxel_gi) const override { return 0.0; }

	virtual void voxel_gi_set_interior([[maybe_unused]] RID p_voxel_gi, [[maybe_unused]] bool p_enable) override {}
	virtual bool voxel_gi_is_interior([[maybe_unused]] RID p_voxel_gi) const override { return false; }

	virtual void voxel_gi_set_use_two_bounces([[maybe_unused]] RID p_voxel_gi, [[maybe_unused]] bool p_enable) override {}
	virtual bool voxel_gi_is_using_two_bounces([[maybe_unused]] RID p_voxel_gi) const override { return false; }

	virtual uint32_t voxel_gi_get_version([[maybe_unused]] RID p_voxel_gi) const override { return 0; }

	virtual void sdfgi_reset() override {}
};

} // namespace RendererDummy
