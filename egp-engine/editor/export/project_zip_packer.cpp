/**************************************************************************/
/*  project_zip_packer.cpp                                                */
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

#include "project_zip_packer.h"

#include "core/config/project_settings.h"
#include "core/io/dir_access.h"
#include "core/io/file_access.h"
#include "core/io/zip_io.h"
#include "core/os/os.h"
#include "core/os/time.h"
#include "core/string/ustring.h"

String ProjectZIPPacker::get_project_zip_safe_name() {
	// Name the downloaded ZIP file to contain the project name and download date for easier organization.
	// Replace characters not allowed (or risky) in Windows file names with safe characters.
	// In the project name, all invalid characters become an empty string so that a name
	// like "Platformer 2: Godette's Revenge" becomes "platformer_2-_godette-s_revenge".
	const String project_name = GLOBAL_GET("application/config/name");
	const String project_name_safe = project_name.to_lower().validate_filename().replace_chars(" .", '_');
	const String datetime_safe =
			Time::get_singleton()->get_datetime_string_from_system(false, true).replace_char(' ', '_');
	const String output_name = OS::get_singleton()->get_safe_dir_name(vformat("%s_%s.zip", project_name_safe, datetime_safe));
	return output_name;
}

Error ProjectZIPPacker::pack_project_zip(const String &p_path) {
	Ref<FileAccess> io_fa;
	zlib_filefunc64_def io = zipio_create_io(&io_fa);

	String resource_path = ProjectSettings::get_singleton()->get_resource_path();
	const String base_path = resource_path.substr(0, resource_path.rfind_char('/')) + "/";

	zipFile zip = zipOpen2_64(p_path.utf8().get_data(), APPEND_STATUS_CREATE, nullptr, &io);
	ERR_FAIL_NULL_V_MSG(zip, ERR_CANT_CREATE, vformat("Could not create the ZIP archive \"%s\".", p_path));
	return _finish_zip(zip, _zip_recursive(resource_path, base_path, zip), p_path);
}

Error ProjectZIPPacker::pack_zip_absolute_path(const String &p_output_path, const String &p_source_absolute_path) {
	ERR_FAIL_COND_V_MSG(!DirAccess::dir_exists_absolute(p_source_absolute_path), ERR_FILE_NOT_FOUND, vformat("Path %s doesn't exist or is not a directory.", p_source_absolute_path));
	Ref<FileAccess> io_fa;
	zlib_filefunc64_def io = zipio_create_io(&io_fa);

	String base_path = p_source_absolute_path.rstrip("/");
	if (base_path.begins_with("res://")) {
		// This allows to find the parent dir of res:// if needed
		base_path = ProjectSettings::get_singleton()->globalize_path(base_path);
	}
	base_path = base_path.get_base_dir(); // This will force to include the root dir in the zip

	zipFile zip = zipOpen2_64(p_output_path.utf8().get_data(), APPEND_STATUS_CREATE, nullptr, &io);
	ERR_FAIL_NULL_V_MSG(zip, ERR_CANT_CREATE, vformat("Could not create the ZIP archive \"%s\".", p_output_path));

	return _finish_zip(zip, _zip_recursive(p_source_absolute_path, base_path + "/", zip), p_output_path);
}

Error ProjectZIPPacker::_finish_zip(zipFile p_zip, Error p_err, const String &p_path) {
	const int close_err = zipClose(p_zip, nullptr);
	Error err = p_err;
	if (err == OK && close_err != ZIP_OK) {
		ERR_PRINT(vformat("Could not finish the ZIP archive \"%s\" (minizip error %d).", p_path, close_err));
		err = ERR_FILE_CANT_WRITE;
	}
	if (err != OK) {
		// Don't leave an incomplete archive behind.
		DirAccess::remove_file_or_error(p_path);
	}
	return err;
}

