#include "editor_data_owner.h"

#include "authoring_image.h"
#include "authoring_json_writer.h"
#include "lifecycle.h"

#include <cstring>
#include <new>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace egp::data {

namespace {

documents::AuthoringImage builtin_document() {
	using namespace documents;
	const Pin pin{ Doc{ 31 }, 4 };
	const Instance instance{ 9 };
	const Object root{ 40 }, player{ 7 };
	AuthoringImage image;
	image.scene = Scene{ pin, instance, { { pin, {
		{ root, {}, { 2, 0, 0 }, "Game" },
		{ player, root, { 0, 3, 0 }, "Player" },
	}, {} } } };
	image.revision = 1;
	image.high_water = 100;
	image.bindings = { { { instance, {}, player }, 19 }, { { instance, {}, root }, 71 } };
#if defined(EGP_TEST_EDITOR_DATA_V2_WITHOUT_ROLES)
	image.version = 2;
#endif
	return image;
}

} // namespace

struct EditorDataOwner::Impl {
	std::optional<std::string> document;
	// Destroy the graph before its callback storage.
	Lifecycle lifecycle;

	explicit Impl(EditorDataOwner &owner) :
			lifecycle(std::vector<Lifecycle::Service>{ { "egp_data", {}, [this, &owner] {
				auto text = write_authoring_json(builtin_document());
				if (!text || text->empty() || text->size() > sizeof(EditorDataObservation::bytes)) {
					return false;
				}
				document.emplace(std::move(*text));
				++owner.acquisitions;
				return true;
			}, [this, &owner]() noexcept {
				document.reset();
				++owner.releases;
			} } }) {}
};

EditorDataOwner::~EditorDataOwner() noexcept {
	stop();
}

EditorDataStatus EditorDataOwner::start() noexcept {
	if (attempted) {
		return EditorDataStatus::Refused;
	}
	attempted = true;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		impl = new (std::nothrow) Impl(*this);
		if (impl && impl->lifecycle.start()) {
			phase = EditorDataStatus::Acquired;
			return phase;
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// Construction and registration can allocate before Lifecycle::start.
	}
#endif
	stop();
	return EditorDataStatus::Failed;
}

EditorDataStatus EditorDataOwner::finish(EditorDataDecision decision) noexcept {
	if (phase != EditorDataStatus::Acquired) {
		return EditorDataStatus::Refused;
	}
	if (decision != EditorDataDecision::Publish) {
		stop();
		return EditorDataStatus::Failed;
	}
	phase = EditorDataStatus::Ready;
	return phase;
}

EditorDataObservation EditorDataOwner::observe() const noexcept {
	EditorDataObservation result;
	result.acquisitions = acquisitions;
	result.releases = releases;
	if (phase == EditorDataStatus::Ready) {
		const auto &text = *impl->document;
		result.size = static_cast<std::uint32_t>(text.size());
		std::memcpy(result.bytes, text.data(), text.size());
		result.status = phase;
	}
	return result;
}

void EditorDataOwner::stop() noexcept {
	attempted = true;
	phase = EditorDataStatus::Refused;
	if (impl) {
		impl->lifecycle.stop();
		delete impl;
		impl = nullptr;
	}
}

} // namespace egp::data
