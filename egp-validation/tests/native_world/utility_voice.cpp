// Explicit numeric-buffer lifecycle trial only; no device or external input.
#include "utility_voice_cases.h"
#include <cstdio>

int main() {
    try {
        if (!egp::test::utility_voice_cases()) {
            std::fputs("utility_voice: FAIL\n", stderr);
            return 1;
        }
        if (std::puts("utility_voice: PASS") == EOF ||
                std::fflush(stdout) != 0) {
            return 3;
        }
        return 0;
    } catch (...) {
        std::fputs("utility_voice: EXCEPTION\n", stderr);
        return 2;
    }
}
