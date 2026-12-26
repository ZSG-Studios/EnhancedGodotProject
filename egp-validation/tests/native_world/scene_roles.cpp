#include "scene_role_cases.h"

#include <cstdlib>
#include <iostream>

int main() {
	try {
		if (!::run_scene_role_cases()) {
			std::cerr << "native_world_scene_roles: scene_role: FAIL\n";
			return EXIT_FAILURE;
		}
	} catch (...) {
		std::cerr << "native_world_scene_roles: scene_role: FAIL (unexpected exception)\n";
		return EXIT_FAILURE;
	}

	std::cout << "native_world_scene_roles: scene_role: PASS\n";
	return EXIT_SUCCESS;
}
