/**************************************************************************/
/*  jolt_math_2d.h                                                        */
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

#include "core/math/transform_2d.h"
#include "core/math/vector2.h"

#include <Jolt/Jolt.h>

#include <Jolt/Math/Trigonometry.h>

#include <cmath>
#include <cstdint>
#include <cstring>

// Math for everything the Jolt 2D server computes during a step or a save/restore, or feeds to Jolt. The C library's
// transcendental functions (sin, cos, atan2, pow, exp and the Math:: wrappers over them) may round differently on
// Linux and Windows; the owner's D1 needs equal state on both (JPH_CROSS_PLATFORM_DETERMINISTIC, R6-jolt-determinism).
//
// - Angles use Jolt's own Sin, Cos and ATan2, which that build makes give the same bits everywhere.
// - exp, log and pow are worked here in doubles from additions, multiplications, divisions and exact steps (floor,
//   frexp, a power of two) in a fixed order, so they give the same bits wherever IEEE 754 doubles do. Builds use
//   -ffp-contract=off (GCC) and /fp:precise (MSVC, x64 without /arch:AVX2), so no step is fused. They stay
//   within 1e-13 of the C library: exp and log within a few units in the last place, pow within a few hundred, as
//   y ln x carries the rounding of ln x.
// - sqrt and plain arithmetic are exact in IEEE 754 and need nothing here.
namespace JoltMath2D {

_FORCE_INLINE_ real_t sin(real_t p_angle) {
	return static_cast<real_t>(JPH::Sin(static_cast<float>(p_angle)));
}

_FORCE_INLINE_ real_t cos(real_t p_angle) {
	return static_cast<real_t>(JPH::Cos(static_cast<float>(p_angle)));
}

// JPH::ATan2(0, 0) is NaN (it divides 0 by 0); the C library, and so Godot, gives +-0 or +-pi by the signs. A zero
// basis column reaches here (a transform with a zero scale), so keep the C library's answer for it.
_FORCE_INLINE_ real_t atan2(real_t p_y, real_t p_x) {
	if (p_y == real_t(0.0) && p_x == real_t(0.0)) {
		const real_t magnitude = std::signbit(p_x) ? real_t(Math::PI) : real_t(0.0);
		return std::signbit(p_y) ? -magnitude : magnitude;
	}
	return static_cast<real_t>(JPH::ATan2(static_cast<float>(p_y), static_cast<float>(p_x)));
}

// Vector2::angle.
_FORCE_INLINE_ real_t angle(const Vector2 &p_vector) {
	return atan2(p_vector.y, p_vector.x);
}

// Vector2::rotated.
_FORCE_INLINE_ Vector2 rotated(const Vector2 &p_vector, real_t p_angle) {
	const real_t sine = sin(p_angle);
	const real_t cosine = cos(p_angle);
	return Vector2(p_vector.x * cosine - p_vector.y * sine, p_vector.x * sine + p_vector.y * cosine);
}

// Transform2D::get_rotation.
_FORCE_INLINE_ real_t get_rotation(const Transform2D &p_transform) {
	return atan2(p_transform.columns[0].y, p_transform.columns[0].x);
}

// Transform2D(real_t p_rotation, const Vector2 &p_origin).
_FORCE_INLINE_ Transform2D make_transform(real_t p_rotation, const Vector2 &p_origin) {
	const real_t sine = sin(p_rotation);
	const real_t cosine = cos(p_rotation);
	return Transform2D(Vector2(cosine, sine), Vector2(-sine, cosine), p_origin);
}

namespace Internal {

constexpr double LN2_HI = 6.93147180369123816490e-01;
constexpr double LN2_LO = 1.90821492927058770002e-10;
constexpr double INV_LN2 = 1.44269504088896338700e+00;
constexpr double SQRT_HALF = 0.70710678118654752440;

// p_value * 2^p_exponent, exact while the result is a normal double.
inline double scale_by_power_of_two(double p_value, int p_exponent) {
	while (p_exponent > 1023) {
		p_value *= 8.98846567431157953865e+307; // 2^1023
		p_exponent -= 1023;
	}
	while (p_exponent < -1022) {
		p_value *= 2.22507385850720138309e-308; // 2^-1022
		p_exponent += 1022;
	}
	const uint64_t bits = static_cast<uint64_t>(p_exponent + 1023) << 52;
	double power;
	std::memcpy(&power, &bits, sizeof(power));
	return p_value * power;
}

} // namespace Internal

// e^x.
inline double exp(double p_x) {
	if (std::isnan(p_x)) {
		return p_x;
	}
	if (p_x > 709.782712893384) { // ln(DBL_MAX)
		return HUGE_VAL;
	}
	if (p_x < -745.2) {
		return 0.0;
	}

	// x = k ln 2 + r, |r| <= ln 2 / 2, then e^r from its Taylor series to r^14 / 14!.
	const double k = std::floor(p_x * Internal::INV_LN2 + 0.5);
	const double r = (p_x - k * Internal::LN2_HI) - k * Internal::LN2_LO;

	double sum = 1.0 / 87178291200.0; // 1 / 14!
	const double inverse_factorials[] = {
		1.0 / 6227020800.0, 1.0 / 479001600.0, 1.0 / 39916800.0, 1.0 / 3628800.0, 1.0 / 362880.0, 1.0 / 40320.0,
		1.0 / 5040.0, 1.0 / 720.0, 1.0 / 120.0, 1.0 / 24.0, 1.0 / 6.0, 0.5, 1.0, 1.0
	};
	for (const double coefficient : inverse_factorials) {
		sum = sum * r + coefficient;
	}

	return Internal::scale_by_power_of_two(sum, static_cast<int>(k));
}

// The natural logarithm of x.
inline double log(double p_x) {
	if (std::isnan(p_x) || p_x < 0.0) {
		return NAN;
	}
	if (p_x == 0.0) {
		return -HUGE_VAL;
	}
	if (p_x == HUGE_VAL) {
		return p_x;
	}

	// x = m 2^e with m in [sqrt(1/2), sqrt(2)), then ln m = 2 atanh(s) with s = (m - 1) / (m + 1), |s| < 0.172, from its
	// series to s^23.
	int exponent = 0;
	double mantissa = std::frexp(p_x, &exponent);
	if (mantissa < Internal::SQRT_HALF) {
		mantissa *= 2.0;
		exponent -= 1;
	}

	const double s = (mantissa - 1.0) / (mantissa + 1.0);
	const double s2 = s * s;
	double sum = 2.0 / 23.0;
	const double coefficients[] = { 2.0 / 21.0, 2.0 / 19.0, 2.0 / 17.0, 2.0 / 15.0, 2.0 / 13.0, 2.0 / 11.0, 2.0 / 9.0, 2.0 / 7.0, 2.0 / 5.0, 2.0 / 3.0, 2.0 };
	for (const double coefficient : coefficients) {
		sum = sum * s2 + coefficient;
	}

	const double e = static_cast<double>(exponent);
	return e * Internal::LN2_HI + (s * sum + e * Internal::LN2_LO);
}

// x^y for x >= 0, as e^(y ln x).
inline double pow(double p_base, double p_exponent) {
	if (p_exponent == 0.0) {
		return 1.0;
	}
	if (p_base == 0.0) {
		return p_exponent > 0.0 ? 0.0 : HUGE_VAL;
	}
	return exp(p_exponent * log(p_base));
}

} // namespace JoltMath2D
