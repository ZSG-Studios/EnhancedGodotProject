#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace egp::shadow::sample_sites {

inline constexpr std::uint32_t width = 384;
inline constexpr std::uint32_t height = 288;
inline constexpr std::uint32_t window_width = 40;
inline constexpr std::uint32_t window_height = 24;

enum class ExpectedRole { receiver, caster };

struct Site {
	std::uint32_t x;
	std::uint32_t y;
	ExpectedRole expected_role;

	constexpr std::size_t pixel_index() const {
		return static_cast<std::size_t>(y) * width + x;
	}
};

using ReceiverWindow = std::array<Site, window_width * window_height>;

namespace detail {

constexpr ReceiverWindow receiver_window(std::uint32_t left, std::uint32_t top) {
	ReceiverWindow sites{};
	for (std::uint32_t row = 0; row < window_height; ++row) {
		for (std::uint32_t column = 0; column < window_width; ++column) {
			sites[row * window_width + column] = { left + column, top + row, ExpectedRole::receiver };
		}
	}
	return sites;
}

constexpr bool in_bounds(const Site &site) {
	return site.x < width && site.y < height;
}

constexpr bool valid_receiver_window(const ReceiverWindow &sites) {
	for (std::size_t i = 0; i < sites.size(); ++i) {
		const Site &site = sites[i];
		if (!in_bounds(site) || site.expected_role != ExpectedRole::receiver) {
			return false;
		}
		if (i > 0) {
			const std::size_t step = i % window_width == 0 ? width - window_width + 1 : 1;
			if (site.pixel_index() != sites[i - 1].pixel_index() + step) {
				return false;
			}
		}
	}
	return true;
}

} // namespace detail

inline constexpr ReceiverWindow shadow_window = detail::receiver_window(208, 132);
inline constexpr ReceiverWindow lit_window = detail::receiver_window(208, 204);
inline constexpr Site caster_control{ 120, 132, ExpectedRole::caster };

// Triage subset only. The full site set is both windows plus caster_control.
inline constexpr std::array<Site, 3> diagnostic_sites{
	shadow_window.front(), lit_window.front(), caster_control,
};

static_assert(shadow_window.size() == 960 && lit_window.size() == 960);
static_assert(detail::valid_receiver_window(shadow_window));
static_assert(detail::valid_receiver_window(lit_window));
static_assert(detail::in_bounds(caster_control) && caster_control.expected_role == ExpectedRole::caster);

// Strictly ordered windows with disjoint index ranges, and the caster outside both.
static_assert(caster_control.pixel_index() < shadow_window.front().pixel_index());
static_assert(shadow_window.back().pixel_index() < lit_window.front().pixel_index());

static_assert(shadow_window.front().pixel_index() == 50896 && shadow_window.back().pixel_index() == 59767);
static_assert(lit_window.front().pixel_index() == 78544 && lit_window.back().pixel_index() == 87415);
static_assert(caster_control.pixel_index() == 50808);

} // namespace egp::shadow::sample_sites
