/**************************************************************************/
/*  navigation_server_2d_dummy.h                                          */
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

#include "core/variant/typed_array.h"
#include "servers/navigation_2d/navigation_server_2d.h"

class NavigationServer2DDummy : public NavigationServer2D {
	GDCLASS(NavigationServer2DDummy, NavigationServer2D);

public:
	TypedArray<RID> get_maps() const override { return TypedArray<RID>(); }

	RID map_create() override { return RID(); }
	void map_set_active([[maybe_unused]] RID p_map, [[maybe_unused]] bool p_active) override {}
	bool map_is_active([[maybe_unused]] RID p_map) const override { return false; }
	void map_set_cell_size([[maybe_unused]] RID p_map, [[maybe_unused]] real_t p_cell_size) override {}
	real_t map_get_cell_size([[maybe_unused]] RID p_map) const override { return 0; }
	void map_set_merge_rasterizer_cell_scale([[maybe_unused]] RID p_map, [[maybe_unused]] float p_value) override {}
	float map_get_merge_rasterizer_cell_scale([[maybe_unused]] RID p_map) const override { return 1.0; }
	void map_set_use_edge_connections([[maybe_unused]] RID p_map, [[maybe_unused]] bool p_enabled) override {}
	bool map_get_use_edge_connections([[maybe_unused]] RID p_map) const override { return false; }
	void map_set_edge_connection_margin([[maybe_unused]] RID p_map, [[maybe_unused]] real_t p_connection_margin) override {}
	real_t map_get_edge_connection_margin([[maybe_unused]] RID p_map) const override { return 0; }
	void map_set_link_connection_radius([[maybe_unused]] RID p_map, [[maybe_unused]] real_t p_connection_radius) override {}
	real_t map_get_link_connection_radius([[maybe_unused]] RID p_map) const override { return 0; }
	Vector<Vector2> map_get_path([[maybe_unused]] RID p_map, [[maybe_unused]] Vector2 p_origin, [[maybe_unused]] Vector2 p_destination, [[maybe_unused]] bool p_optimize, [[maybe_unused]] uint32_t p_navigation_layers = 1) override { return Vector<Vector2>(); }
	Vector2 map_get_closest_point([[maybe_unused]] RID p_map, [[maybe_unused]] const Vector2 &p_point) const override { return Vector2(); }
	RID map_get_closest_point_owner([[maybe_unused]] RID p_map, [[maybe_unused]] const Vector2 &p_point) const override { return RID(); }
	TypedArray<RID> map_get_links([[maybe_unused]] RID p_map) const override { return TypedArray<RID>(); }
	TypedArray<RID> map_get_regions([[maybe_unused]] RID p_map) const override { return TypedArray<RID>(); }
	TypedArray<RID> map_get_agents([[maybe_unused]] RID p_map) const override { return TypedArray<RID>(); }
	TypedArray<RID> map_get_obstacles([[maybe_unused]] RID p_map) const override { return TypedArray<RID>(); }
	void map_force_update([[maybe_unused]] RID p_map) override {}
	Vector2 map_get_random_point([[maybe_unused]] RID p_map, [[maybe_unused]] uint32_t p_naviation_layers, [[maybe_unused]] bool p_uniformly) const override { return Vector2(); }
	uint32_t map_get_iteration_id([[maybe_unused]] RID p_map) const override { return 0; }
	void map_set_use_async_iterations([[maybe_unused]] RID p_map, [[maybe_unused]] bool p_enabled) override {}
	bool map_get_use_async_iterations([[maybe_unused]] RID p_map) const override { return false; }

