
#pragma once

// This file needs to be included first for all MSDFgen sources

#ifndef MSDFGEN_PUBLIC
#include <msdfgen/msdfgen-config.h>
#endif

#include <cstddef>

#if defined(__BIG_ENDIAN__) || (defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__)
#define MSDFGEN_BIG_ENDIAN
#endif

namespace msdfgen {

typedef unsigned char byte;

}
