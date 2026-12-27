#pragma once

#include <cstdint>

namespace egp::data {

enum class EditorDataStatus : std::uint32_t { Refused, Acquired, Ready, Failed };
enum class EditorDataDecision : std::uint32_t { Abort, Publish };

// Private, in-memory observation. Only bytes [0, size) are part of the document.
struct EditorDataObservation {
	EditorDataStatus status = EditorDataStatus::Refused;
	std::uint32_t acquisitions = 0;
	std::uint32_t releases = 0;
	std::uint32_t size = 0;
	char bytes[512]{};
};

// One coordinator and one startup attempt. Resolve the remaining startup
// prerequisites before publishing. Abort and stop use the same release path.
class EditorDataOwner {
	struct Impl;
	Impl *impl = nullptr;
	EditorDataStatus phase = EditorDataStatus::Refused;
	std::uint32_t acquisitions = 0;
	std::uint32_t releases = 0;
	bool attempted = false;

public:
	EditorDataOwner() noexcept = default;
	~EditorDataOwner() noexcept;
	EditorDataOwner(const EditorDataOwner &) = delete;
	EditorDataOwner &operator=(const EditorDataOwner &) = delete;

	[[nodiscard]] EditorDataStatus start() noexcept;
	[[nodiscard]] EditorDataStatus finish(EditorDataDecision decision) noexcept;
	[[nodiscard]] EditorDataObservation observe() const noexcept;
	void stop() noexcept;
};

} // namespace egp::data
