#include "terrain_regeneration_cases.h"

#include <cstdio>

int main() {
	try {
		if (!::run_terrain_regeneration_cases()) {
			std::fputs("native_world_terrain_regeneration: FAIL\n", stderr);
			return 1;
		}
	} catch (...) {
		std::fputs("native_world_terrain_regeneration: EXCEPTION\n", stderr);
		return 2;
	}
	std::puts("native_world_terrain_regeneration: PASS");
	return 0;
}
