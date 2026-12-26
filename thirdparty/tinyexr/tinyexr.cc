/* EGP's legacy API subset for the pinned Basis Universal encoder. */
#include "tinyexr.h"

#include <cstdlib>
#include <cstring>
#include <memory>
#include <string_view>

static int report_status(exr_result status, const char **error) {
	if (error) {
		*error = nullptr;
		if (status != EXR_SUCCESS) {
			const char *message = exr_result_string(status);
			const size_t length = std::strlen(message) + 1;
			auto *copy = static_cast<char *>(std::malloc(length));
			if (copy) {
				std::memcpy(copy, message, length);
				*error = copy;
			}
		}
	}
	return status;
}

void FreeEXRErrorMessage(const char *error) {
	std::free(const_cast<char *>(error));
}

static exr_result read_rgba(exr_reader *reader, const char *layer, bool from_memory, float **rgba, int *width, int *height) {
	const exr_result header_status = exr_reader_parse_header(reader);
	if (header_status != EXR_SUCCESS) {
		return header_status;
	}
	if (exr_reader_num_parts(reader) != 1) {
		return EXR_ERROR_UNSUPPORTED;
	}
	const exr_header *header = exr_reader_part_header(reader, 0);
	if (!header || (header->part_type != EXR_PART_SCANLINE && header->part_type != EXR_PART_TILED)) {
		return EXR_ERROR_UNSUPPORTED;
	}
	const int64_t w = int64_t(header->data_window.max_x) - header->data_window.min_x + 1;
	const int64_t h = int64_t(header->data_window.max_y) - header->data_window.min_y + 1;
	// The file reader has a 32768-pixel axis limit. The memory reader allows
	// wider images, but Basis imagef still indexes pixels with uint32_t.
	const int64_t max_dimension = from_memory ? 65536 : 32768;
	if (w < 1 || h < 1 || w > max_dimension || h > max_dimension) {
		return EXR_ERROR_LIMIT_EXCEEDED;
	}
	const uint64_t pixel_count = uint64_t(w * h);
	if (pixel_count > UINT32_MAX || pixel_count > SIZE_MAX / (4 * sizeof(float))) {
		return EXR_ERROR_LIMIT_EXCEEDED;
	}
	int indices[] = { -1, -1, -1, -1 };
	int only = -1;
	int count = 0;
	const std::string_view layer_name = layer ? layer : "";
	for (int i = 0; i < header->num_channels; ++i) {
		std::string_view name = header->channels[i].name;
		if (!from_memory) {
			if (!layer_name.empty()) {
				if (name.size() <= layer_name.size() || name.compare(0, layer_name.size(), layer_name) != 0 || name[layer_name.size()] != '.') {
					continue;
				}
				name.remove_prefix(layer_name.size() + 1);
			} else {
				const auto split = name.rfind('.');
				if (split != std::string_view::npos && split != 0) {
					continue;
				}
				if (split == 0) {
					name.remove_prefix(1);
				}
			}
		}
		only = i;
		++count;
		if (name.size() == 1) {
			const size_t component = std::string_view("RGBA").find(name[0]);
			if (component != std::string_view::npos) {
				indices[component] = i;
			}
		}
	}
	if (count == 1) {
		for (int &index : indices) {
			index = only;
		}
	} else if (indices[0] < 0 || indices[1] < 0 || indices[2] < 0) {
		return EXR_ERROR_CORRUPT;
	}

	exr_part part{};
	const exr_result status = exr_reader_read_part(reader, 0, &part);
	if (status != EXR_SUCCESS) {
		return status;
	}
	const size_t pixels = size_t(pixel_count);
	if (part.width != w || part.height != h || !part.images) {
		exr_part_free(nullptr, &part);
		return EXR_ERROR_CORRUPT;
	}
	auto *out = static_cast<float *>(std::malloc(pixels * 4 * sizeof(float)));
	if (!out) {
		exr_part_free(nullptr, &part);
		return EXR_ERROR_OUT_OF_MEMORY;
	}
	if (count == 1) {
		for (size_t pixel = 0; pixel < pixels; ++pixel) {
			const float value = egp_exr_sample(part, only, pixel);
			out[4 * pixel] = out[4 * pixel + 1] = out[4 * pixel + 2] = out[4 * pixel + 3] = value;
		}
	} else {
		for (size_t pixel = 0; pixel < pixels; ++pixel) {
			for (int c = 0; c < 4; ++c) {
				out[4 * pixel + c] = indices[c] >= 0 ? egp_exr_sample(part, indices[c], pixel) : 1.0f;
			}
		}
	}
	exr_part_free(nullptr, &part);
	*rgba = out;
	*width = static_cast<int>(w);
	*height = static_cast<int>(h);
	return EXR_SUCCESS;
}

