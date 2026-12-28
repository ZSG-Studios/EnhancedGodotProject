/* EGP compatibility declarations for Basis Universal's external TinyEXR integration. */
#ifndef EGP_TINYEXR_BASIS_COMPAT_H
#define EGP_TINYEXR_BASIS_COMPAT_H

#include "egp_exr.h"

constexpr int TINYEXR_SUCCESS = EXR_SUCCESS;
constexpr int TINYEXR_PIXELTYPE_FLOAT = EXR_PIXEL_FLOAT;
constexpr int TINYEXR_PIXELTYPE_HALF = EXR_PIXEL_HALF;
constexpr int TINYEXR_COMPRESSIONTYPE_ZIP = EXR_COMPRESSION_ZIP;

struct EXRChannelInfo {
	char name[EXR_MAX_NAME];
	unsigned char p_linear;
};

struct EXRHeader {
	int num_channels;
	EXRChannelInfo *channels;
	int *pixel_types;
	int *requested_pixel_types;
	int compression_type;
};

struct EXRImage {
	unsigned char **images;
	int num_channels;
	int width;
	int height;
};

inline void InitEXRHeader(EXRHeader *header) {
	*header = {};
}
inline void InitEXRImage(EXRImage *image) {
	*image = {};
}

extern "C" {
int LoadEXRWithLayer(float **rgba, int *width, int *height, const char *filename, const char *layer, const char **error);
int LoadEXRFromMemory(float **rgba, int *width, int *height, const unsigned char *data, size_t size, const char **error);
int SaveEXRImageToFile(const EXRImage *image, const EXRHeader *header, const char *filename, const char **error);
void FreeEXRErrorMessage(const char *error);
}

#endif
