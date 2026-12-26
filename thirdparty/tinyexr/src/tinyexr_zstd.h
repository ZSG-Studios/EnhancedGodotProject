/* Use the engine's existing hosted Zstandard library. */
#ifndef EGP_TINYEXR_ZSTD_H
#define EGP_TINYEXR_ZSTD_H

#include <zstd.h>

#define tinyexr_zstd_compress ZSTD_compress
#define tinyexr_zstd_decompress ZSTD_decompress
#define tinyexr_zstd_compress_bound ZSTD_compressBound
#define tinyexr_zstd_is_error ZSTD_isError

#endif
