#include "editor_data_owner.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <iterator>

namespace {

using egp::data::EditorDataDecision;
using egp::data::EditorDataObservation;
using egp::data::EditorDataOwner;
using egp::data::EditorDataStatus;

bool hidden(const EditorDataObservation &view) {
	static_assert(sizeof(view.bytes) == 512);
	return view.status == EditorDataStatus::Refused && view.acquisitions == 0 &&
			view.releases == 0 && view.size == 0 &&
			std::all_of(std::begin(view.bytes), std::end(view.bytes), [](char byte) { return byte == '\0'; });
}

bool remains_closed(EditorDataOwner &owner, const char *stage) {
	if (owner.start() != EditorDataStatus::Refused || !hidden(owner.observe())) {
		std::fprintf(stderr, "editor_data_refusal: FAIL (%s, retry)\n", stage);
		return false;
	}
	if (owner.finish(EditorDataDecision::Publish) != EditorDataStatus::Refused || !hidden(owner.observe())) {
		std::fprintf(stderr, "editor_data_refusal: FAIL (%s, publish)\n", stage);
		return false;
	}
	if (owner.finish(EditorDataDecision::Abort) != EditorDataStatus::Refused || !hidden(owner.observe())) {
		std::fprintf(stderr, "editor_data_refusal: FAIL (%s, abort)\n", stage);
		return false;
	}
	return true;
}

bool refusal_trial() {
	EditorDataOwner owner;
	if (!hidden(owner.observe())) {
		std::fprintf(stderr, "editor_data_refusal: FAIL (cold observation)\n");
		return false;
	}
	if (owner.start() != EditorDataStatus::Failed || !hidden(owner.observe())) {
		std::fprintf(stderr, "editor_data_refusal: FAIL (initial acquisition)\n");
		return false;
	}
	// A caller stop would mask a failure to close the attempt during start.
	if (!remains_closed(owner, "before stop")) {
		return false;
	}
	owner.stop();
	if (!hidden(owner.observe())) {
		std::fprintf(stderr, "editor_data_refusal: FAIL (first stop)\n");
		return false;
	}
	owner.stop();
	if (!hidden(owner.observe())) {
		std::fprintf(stderr, "editor_data_refusal: FAIL (second stop)\n");
		return false;
	}
	return remains_closed(owner, "after repeated stop");
}

} // namespace

int main() {
	if (!refusal_trial()) {
		return EXIT_FAILURE;
	}
	std::puts("editor_data_refusal: PASS");
	return EXIT_SUCCESS;
}
