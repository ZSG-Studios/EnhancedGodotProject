#include "editor_data_consumer_cases.h"

#include <cstdio>

int main() {
	try {
		if (!::run_editor_data_consumer_cases()) {
			return 1;
		}
	} catch (...) {
		return 2;
	}

	if (std::puts("editor_data_current: PASS") == EOF || std::fflush(stdout) != 0) {
		return 3;
	}
	return 0;
}
