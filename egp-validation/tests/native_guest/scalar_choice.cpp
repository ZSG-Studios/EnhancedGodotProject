// Standalone trusted typed fixture only; no guest/runtime or product entrypoint.
#include "scalar_choice_cases.h"
#include <cstdio>

int main() {
    try {
        if (!egp::guest::scalar::test::scalar_choice_cases()) {
            std::fputs("native_guest_scalar_choice: FAIL\n", stderr);
            return 1;
        }
        if (std::puts("native_guest_scalar_choice: PASS") == EOF ||
                std::fflush(stdout) != 0) {
            return 3;
        }
        return 0;
    } catch (...) {
        std::fputs("native_guest_scalar_choice: EXCEPTION\n", stderr);
        return 2;
    }
}
