/**************************************************************************/
/*  test_dds.h                                                            */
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

#include "../dds_enums.h"
#include "../image_saver_dds.h"

#include "core/config/project_settings.h"
#include "core/io/dir_access.h"
#include "core/io/file_access.h"
#include "core/io/image.h"
#include "core/io/marshalls.h"
#include "tests/test_macros.h"
#include "tests/test_utils.h"

namespace TestDDS {
bool init(const String &p_test, const String &p_copy_target = String()) {
	Error err;
	// Setup project settings with `res://` set to a temporary path.
	String project_folder = TestUtils::get_temp_path(p_test.get_file().get_basename());
	// The folder must exist, or setup() searches upwards from the working directory and can load another project.
	DirAccess::make_dir_recursive_absolute(project_folder);
	TestProjectSettingsInternalsAccessor::resource_path() = project_folder;
	ProjectSettings *ps = ProjectSettings::get_singleton();
	err = ps->setup(project_folder, String(), true);

	// Create the imported files folder as the editor import process expects it to exist.
	Ref<DirAccess> da = DirAccess::create(DirAccess::ACCESS_RESOURCES);
	da->make_dir_recursive(ps->globalize_path(ps->get_imported_files_path()));

	if (p_copy_target.is_empty()) {
		return true;
	}

	// Copy all the necessary test data files to the res:// directory.
	String test_data = TestUtils::get_data_path(p_test);
	da = DirAccess::open(test_data);
	REQUIRE_OR_RETURN_VALUE(da.is_valid(), vformat("Unable to open folder %s.", test_data), false);
	da->list_dir_begin();
	for (String item = da->get_next(); !item.is_empty(); item = da->get_next()) {
		if (!FileAccess::exists(test_data.path_join(item))) {
			continue;
		}
		Ref<FileAccess> output = FileAccess::open(p_copy_target.path_join(item), FileAccess::WRITE, &err);
		REQUIRE_OR_RETURN_VALUE(err == OK, vformat("Unable to open output file %s.", p_copy_target.path_join(item)), false);
		output->store_buffer(FileAccess::get_file_as_bytes(test_data.path_join(item)));
		output->close();
	}
	da->list_dir_end();
	return true;
}

TEST_CASE("[SceneTree][DDSSaver] Save DDS - Save valid image with mipmap") {
	TestProjectStateGuard project_state_guard;
	REQUIRE_OR_RETURN(init("save_dds_valid_image_with_mipmap"), "The test project was set up.");
	Ref<Image> image = Image::create_empty(4, 4, false, Image::FORMAT_RGBA8);
	image->fill(Color(1, 0, 0)); // Fill with red color
	image->generate_mipmaps();
	REQUIRE_OR_RETURN(image->compress_from_channels(Image::COMPRESS_S3TC, Image::USED_CHANNELS_RGBA) == OK, "The image could not be compressed to S3TC.");
	REQUIRE_OR_RETURN(image->get_format() == Image::FORMAT_DXT5 && image->has_mipmaps(), vformat("S3TC compression gave %s, mipmaps %s, not DXT5 with mipmaps.", Image::get_format_name(image->get_format()), image->has_mipmaps() ? "kept" : "lost"));
	Error err = save_dds("res://valid_image_with_mipmap.dds", image);
	REQUIRE_OR_RETURN(err == OK, vformat("Saving the DDS failed with error %d.", err));

	Ref<Image> loaded_image;
	loaded_image.instantiate();
	Vector<uint8_t> buffer = FileAccess::get_file_as_bytes("res://valid_image_with_mipmap.dds", &err);
	REQUIRE_OR_RETURN(err == OK, vformat("Reading the saved DDS failed with error %d.", err));
	// A compressed file gives the top level's linear size in the header flags (byte 8), never a row pitch.
	REQUIRE_OR_RETURN(buffer.size() > 12, vformat("The saved DDS has %d bytes, too few for a header.", buffer.size()));
	CHECK((decode_uint32(buffer.ptr() + 8) & DDSD_LINEARSIZE) != 0);
	CHECK((decode_uint32(buffer.ptr() + 8) & DDSD_PITCH) == 0);
	err = loaded_image->load_dds_from_buffer(buffer);
	REQUIRE_OR_RETURN(err == OK, vformat("Loading the saved DDS failed with error %d.", err));
	Dictionary metrics = image->compute_image_metrics(loaded_image, false);
	REQUIRE_OR_RETURN(metrics.size() > 0, "The image metrics are empty.");
	REQUIRE_OR_RETURN(metrics.has("root_mean_squared"), "The image metrics have no 'root_mean_squared'.");
	float rms = metrics["root_mean_squared"];
	CHECK(rms == 0.0f);
}

TEST_CASE("[SceneTree][DDSSaver] Save DDS - Save valid image with BPTC and S3TC compression") {
	TestProjectStateGuard project_state_guard;
	REQUIRE_OR_RETURN(init("save_dds_valid_image_bptc_s3tc"), "The test project was set up.");
	Ref<Image> image_bptc = Image::create_empty(4, 4, false, Image::FORMAT_RGBA8);
	image_bptc->fill(Color(0, 0, 1)); // Fill with blue color
	REQUIRE_OR_RETURN(image_bptc->compress_from_channels(Image::COMPRESS_BPTC, Image::USED_CHANNELS_RGBA) == OK, "The image could not be compressed to BPTC.");
	REQUIRE_OR_RETURN(image_bptc->get_format() == Image::FORMAT_BPTC_RGBA, vformat("BPTC compression gave %s, not BPTC_RGBA.", Image::get_format_name(image_bptc->get_format())));
	Error err_bptc = image_bptc->save_dds("res://valid_image_bptc.dds");
	REQUIRE_OR_RETURN(err_bptc == OK, vformat("Saving the BPTC DDS failed with error %d.", err_bptc));

	Ref<Image> image_s3tc = Image::create_empty(4, 4, false, Image::FORMAT_RGBA8);
	image_s3tc->fill(Color(1, 1, 1)); // Fill with white color
	REQUIRE_OR_RETURN(image_s3tc->compress_from_channels(Image::COMPRESS_S3TC, Image::USED_CHANNELS_RGBA) == OK, "The image could not be compressed to S3TC.");
	REQUIRE_OR_RETURN(image_s3tc->get_format() == Image::FORMAT_DXT5, vformat("S3TC compression gave %s, not DXT5.", Image::get_format_name(image_s3tc->get_format())));
	Error err_s3tc = image_s3tc->save_dds("res://valid_image_s3tc_combined.dds");
	REQUIRE_OR_RETURN(err_s3tc == OK, vformat("Saving the S3TC DDS failed with error %d.", err_s3tc));

	// Validate BPTC image
	Ref<Image> loaded_image_bptc;
	loaded_image_bptc.instantiate();
	Vector<uint8_t> buffer_bptc = FileAccess::get_file_as_bytes("res://valid_image_bptc.dds", &err_bptc);
	REQUIRE_OR_RETURN(err_bptc == OK, vformat("Reading the saved BPTC DDS failed with error %d.", err_bptc));
	err_bptc = loaded_image_bptc->load_dds_from_buffer(buffer_bptc);
	REQUIRE_OR_RETURN(err_bptc == OK, vformat("Loading the saved BPTC DDS failed with error %d.", err_bptc));
	Dictionary metrics_bptc = image_bptc->compute_image_metrics(loaded_image_bptc, false);
	REQUIRE_OR_RETURN(metrics_bptc.size() > 0, "The image metrics are empty.");
	REQUIRE_OR_RETURN(metrics_bptc.has("root_mean_squared"), "The image metrics have no 'root_mean_squared' for BPTC.");
	float rms_bptc = metrics_bptc["root_mean_squared"];
	CHECK(rms_bptc == 0.0f);

	// Validate S3TC image
	Ref<Image> loaded_image_s3tc;
	loaded_image_s3tc.instantiate();
	Vector<uint8_t> buffer_s3tc = FileAccess::get_file_as_bytes("res://valid_image_s3tc_combined.dds", &err_s3tc);
	REQUIRE_OR_RETURN(err_s3tc == OK, vformat("Reading the saved S3TC DDS failed with error %d.", err_s3tc));
	err_s3tc = loaded_image_s3tc->load_dds_from_buffer(buffer_s3tc);
	REQUIRE_OR_RETURN(err_s3tc == OK, vformat("Loading the saved S3TC DDS failed with error %d.", err_s3tc));
	Dictionary metrics_s3tc = image_s3tc->compute_image_metrics(loaded_image_s3tc, false);
	REQUIRE_OR_RETURN(metrics_s3tc.size() > 0, "The image metrics are empty.");
	REQUIRE_OR_RETURN(metrics_s3tc.has("root_mean_squared"), "The image metrics have no 'root_mean_squared' for S3TC.");
	float rms_s3tc = metrics_s3tc["root_mean_squared"];
	CHECK(rms_s3tc == 0.0f);
}

TEST_CASE("[SceneTree][DDSSaver] Save DDS - Save valid uncompressed image") {
	TestProjectStateGuard project_state_guard;
	REQUIRE_OR_RETURN(init("save_dds_valid_uncompressed"), "The test project was set up.");
	Ref<Image> image = Image::create_empty(4, 4, false, Image::FORMAT_RGBA8);
	image->fill(Color(0, 0, 1)); // Fill with blue color
	Error err = image->save_dds("res://valid_image_uncompressed.dds");
	CHECK(err == OK);
	Vector<uint8_t> buffer = FileAccess::get_file_as_bytes("res://valid_image_uncompressed.dds", &err);
	CHECK(err == OK);
	Ref<Image> loaded_image;
	loaded_image.instantiate();
	err = loaded_image->load_dds_from_buffer(buffer);
	CHECK(err == OK);
	Dictionary metrics = image->compute_image_metrics(loaded_image, false);
	CHECK(metrics.size() > 0);
	CHECK_MESSAGE(metrics.has("root_mean_squared"), "Metrics dictionary contains 'root_mean_squared' for uncompressed.");
	float rms = metrics["root_mean_squared"];
	CHECK(rms == 0.0f);
}

TEST_CASE("[DDSSaver] Save DDS - The header's caps1 is DDSCAPS_TEXTURE, with COMPLEX and MIPMAP for mipmaps") {
	// caps1 follows the pixel format: the 4-byte magic, 72 bytes of header up to it and the 32-byte pixel format put it
	// at byte 108. https://learn.microsoft.com/en-us/windows/win32/direct3ddds/dds-header
	const int caps1_offset = 108;

	Ref<Image> image = Image::create_empty(4, 4, false, Image::FORMAT_RGBA8);
	image->fill(Color(0, 1, 0));
	Vector<uint8_t> buffer = save_dds_buffer(image);
	REQUIRE_OR_RETURN(buffer.size() > caps1_offset + 4, vformat("The DDS buffer has %d bytes, too few for a header.", buffer.size()));
	CHECK(decode_uint32(buffer.ptr() + caps1_offset) == uint32_t(DDSC_TEXTURE));
	// The header flags follow the magic and the header size, at byte 8. An uncompressed file gives a row pitch,
	// never a linear size.
	const uint32_t flags = decode_uint32(buffer.ptr() + 8);
	CHECK((flags & DDSD_PITCH) != 0);
	CHECK((flags & DDSD_LINEARSIZE) == 0);

	image->generate_mipmaps();
	REQUIRE_OR_RETURN(image->has_mipmaps(), "The image has no mipmaps.");
	buffer = save_dds_buffer(image);
	REQUIRE_OR_RETURN(buffer.size() > caps1_offset + 4, vformat("The DDS buffer has %d bytes, too few for a header.", buffer.size()));
	CHECK(decode_uint32(buffer.ptr() + caps1_offset) == uint32_t(DDSC_TEXTURE | DDSC_COMPLEX | DDSC_MIPMAP));

	// The file still loads, with its mipmaps.
	Ref<Image> loaded;
	loaded.instantiate();
	REQUIRE_OR_RETURN(loaded->load_dds_from_buffer(buffer) == OK, "The saved DDS did not load.");
	CHECK(loaded->has_mipmaps());
	CHECK(loaded->get_data() == image->get_data());
}
} //namespace TestDDS
