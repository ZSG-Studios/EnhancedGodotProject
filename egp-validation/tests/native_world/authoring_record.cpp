#include "authoring_record_cases.h"
#include "authoring_json_writer_cases.h"
#include "scene_export_cases.h"
#include "scene_role_record_cases.h"
#include "scene_role_versions_cases.h"
#include "scene_role_writer_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_record: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_record: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool authoring_record_passed = run_suite("authoring_record", ::run_authoring_record_cases);
	const bool authoring_json_writer_passed = run_suite("authoring_json_writer", ::run_authoring_json_writer_cases);
	const bool scene_export_passed = run_suite("scene_export", ::run_scene_export_cases);
	const bool scene_role_record_passed = run_suite("scene_role_record", ::run_scene_role_record_cases);
	const bool scene_role_versions_passed = run_suite("scene_role_versions", ::run_scene_role_versions_cases);
	const bool scene_role_writer_passed = run_suite("scene_role_writer", ::run_scene_role_writer_cases);

	return authoring_record_passed && authoring_json_writer_passed && scene_export_passed &&
			scene_role_record_passed && scene_role_versions_passed && scene_role_writer_passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