	RID region_create() override { return RID(); }
	uint32_t region_get_iteration_id([[maybe_unused]] RID p_region) const override { return 0; }
	void region_set_use_async_iterations([[maybe_unused]] RID p_region, [[maybe_unused]] bool p_enabled) override {}
	bool region_get_use_async_iterations([[maybe_unused]] RID p_region) const override { return false; }
	void region_set_enabled([[maybe_unused]] RID p_region, [[maybe_unused]] bool p_enabled) override {}
	bool region_get_enabled([[maybe_unused]] RID p_region) const override { return false; }
	void region_set_use_edge_connections([[maybe_unused]] RID p_region, [[maybe_unused]] bool p_enabled) override {}
	bool region_get_use_edge_connections([[maybe_unused]] RID p_region) const override { return false; }
	void region_set_enter_cost([[maybe_unused]] RID p_region, [[maybe_unused]] real_t p_enter_cost) override {}
	real_t region_get_enter_cost([[maybe_unused]] RID p_region) const override { return 0; }
	void region_set_travel_cost([[maybe_unused]] RID p_region, [[maybe_unused]] real_t p_travel_cost) override {}
	real_t region_get_travel_cost([[maybe_unused]] RID p_region) const override { return 0; }
	void region_set_owner_id([[maybe_unused]] RID p_region, [[maybe_unused]] ObjectID p_owner_id) override {}
	ObjectID region_get_owner_id([[maybe_unused]] RID p_region) const override { return ObjectID(); }
	bool region_owns_point([[maybe_unused]] RID p_region, [[maybe_unused]] const Vector2 &p_point) const override { return false; }
	void region_set_map([[maybe_unused]] RID p_region, [[maybe_unused]] RID p_map) override {}
	RID region_get_map([[maybe_unused]] RID p_region) const override { return RID(); }
	void region_set_navigation_layers([[maybe_unused]] RID p_region, [[maybe_unused]] uint32_t p_navigation_layers) override {}
	uint32_t region_get_navigation_layers([[maybe_unused]] RID p_region) const override { return 0; }
	void region_set_transform([[maybe_unused]] RID p_region, [[maybe_unused]] Transform2D p_transform) override {}
	Transform2D region_get_transform([[maybe_unused]] RID p_region) const override { return Transform2D(); }
	void region_set_navigation_polygon([[maybe_unused]] RID p_region, [[maybe_unused]] Ref<NavigationPolygon> p_navigation_polygon) override {}
	int region_get_connections_count([[maybe_unused]] RID p_region) const override { return 0; }
	Vector2 region_get_connection_pathway_start([[maybe_unused]] RID p_region, [[maybe_unused]] int p_connection_id) const override { return Vector2(); }
	Vector2 region_get_connection_pathway_end([[maybe_unused]] RID p_region, [[maybe_unused]] int p_connection_id) const override { return Vector2(); }
	Vector2 region_get_closest_point([[maybe_unused]] RID p_region, [[maybe_unused]] const Vector2 &p_point) const override { return Vector2(); }
	Vector2 region_get_random_point([[maybe_unused]] RID p_region, [[maybe_unused]] uint32_t p_navigation_layers, [[maybe_unused]] bool p_uniformly) const override { return Vector2(); }
	Rect2 region_get_bounds([[maybe_unused]] RID p_region) const override { return Rect2(); }

	RID link_create() override { return RID(); }
	uint32_t link_get_iteration_id([[maybe_unused]] RID p_link) const override { return 0; }
	void link_set_map([[maybe_unused]] RID p_link, [[maybe_unused]] RID p_map) override {}
	RID link_get_map([[maybe_unused]] RID p_link) const override { return RID(); }
	void link_set_enabled([[maybe_unused]] RID p_link, [[maybe_unused]] bool p_enabled) override {}
	bool link_get_enabled([[maybe_unused]] RID p_link) const override { return false; }
	void link_set_bidirectional([[maybe_unused]] RID p_link, [[maybe_unused]] bool p_bidirectional) override {}
	bool link_is_bidirectional([[maybe_unused]] RID p_link) const override { return false; }
	void link_set_navigation_layers([[maybe_unused]] RID p_link, [[maybe_unused]] uint32_t p_navigation_layers) override {}
	uint32_t link_get_navigation_layers([[maybe_unused]] RID p_link) const override { return 0; }
	void link_set_start_position([[maybe_unused]] RID p_link, [[maybe_unused]] Vector2 p_position) override {}
	Vector2 link_get_start_position([[maybe_unused]] RID p_link) const override { return Vector2(); }
	void link_set_end_position([[maybe_unused]] RID p_link, [[maybe_unused]] Vector2 p_position) override {}
	Vector2 link_get_end_position([[maybe_unused]] RID p_link) const override { return Vector2(); }
	void link_set_enter_cost([[maybe_unused]] RID p_link, [[maybe_unused]] real_t p_enter_cost) override {}
	real_t link_get_enter_cost([[maybe_unused]] RID p_link) const override { return 0; }
	void link_set_travel_cost([[maybe_unused]] RID p_link, [[maybe_unused]] real_t p_travel_cost) override {}
	real_t link_get_travel_cost([[maybe_unused]] RID p_link) const override { return 0; }
	void link_set_owner_id([[maybe_unused]] RID p_link, [[maybe_unused]] ObjectID p_owner_id) override {}
	ObjectID link_get_owner_id([[maybe_unused]] RID p_link) const override { return ObjectID(); }