int LoadEXRWithLayer(float **rgba, int *width, int *height, const char *filename, const char *layer, const char **error) {
	if (!rgba || !width || !height || !filename) {
		return report_status(EXR_ERROR_INVALID_ARGUMENT, error);
	}
	*rgba = nullptr;
	exr_result status = EXR_SUCCESS;
	std::unique_ptr<exr_reader, decltype(&exr_reader_close)> reader(exr_reader_open_file(filename, nullptr, &status), exr_reader_close);
	if (status == EXR_SUCCESS) {
		status = read_rgba(reader.get(), layer, false, rgba, width, height);
	}
	return report_status(status, error);
}

int LoadEXRFromMemory(float **rgba, int *width, int *height, const unsigned char *data, size_t size, const char **error) {
	if (!rgba || !width || !height) {
		return report_status(EXR_ERROR_INVALID_ARGUMENT, error);
	}
	*rgba = nullptr;
	exr_reader *raw = nullptr;
	exr_result status = exr_reader_open_memory(data, size, nullptr, &raw);
	std::unique_ptr<exr_reader, decltype(&exr_reader_close)> reader(raw, exr_reader_close);
	if (status == EXR_SUCCESS) {
		status = read_rgba(reader.get(), nullptr, true, rgba, width, height);
	}
	return report_status(status, error);
}

int SaveEXRImageToFile(const EXRImage *image, const EXRHeader *header, const char *filename, const char **error) {
	if (!image || !header || !filename || image->width <= 0 || image->height <= 0 ||
			image->num_channels < 1 || image->num_channels > 4 || header->num_channels != image->num_channels ||
			!image->images || !header->channels || !header->pixel_types || !header->requested_pixel_types) {
		return report_status(EXR_ERROR_INVALID_ARGUMENT, error);
	}
	const uint64_t count = uint64_t(image->width) * image->height;
	if (count > SIZE_MAX / sizeof(float)) {
		return report_status(EXR_ERROR_LIMIT_EXCEEDED, error);
	}
	const int channels = image->num_channels;
	exr_channel channel_info[4] = {};
	void *planes[4] = {};
	std::unique_ptr<void, decltype(&std::free)> converted[] = {
		{ nullptr, std::free }, { nullptr, std::free }, { nullptr, std::free }, { nullptr, std::free }
	};
	for (int c = 0; c < channels; ++c) {
		if (!image->images[c]) {
			return report_status(EXR_ERROR_INVALID_ARGUMENT, error);
		}
		exr_channel &channel = channel_info[c];
		if (!std::memchr(header->channels[c].name, '\0', sizeof(channel.name))) {
			return report_status(EXR_ERROR_INVALID_ARGUMENT, error);
		}
		std::memcpy(channel.name, header->channels[c].name, sizeof(channel.name));
		channel.x_sampling = 1;
		channel.y_sampling = 1;
		channel.p_linear = header->channels[c].p_linear;
		const int input = header->pixel_types[c];
		const int output = header->requested_pixel_types[c];
		if (output != EXR_PIXEL_FLOAT && output != EXR_PIXEL_HALF) {
			return report_status(EXR_ERROR_UNSUPPORTED, error);
		}
		channel.pixel_type = static_cast<exr_pixel_type>(output);
		if (input == output) {
			planes[c] = image->images[c];
		} else if (input == EXR_PIXEL_FLOAT && output == EXR_PIXEL_HALF) {
			converted[c].reset(std::malloc(size_t(count) * sizeof(uint16_t)));
			if (!converted[c]) {
				return report_status(EXR_ERROR_OUT_OF_MEMORY, error);
			}
			planes[c] = converted[c].get();
			exr_float_to_half(reinterpret_cast<const float *>(image->images[c]), static_cast<uint16_t *>(planes[c]), size_t(count));
		} else {
			return report_status(EXR_ERROR_UNSUPPORTED, error);
		}
	}
	const exr_compression compression = header->compression_type == TINYEXR_COMPRESSIONTYPE_ZIP ? EXR_COMPRESSION_ZIP : EXR_COMPRESSION_NONE;
	exr_part part{};
	part.header = egp_exr_scanline_header(image->width, image->height, channels, channel_info, compression);
	part.width = image->width;
	part.height = image->height;
	part.images = planes;
	exr_image native{};
	native.num_parts = 1;
	native.parts = &part;
	return report_status(exr_save_to_file(filename, &native, compression), error);
}
