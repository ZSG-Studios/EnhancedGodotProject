/**************************************************************************/
/*  image_loader_tinyexr.cpp                                              */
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

#include "image_loader_tinyexr.h"

#include "core/io/file_access_memory.h"

#include <thirdparty/tinyexr/egp_exr.h>

#include <memory>

Error ImageLoaderTinyEXR::load_image(Ref<Image> p_image, Ref<FileAccess> f, BitField<ImageFormatLoader::LoaderFlags> p_flags, float) {
	const uint64_t size = f->get_length();
	ERR_FAIL_COND_V(size == 0 || size > INT64_MAX, ERR_FILE_CORRUPT);
	Vector<uint8_t> source;
	ERR_FAIL_COND_V(source.resize(static_cast<int64_t>(size)) != OK, ERR_OUT_OF_MEMORY);
	ERR_FAIL_COND_V(f->get_buffer(source.ptrw(), size) != size, ERR_FILE_CORRUPT);

	exr_reader *raw_reader = nullptr;
	exr_result status = exr_reader_open_memory(source.ptr(), static_cast<size_t>(source.size()), nullptr, &raw_reader);
	std::unique_ptr<exr_reader, decltype(&exr_reader_close)> reader(raw_reader, exr_reader_close);
	ERR_FAIL_COND_V_MSG(status != EXR_SUCCESS, ERR_FILE_CORRUPT, exr_result_string(status));
	status = exr_reader_parse_header(reader.get());
	ERR_FAIL_COND_V_MSG(status != EXR_SUCCESS, ERR_FILE_CORRUPT, exr_result_string(status));
	ERR_FAIL_COND_V(exr_reader_num_parts(reader.get()) != 1, ERR_FILE_UNRECOGNIZED);
	const exr_header *header = exr_reader_part_header(reader.get(), 0);
	ERR_FAIL_COND_V(!header || (header->part_type != EXR_PART_SCANLINE && header->part_type != EXR_PART_TILED), ERR_FILE_UNRECOGNIZED);

	const int64_t width = int64_t(header->data_window.max_x) - header->data_window.min_x + 1;
	const int64_t height = int64_t(header->data_window.max_y) - header->data_window.min_y + 1;
	ERR_FAIL_COND_V(width <= 0 || height <= 0 || width > Image::MAX_WIDTH || height > Image::MAX_HEIGHT || width * height > Image::MAX_PIXELS, ERR_FILE_CORRUPT);

	int channel[4] = { -1, -1, -1, -1 };
	bool use_half = false;
	for (int i = 0; i < header->num_channels; i++) {
		const exr_channel &source_channel = header->channels[i];
		use_half |= source_channel.pixel_type == EXR_PIXEL_HALF;
		const char *name = source_channel.name;
		if (name[0] == '\0' || name[1] != '\0') {
			continue;
		}
		switch (name[0]) {
			case 'R':
				channel[0] = i;
				break;
			case 'G':
				channel[1] = i;
				break;
			case 'B':
				channel[2] = i;
				break;
			case 'A':
				channel[3] = i;
				break;
			case 'Y':
				channel[0] = channel[1] = channel[2] = i;
				break;
		}
	}

	const int channel_count = channel[3] >= 0 ? 4 : channel[2] >= 0 ? 3 : channel[1] >= 0 ? 2 : 1;
	if (channel_count < 4) {
		for (int i = 0; i < channel_count; i++) {
			ERR_FAIL_COND_V(channel[i] < 0, ERR_FILE_CORRUPT);
		}
	}
	const Image::Format float_formats[] = { Image::FORMAT_RF, Image::FORMAT_RGF, Image::FORMAT_RGBF, Image::FORMAT_RGBAF };
	const Image::Format half_formats[] = { Image::FORMAT_RH, Image::FORMAT_RGH, Image::FORMAT_RGBH, Image::FORMAT_RGBAH };
	const Image::Format format = use_half ? half_formats[channel_count - 1] : float_formats[channel_count - 1];

	exr_part part{};
	status = exr_reader_read_part(reader.get(), 0, &part);
	ERR_FAIL_COND_V_MSG(status != EXR_SUCCESS, ERR_FILE_CORRUPT, exr_result_string(status));

	Vector<uint8_t> pixels;
	const int64_t pixel_count = width * height;
	const Error resize_error = pixels.resize(pixel_count * channel_count * (use_half ? sizeof(uint16_t) : sizeof(float)));
	if (resize_error != OK || part.width != width || part.height != height || part.images == nullptr) {
		exr_part_free(nullptr, &part);
		return resize_error != OK ? resize_error : ERR_FILE_CORRUPT;
	}

	uint8_t *data = pixels.ptrw();
	float *floats = reinterpret_cast<float *>(data);
	uint16_t *halves = reinterpret_cast<uint16_t *>(data);
	for (int64_t pixel = 0; pixel < pixel_count; pixel++) {
		Color color(0, 0, 0, 1);
		for (int c = 0; c < channel_count; c++) {
			if (channel[c] >= 0) {
				const int index = channel[c];
				if (part.header.channels[index].pixel_type == EXR_PIXEL_HALF) {
					color[c] = Math::halfptr_to_float(static_cast<const uint16_t *>(part.images[index]) + pixel);
				} else {
					color[c] = egp_exr_sample(part, index, pixel);
				}
			}
		}
		if (p_flags & FLAG_FORCE_LINEAR) {
			color = color.srgb_to_linear();
		}
		for (int c = 0; c < channel_count; c++) {
			const int64_t target = pixel * channel_count + c;
			if (use_half) {
				halves[target] = Math::make_half_float(color[c]);
			} else {
				floats[target] = color[c];
			}
		}
	}

	exr_part_free(nullptr, &part);
	p_image->set_data(static_cast<int>(width), static_cast<int>(height), false, format, pixels);
	return OK;
}

void ImageLoaderTinyEXR::get_recognized_extensions(List<String> *p_extensions) const {
	p_extensions->push_back("exr");
}

static Ref<Image> _tinyexr_mem_loader_func(const uint8_t *p_exr, int p_size) {
	Ref<FileAccessMemory> memfile;
	memfile.instantiate();
	Error open_memfile_error = memfile->open_custom(p_exr, p_size);
	ERR_FAIL_COND_V_MSG(open_memfile_error, Ref<Image>(), "Could not create memfile for EXR image buffer.");

	Ref<Image> img;
	img.instantiate();
	Error load_error = ImageLoaderTinyEXR().load_image(img, memfile, false, 1.0f);
	ERR_FAIL_COND_V_MSG(load_error, Ref<Image>(), "Failed to load EXR image.");
	return img;
}

ImageLoaderTinyEXR::ImageLoaderTinyEXR() {
	Image::_exr_mem_loader_func = _tinyexr_mem_loader_func;
}
