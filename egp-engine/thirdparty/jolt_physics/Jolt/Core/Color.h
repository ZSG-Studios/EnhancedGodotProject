// Jolt Physics Library (https://github.com/jrouwe/JoltPhysics)
// SPDX-FileCopyrightText: 2021 Jorrit Rouwe
// SPDX-License-Identifier: MIT

#pragma once

JPH_NAMESPACE_BEGIN

class Color;

/// Type to use for passing arguments to a function
using ColorArg = Color;

/// Class that holds an RGBA color with 8-bits per component
class JPH_EXPORT_GCC_BUG_WORKAROUND [[nodiscard]] alignas(uint32) Color
{
public:
	JPH_OVERRIDE_NEW_DELETE

	/// Constructors
							Color() = default; ///< Intentionally not initialized for performance reasons
							Color(const Color &inRHS) = default;
	Color &					operator = (const Color &inRHS) = default;
	explicit constexpr		Color(uint32 inColor)													: r(sChannel(inColor, 0)), g(sChannel(inColor, 1)), b(sChannel(inColor, 2)), a(sChannel(inColor, 3)) { }
	constexpr				Color(uint8 inRed, uint8 inGreen, uint8 inBlue, uint8 inAlpha = 255)	: r(inRed), g(inGreen), b(inBlue), a(inAlpha) { }
	constexpr				Color(ColorArg inRHS, uint8 inAlpha)									: r(inRHS.r), g(inRHS.g), b(inRHS.b), a(inAlpha) { }

	/// Comparison
	inline bool				operator == (ColorArg inRHS) const										{ return GetUInt32() == inRHS.GetUInt32(); }
	inline bool				operator != (ColorArg inRHS) const										{ return GetUInt32() != inRHS.GetUInt32(); }

	/// Convert to uint32
	constexpr uint32		GetUInt32() const														{ return sPlace(r, 0) | sPlace(g, 1) | sPlace(b, 2) | sPlace(a, 3); }

	/// Element access, 0 = red, 1 = green, 2 = blue, 3 = alpha
	inline uint8			operator () (uint inIdx) const											{ JPH_ASSERT(inIdx < 4); return (&r)[inIdx]; }
	inline uint8 &			operator () (uint inIdx)												{ JPH_ASSERT(inIdx < 4); return (&r)[inIdx]; }

	/// Multiply two colors
	inline Color			operator * (const Color &inRHS) const									{ return Color(uint8((uint32(r) * inRHS.r) >> 8), uint8((uint32(g) * inRHS.g) >> 8), uint8((uint32(b) * inRHS.b) >> 8), uint8((uint32(a) * inRHS.a) >> 8)); }

	/// Multiply color with intensity in the range [0, 1]
	inline Color			operator * (float inIntensity) const									{ return Color(uint8(r * inIntensity), uint8(g * inIntensity), uint8(b * inIntensity), a); }

	/// Convert to Vec4 with range [0, 1]
	inline Vec4				ToVec4() const															{ return Vec4(r, g, b, a) / 255.0f; }

	/// Get grayscale intensity of color
	inline uint8			GetIntensity() const													{ return uint8((uint32(r) * 54 + g * 183 + b * 19) >> 8); }

	/// Get a visually distinct color
	static Color			sGetDistinctColor(int inIndex);

	/// Get a color value on the gradient from green through yellow to red
	/// @param inValue Value in the range [0, 1], 0 = green, 0.5 = yellow, 1 = red
	static Color			sGreenRedGradient(float inValue)
	{
		if (inValue < 0.0f)
			return Color::sGreen;
		else if (inValue < 0.5f)
			return Color(uint8(510.0f * inValue), 255, 0);
		else if (inValue < 1.0f)
			return Color(255, uint8(510.0f * (1.0f - inValue)), 0);
		else
			return Color::sRed;
	}

	/// Predefined colors
	static const Color		sBlack;
	static const Color		sDarkRed;
	static const Color		sRed;
	static const Color		sDarkGreen;
	static const Color		sGreen;
	static const Color		sDarkBlue;
	static const Color		sBlue;
	static const Color		sYellow;
	static const Color		sPurple;
	static const Color		sCyan;
	static const Color		sOrange;
	static const Color		sDarkOrange;
	static const Color		sGrey;
	static const Color		sLightGrey;
	static const Color		sWhite;

	// EGP: plain channel members instead of a union of a uint32 and a nameless struct (MSVC C4201).
	// alignas(uint32) keeps the old size, alignment and channel offsets; the byte order of the uint32
	// form is the old union's.
	uint8			r;																		///< Red channel
	uint8			g;																		///< Green channel
	uint8			b;																		///< Blue channel
	uint8			a;																		///< Alpha channel

private:
	/// Shift of channel inIdx (0 = red) within the uint32 form, as the old union laid it out
	static constexpr uint	sShift(uint inIdx)
	{
#ifdef JPH_CPU_BIG_ENDIAN
		return (3 - inIdx) * 8;
#else
		return inIdx * 8;
#endif
	}
	static constexpr uint8	sChannel(uint32 inColor, uint inIdx)										{ return uint8(inColor >> sShift(inIdx)); }
	static constexpr uint32	sPlace(uint8 inChannel, uint inIdx)										{ return uint32(inChannel) << sShift(inIdx); }
};

static_assert(sizeof(Color) == 4 && alignof(Color) == 4, "Color layout changed");
static_assert(offsetof(Color, r) == 0 && offsetof(Color, g) == 1 && offsetof(Color, b) == 2 && offsetof(Color, a) == 3, "Color channel offsets changed");

static_assert(std::is_trivially_default_constructible<Color>() && std::is_trivially_copyable<Color>(), "Is supposed to be a trivial type!");

JPH_NAMESPACE_END
