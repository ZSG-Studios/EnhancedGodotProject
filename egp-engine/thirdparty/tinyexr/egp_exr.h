/* EGP helpers shared by the engine EXR module and the Basis Universal bridge. */
#ifndef EGP_TINYEXR_H
#define EGP_TINYEXR_H

#include "include/exr.h"

inline float egp_exr_sample(const exr_part &part, int channel, size_t pixel) {
	const void *plane = part.images[channel];
	switch (part.header.channels[channel].pixel_type) {
		case EXR_PIXEL_HALF: {
			float value;
			exr_half_to_float(static_cast<const uint16_t *>(plane) + pixel, &value, 1);
			return value;
		}
		case EXR_PIXEL_FLOAT:
			return static_cast<const float *>(plane)[pixel];
		case EXR_PIXEL_UINT:
			return static_cast<float>(static_cast<const uint32_t *>(plane)[pixel]);
	}
	return 0.0f;
}

inline exr_header egp_exr_scanline_header(int32_t width, int32_t height, int32_t channel_count, exr_channel *channels, exr_compression compression) {
	exr_header header{};
	header.part_type = EXR_PART_SCANLINE;
	header.compression = compression;
	header.line_order = EXR_LINEORDER_INCREASING_Y;
	header.data_window.min_x = 0;
	header.data_window.min_y = 0;
	header.data_window.max_x = width - 1;
	header.data_window.max_y = height - 1;
	header.display_window = header.data_window;
	header.pixel_aspect_ratio = 1.0f;
	header.screen_window_width = 1.0f;
	header.num_channels = channel_count;
	header.channels = channels;
	return header;
}
#endif
