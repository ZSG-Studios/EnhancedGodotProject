/**************************************************************************/
/*  zip_io.cpp                                                            */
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

#include "zip_io.h"

#include "core/templates/local_vector.h"

#include <climits>

int godot_unzip_get_current_file_info(unzFile p_zip_file, unz_file_info64 &r_file_info, String &r_filepath) {
	const uLong short_file_path_buffer_size = 16384ul;
	char short_file_path_buffer[short_file_path_buffer_size];

	int err = unzGetCurrentFileInfo64(p_zip_file, &r_file_info, short_file_path_buffer, short_file_path_buffer_size, nullptr, 0, nullptr, 0);
	if (err != UNZ_OK) {
		return err;
	}
	if (likely(r_file_info.size_filename < short_file_path_buffer_size)) {
		r_filepath = String::utf8(short_file_path_buffer, r_file_info.size_filename);
	} else {
		LocalVector<char> long_file_path_buffer;
		long_file_path_buffer.resize(r_file_info.size_filename);

		err = unzGetCurrentFileInfo64(p_zip_file, nullptr, long_file_path_buffer.ptr(), long_file_path_buffer.size(), nullptr, 0, nullptr, 0);
		if (err != UNZ_OK) {
			return err;
		}
		r_filepath = String::utf8(long_file_path_buffer.ptr(), r_file_info.size_filename);
	}

	return err;
}

int godot_unzip_locate_file(unzFile p_zip_file, const String &p_filepath, bool p_case_sensitive) {
	int err = unzGoToFirstFile(p_zip_file);
	while (err == UNZ_OK) {
		unz_file_info64 current_file_info;
		String current_filepath;
		err = godot_unzip_get_current_file_info(p_zip_file, current_file_info, current_filepath);
		if (err == UNZ_OK) {
			bool filepaths_are_equal = p_case_sensitive ? (p_filepath == current_filepath) : (p_filepath.nocasecmp_to(current_filepath) == 0);
			if (filepaths_are_equal) {
				return UNZ_OK;
			}
			err = unzGoToNextFile(p_zip_file);
		}
	}
	return err;
}

int godot_unzip_read_current_file(unzFile p_zip_file, ZPOS64_T p_uncompressed_size, Vector<uint8_t> &r_data) {
	if (p_uncompressed_size > static_cast<ZPOS64_T>(INT64_MAX)) {
		return UNZ_INTERNALERROR;
	}
	if (r_data.resize(static_cast<int64_t>(p_uncompressed_size)) != OK) {
		return UNZ_INTERNALERROR;
	}

	uint8_t *buffer = r_data.ptrw();
	ZPOS64_T remaining = p_uncompressed_size;
	while (remaining > 0) {
		// unzReadCurrentFile returns the byte count as an int, so read at most INT_MAX at a time.
		const unsigned int chunk = static_cast<unsigned int>(MIN(remaining, static_cast<ZPOS64_T>(INT_MAX)));
		const int bytes_read = unzReadCurrentFile(p_zip_file, buffer, chunk);
		if (bytes_read < 0) {
			return bytes_read;
		}
		if (bytes_read == 0) {
			return UNZ_BADZIPFILE; // The entry's data ends before its recorded size.
		}
		buffer += bytes_read;
		remaining -= static_cast<ZPOS64_T>(bytes_read);
	}
	return UNZ_OK;
}

int godot_zip_write_in_file(zipFile p_zip_file, const uint8_t *p_data, uint64_t p_size) {
	while (p_size > 0) {
		const unsigned int chunk = static_cast<unsigned int>(MIN(p_size, static_cast<uint64_t>(INT_MAX)));
		const int err = zipWriteInFileInZip(p_zip_file, p_data, chunk);
		if (err != ZIP_OK) {
			return err;
		}
		p_data += chunk;
		p_size -= chunk;
	}
	return ZIP_OK;
}

uint64_t godot_zip_deflate_bound(uint64_t p_size) {
	// zlib's deflateBound_z() for its default parameters (w_bits 15, hash_bits = memLevel + 7 = 15), with no
	// wrapper (raw deflate): about 0.03% plus 7 bytes.
	static_assert(MAX_WBITS == 15 && DEF_MEM_LEVEL == 8, "The bound below holds for windowBits 15 and memLevel 8 only.");
	const uint64_t bound = p_size + (p_size >> 12) + (p_size >> 14) + (p_size >> 25) + 7;
	return bound < p_size ? UINT64_MAX : bound;
}

int godot_zip_entry_zip64(uint64_t p_size) {
	return (p_size >= 0xFFFFFFFF || godot_zip_deflate_bound(p_size) >= 0xFFFFFFFF) ? 1 : 0;
}

//

