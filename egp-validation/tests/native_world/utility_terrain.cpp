#include "utility_terrain_cases.h"
#include "terrain_service_selection_cases.h"
#include "terrain_service_refusal_cases.h"

#include <cstdio>

int main() {
	try {
		const bool sampler = run_utility_terrain_cases();
		const bool selection = run_terrain_service_selection_cases();
		const bool refusal = run_terrain_service_refusal_cases();
		if (!sampler || !selection || !refusal) {
			std::fputs("native_world_utility_terrain: FAIL\n", stderr);
			return 1;
		}
	} catch (...) {
		std::fputs("native_world_utility_terrain: EXCEPTION\n", stderr);
		return 2;
	}
	std::puts("native_world_utility_terrain: PASS");
	return 0;
}
