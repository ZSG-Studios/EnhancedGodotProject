#include "storage_workload_cases.h"
#include "document_migration_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_authoring_storage: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_authoring_storage: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool storage_workload_passed = run_suite("storage_workload", ::run_storage_workload_cases);
	const bool document_migration_passed = run_suite("document_migration", ::run_document_migration_cases);

	return storage_workload_passed && document_migration_passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
