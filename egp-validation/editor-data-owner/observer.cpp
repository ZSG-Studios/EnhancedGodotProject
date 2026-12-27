#include "editor_data_owner.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <iterator>
#include <string_view>

namespace {

using egp::data::EditorDataDecision;
using egp::data::EditorDataObservation;
using egp::data::EditorDataOwner;
using egp::data::EditorDataStatus;

constexpr std::string_view expected =
		R"({"version":1,"scene":{"entry":{"doc":31,"revision":4},"instance":9,"definitions":[{"pin":{"doc":31,"revision":4},"nodes":[)"
		R"({"id":40,"local":{"x":2,"y":0,"z":0},"label":"Game"},{"id":7,"parent":40,"local":{"x":0,"y":3,"z":0},"label":"Player"}],)"
		R"("placements":[]}]},"revision":1,"high_water":100,"bindings":[{"key":{"scene":9,"path":[],"object":7},"id":19},)"
		R"({"key":{"scene":9,"path":[],"object":40},"id":71}],"overrides":[],"retained":[]})";
static_assert(expected.size() == 432, "The v1 oracle has exactly 432 document bytes");

bool check(bool passed, const char *stage) {
	if (!passed) {
		std::fprintf(stderr, "editor_data_owner: FAIL (%s)\n", stage);
	}
	return passed;
}

bool hidden(const EditorDataObservation &view, std::uint32_t acquired, std::uint32_t released) {
	return view.status == EditorDataStatus::Refused && view.acquisitions == acquired &&
			view.releases == released && view.size == 0 &&
			std::all_of(std::begin(view.bytes), std::end(view.bytes), [](char byte) { return byte == '\0'; });
}

bool published(const EditorDataObservation &view) {
	return view.status == EditorDataStatus::Ready && view.acquisitions == 1 &&
			view.releases == 0 && view.size == expected.size() &&
			std::string_view(view.bytes, view.size) == expected;
}

bool closed(EditorDataOwner &owner, std::uint32_t count) {
	owner.stop();
	if (!check(hidden(owner.observe(), count, count), "stop hides bytes and balances cleanup")) {
		return false;
	}
	owner.stop();
	if (!check(hidden(owner.observe(), count, count), "repeated stop preserves cleanup counts")) {
		return false;
	}
	const auto start = owner.start();
	const auto publish = owner.finish(EditorDataDecision::Publish);
	const auto abort = owner.finish(EditorDataDecision::Abort);
	return check(start == EditorDataStatus::Refused && publish == EditorDataStatus::Refused &&
					abort == EditorDataStatus::Refused && hidden(owner.observe(), count, count),
			"closed owner refuses startup and both finish decisions");
}

bool publication_trial() {
	EditorDataObservation retained;
	{
		EditorDataOwner owner;
		if (!check(hidden(owner.observe(), 0, 0), "before start") ||
				!check(owner.finish(EditorDataDecision::Publish) == EditorDataStatus::Refused &&
								hidden(owner.observe(), 0, 0),
						"finish before start") ||
				!check(owner.start() == EditorDataStatus::Acquired && hidden(owner.observe(), 1, 0),
						"acquisition remains hidden") ||
				!check(owner.start() == EditorDataStatus::Refused && hidden(owner.observe(), 1, 0),
						"duplicate start while acquired") ||
				!check(owner.finish(EditorDataDecision::Publish) == EditorDataStatus::Ready, "publish acquired data")) {
			return false;
		}

		auto first = owner.observe();
		if (!check(published(first), "first ready copy")) {
			return false;
		}
		first.bytes[0] = '!';
		retained = owner.observe();
		if (!check(published(retained), "second ready copy is independent") ||
				!check(owner.start() == EditorDataStatus::Refused && published(owner.observe()),
						"duplicate start while ready") ||
				!check(owner.finish(EditorDataDecision::Publish) == EditorDataStatus::Refused &&
								published(owner.observe()),
						"duplicate publish preserves readiness") ||
				!check(owner.finish(EditorDataDecision::Abort) == EditorDataStatus::Refused &&
								published(owner.observe()),
						"abort after publish preserves readiness") ||
				!closed(owner, 1) ||
				!check(published(retained), "retained bytes and counts survive stop")) {
			return false;
		}
	}
	return check(published(retained), "retained bytes and counts survive destruction");
}

bool abort_trial() {
	EditorDataOwner owner;
	if (!check(hidden(owner.observe(), 0, 0), "fresh abort owner starts cold") ||
			!check(owner.start() == EditorDataStatus::Acquired && hidden(owner.observe(), 1, 0),
					"abort trial acquires without publishing") ||
			!check(owner.finish(EditorDataDecision::Abort) == EditorDataStatus::Failed &&
							hidden(owner.observe(), 1, 1),
					"abort hides output and immediately releases")) {
		return false;
	}
	return closed(owner, 1);
}

bool fresh_owner_trial() {
	EditorDataOwner cold;
	if (!closed(cold, 0)) {
		return false;
	}
	EditorDataObservation copy;
	{
		EditorDataOwner fresh;
		if (!check(hidden(fresh.observe(), 0, 0), "fresh owner starts with independent counts") ||
				!check(fresh.start() == EditorDataStatus::Acquired && hidden(fresh.observe(), 1, 0),
						"fresh owner acquires independently") ||
				!check(fresh.finish(EditorDataDecision::Publish) == EditorDataStatus::Ready, "fresh owner publishes")) {
			return false;
		}
		{
			EditorDataOwner acquired;
			if (!check(acquired.start() == EditorDataStatus::Acquired && hidden(acquired.observe(), 1, 0),
						"independent owner remains hidden before acquired destruction")) {
				return false;
			}
		}
		copy = fresh.observe();
		if (!check(published(copy) && hidden(cold.observe(), 0, 0), "fresh data leaves closed owner unchanged")) {
			return false;
		}
	}
	return check(published(copy), "fresh ready copy survives owner destruction");
}

} // namespace

int main() {
	const bool publication = publication_trial();
	const bool abort = abort_trial();
	const bool fresh = fresh_owner_trial();
	if (!publication || !abort || !fresh) {
		return EXIT_FAILURE;
	}
	std::puts("editor_data_owner: PASS");
	return EXIT_SUCCESS;
}
