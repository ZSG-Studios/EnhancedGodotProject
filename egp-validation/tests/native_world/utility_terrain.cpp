#include "utility_terrain_cases.h"

#include <cstdio>

int main() {
	try {
		if (!run_utility_terrain_cases()) {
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
