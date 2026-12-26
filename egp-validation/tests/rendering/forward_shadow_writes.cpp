#include "forward_shadow_writes_cases.h"
#include "forward_shadow_labels_cases.h"
#include "forward_shadow_transfer_cases.h"
#include "forward_shadow_frame_cases.h"
#include "forward_shadow_coverage_cases.h"
#include "forward_shadow_sample_sites_cases.h"
#include "forward_shadow_prepass_cases.h"
#include "forward_shadow_covered_frame_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *marker, bool (*run_cases)()) {
	try {
		if (!run_cases()) {
			std::cerr << marker << ": FAIL\n";
			return false;
		}
	} catch (...) {
		std::cerr << marker << ": FAIL (unexpected exception)\n";
		return false;
	}

	std::cout << marker << ": PASS\n";
	return true;
}

} // namespace

int main() {
	const bool writes_passed = run_suite("forward_shadow_writes_cpu", ::run_forward_shadow_writes_cases);
	const bool labels_passed = run_suite("forward_shadow_labels_cpu", ::run_forward_shadow_labels_cases);
	const bool transfer_passed = run_suite("forward_shadow_transfer_cpu", ::run_forward_shadow_transfer_cases);
	const bool frame_passed = run_suite("forward_shadow_frame_cpu", ::run_forward_shadow_frame_cases);
	const bool coverage_passed = run_suite("forward_shadow_coverage_cpu", ::run_forward_shadow_coverage_cases);
	const bool sample_sites_passed = run_suite("forward_shadow_sample_sites_cpu", ::run_forward_shadow_sample_sites_cases);
	const bool prepass_passed = run_suite("forward_shadow_prepass_cpu", ::run_forward_shadow_prepass_cases);
	const bool covered_frame_passed = run_suite("forward_shadow_covered_frame_cpu", ::run_forward_shadow_covered_frame_cases);
	return writes_passed && labels_passed && transfer_passed && frame_passed &&
			coverage_passed && sample_sites_passed && prepass_passed && covered_frame_passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