	RID agent_create() override { return RID(); }
	void agent_set_map([[maybe_unused]] RID p_agent, [[maybe_unused]] RID p_map) override {}
	RID agent_get_map([[maybe_unused]] RID p_agent) const override { return RID(); }
	void agent_set_paused([[maybe_unused]] RID p_agent, [[maybe_unused]] bool p_paused) override {}
	bool agent_get_paused([[maybe_unused]] RID p_agent) const override { return false; }
	void agent_set_avoidance_enabled([[maybe_unused]] RID p_agent, [[maybe_unused]] bool p_enabled) override {}
	bool agent_get_avoidance_enabled([[maybe_unused]] RID p_agent) const override { return false; }
	void agent_set_neighbor_distance([[maybe_unused]] RID p_agent, [[maybe_unused]] real_t p_distance) override {}
	real_t agent_get_neighbor_distance([[maybe_unused]] RID p_agent) const override { return 0; }
	void agent_set_max_neighbors([[maybe_unused]] RID p_agent, [[maybe_unused]] int p_count) override {}
	int agent_get_max_neighbors([[maybe_unused]] RID p_agent) const override { return 0; }
	void agent_set_time_horizon_agents([[maybe_unused]] RID p_agent, [[maybe_unused]] real_t p_time_horizon) override {}
	real_t agent_get_time_horizon_agents([[maybe_unused]] RID p_agent) const override { return 0; }
	void agent_set_time_horizon_obstacles([[maybe_unused]] RID p_agent, [[maybe_unused]] real_t p_time_horizon) override {}
	real_t agent_get_time_horizon_obstacles([[maybe_unused]] RID p_agent) const override { return 0; }
	void agent_set_radius([[maybe_unused]] RID p_agent, [[maybe_unused]] real_t p_radius) override {}
	real_t agent_get_radius([[maybe_unused]] RID p_agent) const override { return 0; }
	void agent_set_max_speed([[maybe_unused]] RID p_agent, [[maybe_unused]] real_t p_max_speed) override {}
	real_t agent_get_max_speed([[maybe_unused]] RID p_agent) const override { return 0; }
	void agent_set_velocity_forced([[maybe_unused]] RID p_agent, [[maybe_unused]] Vector2 p_velocity) override {}
	void agent_set_velocity([[maybe_unused]] RID p_agent, [[maybe_unused]] Vector2 p_velocity) override {}
	Vector2 agent_get_velocity([[maybe_unused]] RID p_agent) const override { return Vector2(); }
	void agent_set_position([[maybe_unused]] RID p_agent, [[maybe_unused]] Vector2 p_position) override {}
	Vector2 agent_get_position([[maybe_unused]] RID p_agent) const override { return Vector2(); }
	bool agent_is_map_changed([[maybe_unused]] RID p_agent) const override { return false; }
	void agent_set_avoidance_callback([[maybe_unused]] RID p_agent, [[maybe_unused]] Callable p_callback) override {}
	bool agent_has_avoidance_callback([[maybe_unused]] RID p_agent) const override { return false; }
	void agent_set_avoidance_layers([[maybe_unused]] RID p_agent, [[maybe_unused]] uint32_t p_layers) override {}
	uint32_t agent_get_avoidance_layers([[maybe_unused]] RID p_agent) const override { return 0; }
	void agent_set_avoidance_mask([[maybe_unused]] RID p_agent, [[maybe_unused]] uint32_t p_mask) override {}
	uint32_t agent_get_avoidance_mask([[maybe_unused]] RID p_agent) const override { return 0; }
	void agent_set_avoidance_priority([[maybe_unused]] RID p_agent, [[maybe_unused]] real_t p_priority) override {}
	real_t agent_get_avoidance_priority([[maybe_unused]] RID p_agent) const override { return 0; }

