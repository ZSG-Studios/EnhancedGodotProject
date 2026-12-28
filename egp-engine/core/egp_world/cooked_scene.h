#pragma once

#include "document_history.h"

#include <algorithm>
#include <map>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp::documents {

class CookSelection;

struct CookedNode {
	SceneNodeBinding binding;
	StableId id;
	Member member;
};

// Only cook_entry can publish a product. Copies share immutable storage and
// contain no editor owner, live handles or references into the source draft.
class CookedScene {
public:
	struct Data {
		Pin entry;
		Instance instance;
		StableId root;
		Snapshot scene;
		std::vector<CookedNode> nodes;
		std::vector<SceneTree> trees;
		std::vector<SceneSequence> sequences;
	};

	// Borrowed until the last owner of this Data releases it. Keep the result
	// of cook_entry in a named optional, check it, then keep a CookedScene
	// copy alive for any handoff. Never cache a pointer from a temporary.
	// Moving the product out leaves the optional engaged but get() null.
	const Data *get() const noexcept { return data.get(); }

private:
	friend std::optional<CookedScene> cook_entry(const History &, const CookSelection &);
	explicit CookedScene(Data value) :
			data(std::make_shared<const Data>(std::move(value))) {}

	std::shared_ptr<const Data> data;
};

// Bind the complete assigned selection at the editor's single-writer barrier.
// An already stale request cannot become valid when the cursor advances.
class CookSelection {
public:
	CookSelection(const History &history, std::uint64_t expected_revision, Pin pin, Instance scene,
			Key root_key, StableId stable_root, std::map<Key, StableId> bindings) :
			owner(history.revision() == expected_revision ? history.identity : nullptr),
			revision(expected_revision), entry(pin), instance(scene), root(std::move(root_key)),
			root_id(stable_root), assigned(std::move(bindings)) {}

private:
	friend std::optional<CookedScene> cook_entry(const History &, const CookSelection &);
	friend class SceneCookCache;
	bool current(const History &history) const {
		return owner == history.identity && revision == history.revision();
	}

	std::shared_ptr<const int> owner;
	std::uint64_t revision;
	Pin entry;
	Instance instance;
	Key root;
	StableId root_id;
	std::map<Key, StableId> assigned;
};

[[nodiscard]] inline std::optional<CookedScene> cook_entry(const History &history, const CookSelection &selection) {
	if (!selection.current(history)) {
		return std::nullopt;
	}
	const Draft &draft = history.current();
	const Scene &source = draft.scene();
	if (!source.roles || source.entry.doc != selection.entry.doc || source.entry.revision != selection.entry.revision ||
			source.instance != selection.instance || source.roles->nodes.size() != selection.assigned.size()) {
		return std::nullopt;
	}

	// Draft expansion validates role uniqueness, tree links and the task DAG.
	// Activation additionally rejects unresolved edits and supplies ID-sorted rows.
	auto snapshot = draft.activation_snapshot();
	if (!snapshot) {
		return std::nullopt;
	}
	const SceneRoles &roles = *source.roles;
	std::vector<CookedNode> nodes;
	nodes.reserve(roles.nodes.size());
	for (const auto &binding : roles.nodes) {
		const auto expected = selection.assigned.find(binding.key);
		const auto id = draft.id(binding.key);
		if (!id || expected == selection.assigned.end() || expected->second != *id) {
			return std::nullopt;
		}
		const auto member = draft.member(*id);
		const auto row = std::lower_bound(snapshot->begin(), snapshot->end(), *id,
				[](const Record &record, StableId value) { return record.id < value; });
		if (!member || member->owner != source.instance || member->placed_root != selection.root_id ||
				row == snapshot->end() || row->id != *id) {
			return std::nullopt;
		}
		if (binding.role == SceneNodeRole::scene_root &&
				(*id != selection.root_id || row->parent || binding.key < selection.root || selection.root < binding.key)) {
			return std::nullopt;
		}
		nodes.push_back({ binding, *id, *member });
	}
	return CookedScene({ source.entry, source.instance, selection.root_id, std::move(*snapshot),
			std::move(nodes), roles.trees, roles.sequences });
}

} // namespace egp::documents
