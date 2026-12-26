#include "forward_shadow_context_cases.h"
#include "forward_shadow_material_cases.h"

#include <cstdio>
#include <cstdlib>

#if !defined(TESTS_ENABLED) || !defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)
// These declarations conflict with the corresponding fixture declarations
// if either header exposes its private interface in this configuration.
namespace run_forward_shadow_context_cases {}
namespace run_forward_shadow_material_cases {}
namespace egp::shadow {
struct context_cases;
struct material_cases;
}
namespace RendererSceneRenderImplementation {
struct ShadowValidation;
}
#endif

int main() {
#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)
	const bool context_passed = ::run_forward_shadow_context_cases();
	if (context_passed) {
		std::puts("forward_shadow_context: PASS");
	} else {
		std::fputs("forward_shadow_context: FAIL\n", stderr);
	}

	const bool material_passed = ::run_forward_shadow_material_cases();
	if (material_passed) {
		std::puts("forward_shadow_material: PASS");
	} else {
		std::fputs("forward_shadow_material: FAIL\n", stderr);
	}
	return context_passed && material_passed ? EXIT_SUCCESS : EXIT_FAILURE;
#else
	std::puts("forward_shadow_context: GUARD_EXCLUDED");
	std::puts("forward_shadow_material: GUARD_EXCLUDED");
	return EXIT_SUCCESS;
#endif
}