Error ProjectZIPPacker::_zip_file(const String &p_path, const String &p_base_path, zipFile p_zip) {
	Ref<FileAccess> f = FileAccess::open(p_path, FileAccess::READ);
	if (f.is_null()) {
		WARN_PRINT("Unable to open file for zipping: " + p_path);
		return OK;
	}
	Vector<uint8_t> data;
	uint64_t len = f->get_length();
	ERR_FAIL_COND_V_MSG(data.resize(len) != OK, ERR_OUT_OF_MEMORY, vformat("Could not allocate %d bytes to zip \"%s\".", len, p_path));
	ERR_FAIL_COND_V_MSG(f->get_buffer(data.ptrw(), len) != len, ERR_FILE_CANT_READ, vformat("Could not read all of \"%s\".", p_path));

	uint64_t time = FileAccess::get_modified_time(p_path);
	if (time == 0) {
		time = static_cast<uint64_t>(Time::get_singleton()->get_unix_time_from_system());
	}
	Dictionary tz = Time::get_singleton()->get_time_zone_from_system();
	time += tz["bias"].operator int() * 60;
	Dictionary dt = Time::get_singleton()->get_datetime_dict_from_unix_time(time);

	zip_fileinfo zipfi;
	zipfi.tmz_date.tm_year = dt["year"];
	zipfi.tmz_date.tm_mon = dt["month"].operator int() - 1; // Note: "tm" month range - 0..11, Godot month range - 1..12, https://www.cplusplus.com/reference/ctime/tm/
	zipfi.tmz_date.tm_mday = dt["day"];
	zipfi.tmz_date.tm_hour = dt["hour"];
	zipfi.tmz_date.tm_min = dt["minute"];
	zipfi.tmz_date.tm_sec = dt["second"];
	zipfi.dosDate = 0;

	// 0100000: regular file type
	// 0000755: permissions rwxr-xr-x
	// 0000644: permissions rw-r--r--
	uint32_t _mode = FileAccess::get_unix_permissions(p_path);
	if (_mode == 0) {
		_mode = 0100644;
	} else {
		_mode |= 0100000;
	}
	zipfi.external_fa = (_mode << 16L) | ((_mode & 0200) ? 0 : 1); // UUUUUUUUUUUUUUUU0000000000ADVSHR: Unix permissions (U) + DOS read-only flag (R).
	zipfi.internal_fa = 0;

	String path = p_path.trim_prefix(p_base_path);
	// Zip64 only when the entry or its worst-case deflated size can reach 4 GiB, so smaller entries keep the
	// plain ZIP format.
	const int zip64 = godot_zip_entry_zip64(len);
	const int open_err = zipOpenNewFileInZip4_64(p_zip,
			path.utf8().get_data(),
			&zipfi,
			nullptr,
			0,
			nullptr,
			0,
			nullptr,
			Z_DEFLATED,
			Z_DEFAULT_COMPRESSION,
			0,
			-MAX_WBITS,
			DEF_MEM_LEVEL,
			Z_DEFAULT_STRATEGY,
			nullptr,
			0,
			0x032D, // "version made by", 0x03 - Unix, 0x2D - ZIP specification version 4.5, required to store Unix file permissions and use 64-bit
			1 << 11, // Bit 11 is the language encoding flag. When set, filename and comment fields must be encoded using UTF-8.
			zip64);
	ERR_FAIL_COND_V_MSG(open_err != ZIP_OK, ERR_FILE_CANT_WRITE, vformat("Could not add \"%s\" to the ZIP archive (minizip error %d).", path, open_err));
	const int write_err = godot_zip_write_in_file(p_zip, data.ptr(), static_cast<uint64_t>(data.size()));
	const int close_err = zipCloseFileInZip(p_zip);
	ERR_FAIL_COND_V_MSG(write_err != ZIP_OK, ERR_FILE_CANT_WRITE, vformat("Could not write \"%s\" to the ZIP archive (minizip error %d).", path, write_err));
	ERR_FAIL_COND_V_MSG(close_err != ZIP_OK, ERR_FILE_CANT_WRITE, vformat("Could not finish \"%s\" in the ZIP archive (minizip error %d).", path, close_err));
	return OK;
}

Error ProjectZIPPacker::_zip_recursive(const String &p_path, const String &p_base_path, zipFile p_zip) {
	Ref<DirAccess> dir = DirAccess::open(p_path);
	if (dir.is_null()) {
		WARN_PRINT("Unable to open directory for zipping: " + p_path);
		return OK;
	}
	dir->list_dir_begin();
	String cur = dir->get_next();
	String project_data_dir_name = ProjectSettings::get_singleton()->get_project_data_dir_name();
	while (!cur.is_empty()) {
		String cs = p_path.path_join(cur);
		if (cur == "." || cur == ".." || cur == project_data_dir_name) {
			// Skip
		} else if (dir->current_is_dir()) {
			String path = cs.trim_prefix(p_base_path) + "/";
			const int open_err = zipOpenNewFileInZip4_64(p_zip,
					path.utf8().get_data(),
					nullptr,
					nullptr,
					0,
					nullptr,
					0,
					nullptr,
					Z_DEFLATED,
					Z_DEFAULT_COMPRESSION,
					0,
					-MAX_WBITS,
					DEF_MEM_LEVEL,
					Z_DEFAULT_STRATEGY,
					nullptr,
					0,
					0x032D, // "version made by", 0x03 - Unix, 0x2D - ZIP specification version 4.5, required to store Unix file permissions and use 64-bit
					1 << 11, // Bit 11 is the language encoding flag. When set, filename and comment fields must be encoded using UTF-8.
					0); // zip64: don't pass because directories never need 64-bit extensions
			ERR_FAIL_COND_V_MSG(open_err != ZIP_OK, ERR_FILE_CANT_WRITE, vformat("Could not add \"%s\" to the ZIP archive (minizip error %d).", path, open_err));
			const int close_err = zipCloseFileInZip(p_zip);
			ERR_FAIL_COND_V_MSG(close_err != ZIP_OK, ERR_FILE_CANT_WRITE, vformat("Could not finish \"%s\" in the ZIP archive (minizip error %d).", path, close_err));
			const Error err = _zip_recursive(cs, p_base_path, p_zip);
			if (err != OK) {
				return err;
			}
		} else {
			const Error err = _zip_file(cs, p_base_path, p_zip);
			if (err != OK) {
				return err;
			}
		}
		cur = dir->get_next();
	}
	return OK;
}
