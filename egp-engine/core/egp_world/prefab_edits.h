#pragma once

#include "document_history.h"

namespace egp::documents {

struct PrefabLocalEdit {
	StableId id;
	std::optional<Vec3> value; // Empty restores inheritance on this instance.
};

struct PrefabChange {
	StableId id;
	Pin pin;
	Property property;
	Vec3 inherited;
};

struct PrefabPreview {
	std::uint64_t revision;
	StableId anchor;
	std::vector<PrefabChange> changes;
};

struct DefinitionImpact {
	StableId id;
	Target target;
	std::optional<Vec3> explicit_value;
	Vec3 before;
	Vec3 after;
};

struct DefinitionPreview {
	std::uint64_t revision;
	DefinitionLocal edit;
	std::vector<DefinitionImpact> instances;
};

// History outlives this editor gesture. Local edits and definition promotions
// are separate commands. Only the latest preview of either kind can commit.
class PrefabEdits {
	History &history;
	std::shared_ptr<const PrefabPreview> pending;
	std::shared_ptr<const DefinitionPreview> definition;

public:
	explicit PrefabEdits(History &owner) : history(owner) {}
	PrefabEdits(const PrefabEdits &) = delete;
	PrefabEdits &operator=(const PrefabEdits &) = delete;

	// Even a rejected replacement invalidates the preceding preview.
	[[nodiscard]] std::shared_ptr<const PrefabPreview> preview_local(std::uint64_t expected, StableId anchor,
			const std::vector<PrefabLocalEdit> &edits);
	[[nodiscard]] bool commit(const std::shared_ptr<const PrefabPreview> &preview);
	[[nodiscard]] bool cancel(const std::shared_ptr<const PrefabPreview> &preview);

	// Every occurrence of this object in the loaded scene, including masked defaults.
	[[nodiscard]] std::shared_ptr<const DefinitionPreview> preview_definition(std::uint64_t expected, StableId source);
	[[nodiscard]] bool commit_definition(const std::shared_ptr<const DefinitionPreview> &preview);
	[[nodiscard]] bool cancel_definition(const std::shared_ptr<const DefinitionPreview> &preview);
};

} // namespace egp::documents
