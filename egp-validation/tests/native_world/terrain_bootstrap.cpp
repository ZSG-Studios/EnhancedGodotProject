#include "terrain_bootstrap_cases.h"

#include <cstdio>

int main() {
	try {
		if (!::run_terrain_bootstrap_cases()) {
			std::fputs("native_world_terrain_bootstrap: FAIL\n", stderr);
			return 1;
		}
	} catch (...) {
		std::fputs("native_world_terrain_bootstrap: EXCEPTION\n", stderr);
		return 2;
	}
	std::puts("native_world_terrain_bootstrap: PASS");
	return 0;
}
