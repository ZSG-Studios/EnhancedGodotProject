#pragma once

#include "forward_shadow_sample_sites.h"

#include <span>

namespace egp::shadow::sample_sites_cases {

using sample_sites::ExpectedRole;
using sample_sites::Site;

struct Window {
	std::uint32_t top;
	std::size_t first_index;
	std::size_t last_index;
	std::size_t first_offset;
	std::size_t last_offset;
};

// Independent literal witnesses from the authored sample map.
inline constexpr Window shadow{ 132, 50896, 59767, 203584, 239068 };
inline constexpr Window lit{ 204, 78544, 87415, 314176, 349660 };

constexpr bool matches_site(const Site &site, std::uint32_t x, std::uint32_t y,
		ExpectedRole role, std::size_t index, std::size_t offset) {
	return site.x == x && site.y == y && site.expected_role == role &&
			site.pixel_index() == index && 4 * site.pixel_index() == offset;
}

constexpr bool matches_window(std::span<const Site> sites, const Window &window) {
	if (sites.size() != 960 ||
			!matches_site(sites.front(), 208, window.top, ExpectedRole::receiver, window.first_index, window.first_offset) ||
			!matches_site(sites.back(), 247, window.top + 23, ExpectedRole::receiver, window.last_index, window.last_offset)) {
		return false;
	}
	for (std::uint32_t row = 0; row < 24; ++row) {
		for (std::uint32_t column = 0; column < 40; ++column) {
			const Site &site = sites[40 * row + column];
			if (!matches_site(site, 208 + column, window.top + row, ExpectedRole::receiver,
						window.first_index + 384 * row + column,
						window.first_offset + 1536 * row + 4 * column)) {
				return false;
			}
		}
	}
	return true;
}

constexpr bool matches_caster(const Site &site) {
	return matches_site(site, 120, 132, ExpectedRole::caster, 50808, 203232);
}

constexpr bool complete(std::span<const Site> shadow_sites, std::span<const Site> lit_sites, const Site &caster) {
	return shadow_sites.size() + lit_sites.size() + 1 == 1921 &&
			matches_window(shadow_sites, shadow) && matches_window(lit_sites, lit) && matches_caster(caster) &&
			caster.pixel_index() < shadow_sites.front().pixel_index() &&
			shadow_sites.back().pixel_index() < lit_sites.front().pixel_index();
}

constexpr bool diagnostic_is_only_a_subset(std::span<const Site> sites) {
	return sites.size() == 3 &&
			matches_site(sites[0], 208, 132, ExpectedRole::receiver, 50896, 203584) &&
			matches_site(sites[1], 208, 204, ExpectedRole::receiver, 78544, 314176) &&
			matches_caster(sites[2]) &&
			!complete(sites.first(1), sites.subspan(1, 1), sites[2]);
}

constexpr bool run() {
	const std::span<const Site> shadow_sites = sample_sites::shadow_window;
	const std::span<const Site> lit_sites = sample_sites::lit_window;
	const Site &caster = sample_sites::caster_control;
	return sample_sites::width == 384 && sample_sites::height == 288 &&
			sample_sites::window_width == 40 && sample_sites::window_height == 24 &&
			complete(shadow_sites, lit_sites, caster) &&
			diagnostic_is_only_a_subset(sample_sites::diagnostic_sites) &&
			!complete(shadow_sites.first(959), lit_sites, caster) &&
			!complete(shadow_sites, lit_sites.subspan(1), caster) &&
			!complete(lit_sites, shadow_sites, caster) &&
			!complete(shadow_sites, lit_sites, shadow_sites.front());
}

static_assert(run());

} // namespace egp::shadow::sample_sites_cases

inline bool run_forward_shadow_sample_sites_cases() {
	return egp::shadow::sample_sites_cases::run();
}
