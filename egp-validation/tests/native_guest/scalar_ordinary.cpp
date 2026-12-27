// Direct pure typed conformance only; no guest runtime or external input.
#include "scalar_ordinary_cases.h"
#include <cstdio>

int main() {
    try {
        if (!egp::guest::scalar::test::scalar_ordinary_cases()) {
            std::fputs("native_guest_scalar_ordinary: FAIL\n", stderr);
            return 1;
        }
        if (std::puts("native_guest_scalar_ordinary: PASS") == EOF ||
                std::fflush(stdout) != 0) {
            return 3;
        }
        return 0;
    } catch (...) {
        std::fputs("native_guest_scalar_ordinary: EXCEPTION\n", stderr);
        return 2;
    }
}