	RID obstacle_create() override { return RID(); }
	void obstacle_set_avoidance_enabled([[maybe_unused]] RID p_obstacle, [[maybe_unused]] bool p_enabled) override {}
	bool obstacle_get_avoidance_enabled([[maybe_unused]] RID p_obstacle) const override { return false; }
	void obstacle_set_map([[maybe_unused]] RID p_obstacle, [[maybe_unused]] RID p_map) override {}
	RID obstacle_get_map([[maybe_unused]] RID p_obstacle) const override { return RID(); }
	void obstacle_set_paused([[maybe_unused]] RID p_obstacle, [[maybe_unused]] bool p_paused) override {}
	bool obstacle_get_paused([[maybe_unused]] RID p_obstacle) const override { return false; }
	void obstacle_set_radius([[maybe_unused]] RID p_obstacle, [[maybe_unused]] real_t p_radius) override {}
	real_t obstacle_get_radius([[maybe_unused]] RID p_agent) const override { return 0; }
	void obstacle_set_velocity([[maybe_unused]] RID p_obstacle, [[maybe_unused]] Vector2 p_velocity) override {}
	Vector2 obstacle_get_velocity([[maybe_unused]] RID p_agent) const override { return Vector2(); }
	void obstacle_set_position([[maybe_unused]] RID p_obstacle, [[maybe_unused]] Vector2 p_position) override {}
	Vector2 obstacle_get_position([[maybe_unused]] RID p_agent) const override { return Vector2(); }
	void obstacle_set_vertices([[maybe_unused]] RID p_obstacle, [[maybe_unused]] const Vector<Vector2> &p_vertices) override {}
	Vector<Vector2> obstacle_get_vertices([[maybe_unused]] RID p_agent) const override { return Vector<Vector2>(); }
	void obstacle_set_avoidance_layers([[maybe_unused]] RID p_obstacle, [[maybe_unused]] uint32_t p_layers) override {}
	uint32_t obstacle_get_avoidance_layers([[maybe_unused]] RID p_agent) const override { return 0; }

	void query_path([[maybe_unused]] const Ref<NavigationPathQueryParameters2D> &p_query_parameters, [[maybe_unused]] Ref<NavigationPathQueryResult2D> p_query_result, [[maybe_unused]] const Callable &p_callback = Callable()) override {}

	void set_active([[maybe_unused]] bool p_active) override {}
	void process([[maybe_unused]] double p_delta_time) override {}
	void physics_process([[maybe_unused]] double p_delta_time) override {}
	void init() override {}
	void sync() override {}
	void finish() override {}

	int get_process_info([[maybe_unused]] ProcessInfo p_info) const override { return 0; }

	void free_rid([[maybe_unused]] RID p_object) override {}

	void parse_source_geometry_data([[maybe_unused]] const Ref<NavigationPolygon> &p_navigation_mesh, [[maybe_unused]] const Ref<NavigationMeshSourceGeometryData2D> &p_source_geometry_data, [[maybe_unused]] Node *p_root_node, [[maybe_unused]] const Callable &p_callback = Callable()) override {}
	void bake_from_source_geometry_data([[maybe_unused]] const Ref<NavigationPolygon> &p_navigation_mesh, [[maybe_unused]] const Ref<NavigationMeshSourceGeometryData2D> &p_source_geometry_data, [[maybe_unused]] const Callable &p_callback = Callable()) override {}
	void bake_from_source_geometry_data_async([[maybe_unused]] const Ref<NavigationPolygon> &p_navigation_mesh, [[maybe_unused]] const Ref<NavigationMeshSourceGeometryData2D> &p_source_geometry_data, [[maybe_unused]] const Callable &p_callback = Callable()) override {}
	bool is_baking_navigation_polygon([[maybe_unused]] Ref<NavigationPolygon> p_navigation_polygon) const override { return false; }

	RID source_geometry_parser_create() override { return RID(); }
	void source_geometry_parser_set_callback([[maybe_unused]] RID p_parser, [[maybe_unused]] const Callable &p_callback) override {}

	Vector<Vector2> simplify_path([[maybe_unused]] const Vector<Vector2> &p_path, [[maybe_unused]] real_t p_epsilon) override { return Vector<Vector2>(); }

	void set_debug_enabled([[maybe_unused]] bool p_enabled) {}
	bool get_debug_enabled() const { return false; }
};