void *zipio_open(voidpf p_opaque, const void *p_fname, int p_mode) {
	Ref<FileAccess> *fa = reinterpret_cast<Ref<FileAccess> *>(p_opaque);
	ERR_FAIL_NULL_V(fa, nullptr);

	const char *fname_chars = static_cast<const char *>(p_fname); // Godot always passes UTF-8 filename
	String fname = String::utf8(fname_chars);

	int file_access_mode = 0;
	if (p_mode & ZLIB_FILEFUNC_MODE_READ) {
		file_access_mode |= FileAccess::READ;
	}
	if (p_mode & ZLIB_FILEFUNC_MODE_WRITE) {
		file_access_mode |= FileAccess::WRITE;
	}
	if (p_mode & ZLIB_FILEFUNC_MODE_CREATE) {
		file_access_mode |= FileAccess::WRITE_READ;
	}

	(*fa) = FileAccess::open(fname, file_access_mode);
	if (fa->is_null()) {
		return nullptr;
	}

	return p_opaque;
}

uLong zipio_read(voidpf p_opaque, voidpf, void *p_buf, uLong p_size) {
	Ref<FileAccess> *fa = reinterpret_cast<Ref<FileAccess> *>(p_opaque);
	ERR_FAIL_NULL_V(fa, 0);
	ERR_FAIL_COND_V(fa->is_null(), 0);

	const uint64_t read = (*fa)->get_buffer(static_cast<uint8_t *>(p_buf), p_size);
	ERR_FAIL_COND_V(read > p_size, 0); // Read error.
	return static_cast<uLong>(read);
}

uLong zipio_write(voidpf p_opaque, voidpf, const void *p_buf, uLong p_size) {
	Ref<FileAccess> *fa = reinterpret_cast<Ref<FileAccess> *>(p_opaque);
	ERR_FAIL_NULL_V(fa, 0);
	ERR_FAIL_COND_V(fa->is_null(), 0);

	bool fa_success = (*fa)->store_buffer((uint8_t *)p_buf, p_size);

	if (fa_success) {
		return p_size;
	}

	return 0;
}

ZPOS64_T zipio_tell(voidpf p_opaque, voidpf) {
	Ref<FileAccess> *fa = reinterpret_cast<Ref<FileAccess> *>(p_opaque);
	ERR_FAIL_NULL_V(fa, 0);
	ERR_FAIL_COND_V(fa->is_null(), 0);

	return (*fa)->get_position();
}

long zipio_seek(voidpf p_opaque, voidpf, ZPOS64_T p_offset, int p_origin) {
	Ref<FileAccess> *fa = reinterpret_cast<Ref<FileAccess> *>(p_opaque);
	ERR_FAIL_NULL_V(fa, 0);
	ERR_FAIL_COND_V(fa->is_null(), 0);

	uint64_t pos = p_offset;
	switch (p_origin) {
		case ZLIB_FILEFUNC_SEEK_CUR:
			pos = (*fa)->get_position() + p_offset;
			break;
		case ZLIB_FILEFUNC_SEEK_END:
			pos = (*fa)->get_length() + p_offset;
			break;
		default:
			break;
	}

	(*fa)->seek(pos);
	return 0;
}

int zipio_close(voidpf p_opaque, voidpf) {
	Ref<FileAccess> *fa = reinterpret_cast<Ref<FileAccess> *>(p_opaque);
	ERR_FAIL_NULL_V(fa, 0);
	ERR_FAIL_COND_V(fa->is_null(), 0);

	fa->unref();
	return 0;
}

int zipio_testerror(voidpf p_opaque, voidpf) {
	Ref<FileAccess> *fa = reinterpret_cast<Ref<FileAccess> *>(p_opaque);
	ERR_FAIL_NULL_V(fa, 1);
	ERR_FAIL_COND_V(fa->is_null(), 0);

	return (fa->is_valid() && (*fa)->get_error() != OK) ? 1 : 0;
}

voidpf zipio_alloc(voidpf, uInt p_items, uInt p_size) {
	voidpf ptr = memalloc_zeroed((size_t)p_items * p_size);
	return ptr;
}

void zipio_free(voidpf, voidpf r_address) {
	memfree(r_address);
}

zlib_filefunc64_def zipio_create_io(Ref<FileAccess> *p_data) {
	zlib_filefunc64_def io;
	io.opaque = p_data;
	io.zopen64_file = zipio_open;
	io.zread_file = zipio_read;
	io.zwrite_file = zipio_write;
	io.ztell64_file = zipio_tell;
	io.zseek64_file = zipio_seek;
	io.zclose_file = zipio_close;
	io.zerror_file = zipio_testerror;
	io.alloc_mem = zipio_alloc;
	io.free_mem = zipio_free;
	return io;
}
