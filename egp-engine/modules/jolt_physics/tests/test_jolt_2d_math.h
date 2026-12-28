/**************************************************************************/
/*  test_jolt_2d_math.h                                                   */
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

#include "../2d/misc/jolt_math_2d.h"

#include "core/string/print_string.h"
#include "core/variant/variant.h"
#include "tests/test_macros.h"

#include <cmath>
#include <cstdint>
#include <cstring>

// JoltMath2D's exp, log and pow are built from IEEE 754 operations in a fixed order, so they must give exactly these
// bits on Linux and Windows alike (the owner's D1). The expected bits were worked out by running the same steps in
// another IEEE 754 double implementation; a change to the helper's steps needs them worked out again.
namespace TestJolt2DMath {

inline uint64_t double_bits(double p_value) {
	uint64_t bits;
	std::memcpy(&bits, &p_value, sizeof(bits));
	return bits;
}

inline double double_from_bits(uint64_t p_bits) {
	double value;
	std::memcpy(&value, &p_bits, sizeof(value));
	return value;
}

// FNV-1a over 64-bit values, for the hash the cross-platform gate (R6-jolt-determinism) compares.
inline uint64_t hash_bits(uint64_t p_hash, uint64_t p_bits) {
	for (int i = 0; i < 8; i++) {
		p_hash ^= (p_bits >> (i * 8)) & 0xFF;
		p_hash *= 0x100000001B3ULL;
	}
	return p_hash;
}

TEST_CASE("[Modules][JoltPhysics2D] Deterministic exp, log and pow give the same bits on every platform") {
	struct Unary {
		uint64_t input;
		uint64_t expected;
	};

	struct Binary {
		uint64_t base;
		uint64_t exponent;
		uint64_t expected;
	};

	const Unary exp_cases[] = {
		{ 0x0000000000000000, 0x3FF0000000000000 }, // 0
		{ 0x3FF0000000000000, 0x4005BF0A8B14576A }, // 1
		{ 0xBFF0000000000000, 0x3FD78B56362CEF38 }, // -1
		{ 0x3FE0000000000000, 0x3FFA61298E1E069C }, // 0.5
		{ 0xC004000000000000, 0x3FB50385C094F425 }, // -2.5
		{ 0x4024000000000000, 0x40D5829DCF950560 }, // 10
		{ 0xC034000000000000, 0x3E21B48655F37267 }, // -20
		{ 0x3F50624DD2F1A9FC, 0x3FF0041919B7EE34 }, // 0.001
		{ 0xBFE62E42FEFA39EF, 0x3FE0000000000000 }, // -ln 2
		{ 0x4085E00000000000, 0x7F0D945DF4F8EC8E }, // 700
		{ 0xC087200000000000, 0x0000000000000055 }, // -740, a subnormal result
	};

	const Unary log_cases[] = {
		{ 0x3FF0000000000000, 0x0000000000000000 }, // 1
		{ 0x4000000000000000, 0x3FE62E42FEFA39EF }, // 2
		{ 0x3FE0000000000000, 0xBFE62E42FEFA39EF }, // 0.5
		{ 0x3FEB333333333333, 0xBFC4CD6B97964178 }, // 0.85
		{ 0x4024000000000000, 0x40026BB1BBB55516 }, // 10
		{ 0x3EE4F8B588E368F1, 0xC027069E2AA2AA5B }, // 1e-5
		{ 0x40FE240C9FBE76C9, 0x40277281CAD8A844 }, // 123456.789
		{ 0x3FC999999999999A, 0xBFF9C041F7ED8D33 }, // 0.2
	};

	const Binary pow_cases[] = {
		{ 0x3FEB333333333333, 0x404E000000000000, 0x3F0E874BC01E12AD }, // 0.85^60, the pin joint's error bias
		{ 0x3FC999999999999A, 0x3FE0000000000000, 0x3FDC9F25C5BFEDDA }, // 0.2^(1/2), Baumgarte for bias 0.8, 2 steps
		{ 0x3FE0000000000000, 0x3FD0000000000000, 0x3FEAE89F995AD3AE }, // 0.5^0.25
		{ 0x3FD3333333333333, 0x3FD5555555555555, 0x3FE56BFEA66EF78C }, // 0.3^(1/3)
		{ 0x3FEB333333333333, 0x3F91111111111111, 0x3FEFE9D73CE8D7E7 }, // 0.85^(1/60)
		{ 0x4000000000000000, 0x4024000000000000, 0x4090000000000000 }, // 2^10
		{ 0x3FF0000000000000, 0x3FE6666666666666, 0x3FF0000000000000 }, // 1^0.7
	};

	for (const Unary &test_case : exp_cases) {
		const double input = double_from_bits(test_case.input);
		CAPTURE(input);
		CHECK(double_bits(JoltMath2D::exp(input)) == test_case.expected);
	}

	for (const Unary &test_case : log_cases) {
		const double input = double_from_bits(test_case.input);
		CAPTURE(input);
		CHECK(double_bits(JoltMath2D::log(input)) == test_case.expected);
	}

	for (const Binary &test_case : pow_cases) {
		const double base = double_from_bits(test_case.base);
		const double exponent = double_from_bits(test_case.exponent);
		CAPTURE(base);
		CAPTURE(exponent);
		CHECK(double_bits(JoltMath2D::pow(base, exponent)) == test_case.expected);
	}

	// They stay within a few units in the last place of the C library's results, so Godot's behaviour is kept.
	for (const Binary &test_case : pow_cases) {
		const double base = double_from_bits(test_case.base);
		const double exponent = double_from_bits(test_case.exponent);
		const double expected = std::pow(base, exponent);
		CHECK(std::abs(JoltMath2D::pow(base, exponent) - expected) <= std::abs(expected) * 1.0e-13);
	}

	CHECK(JoltMath2D::pow(0.0, 0.5) == 0.0);
	CHECK(JoltMath2D::pow(0.0, 0.0) == 1.0);
}

TEST_CASE("[Modules][JoltPhysics2D] Deterministic angles keep the identity exact") {
	CHECK(JoltMath2D::sin(real_t(0.0)) == real_t(0.0));
	CHECK(JoltMath2D::cos(real_t(0.0)) == real_t(1.0));
	CHECK(JoltMath2D::get_rotation(Transform2D()) == real_t(0.0));
	CHECK(JoltMath2D::make_transform(real_t(0.0), Vector2(3, 4)) == Transform2D(real_t(0.0), Vector2(3, 4)));

	// A zero vector gives the C library's answer, as Godot sees it, not Jolt's NaN: a transform with a zero scale has a zero
	// basis column.
	CHECK(JoltMath2D::atan2(real_t(0.0), real_t(0.0)) == real_t(0.0));
	CHECK_FALSE(std::signbit(JoltMath2D::atan2(real_t(0.0), real_t(0.0))));
	CHECK(std::signbit(JoltMath2D::atan2(real_t(-0.0), real_t(0.0))));
	CHECK(JoltMath2D::atan2(real_t(0.0), real_t(-0.0)) == real_t(Math::PI));
	CHECK(JoltMath2D::atan2(real_t(-0.0), real_t(-0.0)) == real_t(-Math::PI));
	CHECK(JoltMath2D::get_rotation(Transform2D(Vector2(), Vector2(0, 1), Vector2())) == real_t(0.0));

	// Past ln(DBL_MAX) exp overflows, and just below it stays finite.
	CHECK(std::isinf(JoltMath2D::exp(709.8)));
	CHECK(std::isfinite(JoltMath2D::exp(709.782)));

	// Within float precision of Godot's own rotation.
	const Transform2D rotated(real_t(0.7), Vector2(1, 2));
	CHECK(Math::abs(JoltMath2D::get_rotation(rotated) - real_t(0.7)) < real_t(1.0e-6));
	CHECK(JoltMath2D::make_transform(real_t(0.7), Vector2(1, 2)).is_equal_approx(rotated));
	CHECK(JoltMath2D::rotated(Vector2(1, 0), real_t(Math::PI / 2.0)).is_equal_approx(Vector2(0, 1)));
	CHECK(Math::abs(JoltMath2D::angle(Vector2(0, 2)) - real_t(Math::PI / 2.0)) < real_t(1.0e-6));
}

TEST_CASE("[Modules][JoltPhysics2D] Deterministic math prints a hash for the cross-platform gate") {
	// Every JoltMath2D function over a fixed table, folded into one hash. The exp, log and pow bits are checked above;
	// the angle functions are Jolt's, so the gate compares their bits between Linux and Windows through this hash.
	uint64_t hash = 0xCBF29CE484222325ULL;
	int count = 0;

	const double doubles[] = { 0.0, 1.0, -1.0, 0.5, -2.5, 10.0, -20.0, 0.001, 0.85, 0.2, 123456.789 };
	for (const double value : doubles) {
		hash = hash_bits(hash, double_bits(JoltMath2D::exp(value)));
		hash = hash_bits(hash, double_bits(JoltMath2D::log(Math::abs(value) + 0.25)));
		hash = hash_bits(hash, double_bits(JoltMath2D::pow(Math::abs(value) + 0.25, 1.0 / 60.0)));
		count += 3;
	}

	const real_t angles[] = { real_t(0.0), real_t(0.3), real_t(-0.7), real_t(1.5707964), real_t(3.0), real_t(-3.1), real_t(100.25) };
	for (const real_t angle : angles) {
		const Transform2D transform = JoltMath2D::make_transform(angle, Vector2(3, -4));
		const Vector2 rotated = JoltMath2D::rotated(Vector2(2, 1), angle);
		const real_t values[] = {
			JoltMath2D::sin(angle), JoltMath2D::cos(angle), JoltMath2D::get_rotation(transform),
			transform.columns[0].x, transform.columns[0].y, rotated.x, rotated.y, JoltMath2D::angle(rotated)
		};
		for (const real_t value : values) {
			hash = hash_bits(hash, double_bits(static_cast<double>(value)));
			count++;
		}
	}

	print_line(vformat("EGP_JOLT2D_MATH_HASH values=%d hash=%s", count, String::num_uint64(hash, 16)));
	CHECK(count == 89);
}

} // namespace TestJolt2DMath
