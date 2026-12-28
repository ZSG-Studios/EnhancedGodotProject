/**************************************************************************/
/*  test_lightmap_gi.cpp                                                  */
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

#include "tests/test_macros.h"

TEST_FORCE_LINK(test_lightmap_gi)

#ifndef _3D_DISABLED

#include "core/io/dir_access.h"
#include "core/io/file_access.h"
#include "core/io/resource_loader.h"
#include "core/io/resource_saver.h"
#include "core/variant/variant_parser.h"
#include "scene/3d/lightmap_gi.h"
#include "tests/test_utils.h"

namespace TestLightmapGI {

TEST_CASE("[LightmapGI] Probe data survives a headless text-to-binary round trip") {
	const PackedVector3Array points = { Vector3(), Vector3(1, 0, 0), Vector3(0, 2, 0), Vector3(0, 0, 3) };
	PackedColorArray sh;
	for (int i = 0; i < points.size() * 9; i++) {
		sh.push_back(Color(i / 64.0f, (i + 1) / 64.0f, (i + 2) / 64.0f, 1.0f));
	}
	const PackedInt32Array tetrahedra = { 0, 1, 2, 3 };
	const PackedInt32Array bsp = { 0x3f800000, 0, 0, 0, -1, -1 };
	const AABB bounds(Vector3(-1, -2, -3), Vector3(4, 5, 6));
	const float exposure = 1.25f;
	const uint32_t probe_hash = 0x10203040;

	Dictionary authored;
	authored["bounds"] = bounds;
	authored["points"] = points;
	authored["sh"] = sh;
	authored["tetrahedra"] = tetrahedra;
	authored["bsp"] = bsp;
	authored["interior"] = true;
	authored["baked_exposure"] = exposure;
	authored["lightprobe_hash"] = probe_hash;

	const String text_path = TestUtils::get_temp_path("lightmap_gi_probe_roundtrip.tres");
	TestScopeExit remove_text_file([text_path] {
		if (FileAccess::exists(text_path)) {
			DirAccess::remove_file_or_error(text_path);
		}
	});
	const String binary_path = TestUtils::get_temp_path("lightmap_gi_probe_roundtrip.res");
	TestScopeExit remove_binary_file([binary_path] {
		if (FileAccess::exists(binary_path)) {
			DirAccess::remove_file_or_error(binary_path);
		}
	});
	const String cleared_path = TestUtils::get_temp_path("lightmap_gi_probe_cleared.res");
	TestScopeExit remove_cleared_file([cleared_path] {
		if (FileAccess::exists(cleared_path)) {
			DirAccess::remove_file_or_error(cleared_path);
		}
	});
	String serialized;
	REQUIRE_OR_RETURN(VariantWriter::write_to_string(authored, serialized) == OK, "Needed by the rest of the test.");
	{
		Ref<FileAccess> file = FileAccess::open(text_path, FileAccess::WRITE);
		REQUIRE_OR_RETURN(file.is_valid(), "Needed by the rest of the test.");
		REQUIRE_OR_RETURN(file->store_string("[gd_resource type=\"LightmapGIData\" format=3]\n\n[resource]\nprobe_data = " + serialized + "\n"), "Needed by the rest of the test.");
	}

	auto check_capture = [&](const Ref<LightmapGIData> &p_data) {
		// Vector equality also checks the exact length and element order.
		CHECK(p_data->get_capture_points() == points);
		CHECK(p_data->get_capture_sh() == sh);
		CHECK(p_data->get_capture_tetrahedra() == tetrahedra);
		CHECK(p_data->get_capture_bsp_tree() == bsp);
		CHECK(p_data->get_capture_bounds() == bounds);
		CHECK(p_data->is_interior());
		CHECK(p_data->get_baked_exposure() == exposure);
		CHECK(p_data->get_lightprobe_hash() == probe_hash);
	};
	auto check_empty = [](const Ref<LightmapGIData> &p_data) {
		CHECK(p_data->get_capture_points().is_empty());
		CHECK(p_data->get_capture_sh().is_empty());
		CHECK(p_data->get_capture_tetrahedra().is_empty());
		CHECK(p_data->get_capture_bsp_tree().is_empty());
		CHECK(p_data->get_capture_bounds() == AABB());
		CHECK_FALSE(p_data->is_interior());
		CHECK(p_data->get_baked_exposure() == 1.0f);
		CHECK(p_data->get_lightprobe_hash() == 0);
	};

	Ref<LightmapGIData> empty;
	empty.instantiate();
	check_empty(empty);

	const Ref<LightmapGIData> from_text = ResourceLoader::load(text_path, "LightmapGIData", ResourceFormatLoader::CACHE_MODE_IGNORE);
	REQUIRE_OR_RETURN(from_text.is_valid(), "Needed by the rest of the test.");
	check_capture(from_text);
	REQUIRE_OR_RETURN(ResourceSaver::save(from_text, binary_path) == OK, "Needed by the rest of the test.");
	const Ref<LightmapGIData> from_binary = ResourceLoader::load(binary_path, "LightmapGIData", ResourceFormatLoader::CACHE_MODE_IGNORE);
	REQUIRE_OR_RETURN(from_binary.is_valid(), "Needed by the rest of the test.");
	check_capture(from_binary);

	// Empty points clear the entire capture, including any previously supplied companion arrays.
	from_binary->set_capture_data(AABB(), false, PackedVector3Array(), sh, tetrahedra, bsp, 1.0f, 0);
	check_empty(from_binary);
	REQUIRE_OR_RETURN(ResourceSaver::save(from_binary, cleared_path) == OK, "Needed by the rest of the test.");
	const Ref<LightmapGIData> cleared = ResourceLoader::load(cleared_path, "LightmapGIData", ResourceFormatLoader::CACHE_MODE_IGNORE);
	REQUIRE_OR_RETURN(cleared.is_valid(), "Needed by the rest of the test.");
	check_empty(cleared);

	// Loading an independent resource still returns the original capture.
	const Ref<LightmapGIData> reloaded = ResourceLoader::load(binary_path, "LightmapGIData", ResourceFormatLoader::CACHE_MODE_IGNORE);
	REQUIRE_OR_RETURN(reloaded.is_valid(), "Needed by the rest of the test.");
	check_capture(reloaded);
}

} // namespace TestLightmapGI

#endif // _3D_DISABLED
