#pragma once

#include "cooked_scene.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <memory>
#include <optional>
#include <utility>

namespace egp::documents {

// One editor coordinator at the same single-writer barrier as cook_entry.
// The stored selection owns an identity token, never a History or Draft.
class SceneCookCache {
public:
	enum class Outcome { Refused, Produced, Hit };

	struct Result {
		Outcome outcome = Outcome::Refused;
		std::optional<CookedScene> product{};
	};

	// Private in-memory producer and output contract, independent of the
	// authoring image version. Bump when cook semantics or Data change.
	static constexpr std::uint32_t producer_version = 1;
	static constexpr std::uint32_t schema_version = 1;

	[[nodiscard]] std::uint64_t producer_calls() const noexcept { return calls; }

	[[nodiscard]] Result cook(const History &history, const CookSelection &selection) {
		if (!selection.current(history)) {
			return {};
		}
		if (resident && resident->producer == &cook_entry && resident->version == producer_version &&
				resident->schema == schema_version && same_selection(resident->selection, selection) &&
				same_source(history.current(), *resident->product.get())) {
			return { Outcome::Hit, resident->product };
		}
		if (calls == (std::numeric_limits<std::uint64_t>::max)()) {
			return {};
		}

		++calls;
		auto product = cook_entry(history, selection);
		if (!product || !product->get()) {
			return {};
		}
		// Complete the potentially allocating selection copy before eviction.
		auto candidate = std::make_unique<const Entry>(selection, *product);
		resident.swap(candidate);
		return { Outcome::Produced, std::move(product) };
	}

private:
	struct Entry {
		decltype(&cook_entry) producer = &cook_entry;
		std::uint32_t version = producer_version;
		std::uint32_t schema = schema_version;
		CookSelection selection;
		CookedScene product;

		Entry(const CookSelection &request, const CookedScene &scene) :
				selection(request), product(scene) {}
	};

	static bool same_key(const Key &a, const Key &b) {
		return !(a < b) && !(b < a);
	}

	static bool same_selection(const CookSelection &a, const CookSelection &b) {
		return a.owner == b.owner && a.revision == b.revision &&
				a.entry.doc == b.entry.doc && a.entry.revision == b.entry.revision &&
				a.instance == b.instance && a.root_id == b.root_id && same_key(a.root, b.root) &&
				std::equal(a.assigned.begin(), a.assigned.end(), b.assigned.begin(), b.assigned.end(),
						[](const auto &left, const auto &right) {
							return left.second == right.second && same_key(left.first, right.first);
						});
	}

	// cook_entry copies every resolved input into immutable Data. Use that
	// independent snapshot as the witness, since a moved-in Scene can still
	// have caller-held aliases to its role vectors at the same revision.
	static bool same_source(const Draft &draft, const CookedScene::Data &saved) {
		const Scene &source = draft.scene();
		if (!source.roles || source.entry.doc != saved.entry.doc || source.entry.revision != saved.entry.revision ||
				source.instance != saved.instance || source.roles->nodes.size() != saved.nodes.size()) {
			return false;
		}
		const auto &roles = *source.roles;
		const auto same_task = [](const auto &a, const auto &b) {
			return a.identity == b.identity && a.child_ids == b.child_ids && a.override_names == b.override_names;
		};
		const auto same_tree = [&](const SceneTree &a, const SceneTree &b) {
			return a.root_task == b.root_task && same_task(a, b);
		};
		if (!std::equal(roles.trees.begin(), roles.trees.end(), saved.trees.begin(), saved.trees.end(), same_tree) ||
				!std::equal(roles.sequences.begin(), roles.sequences.end(),
						saved.sequences.begin(), saved.sequences.end(), same_task)) {
			return false;
		}

		// The matching selection already fixes the root and complete assignment
		// map. Recheck the live resolution of each ordered role against the
		// values accepted by the original cook, including its placement.
		for (std::size_t i = 0; i < saved.nodes.size(); ++i) {
			const auto &binding = roles.nodes[i];
			const auto &node = saved.nodes[i];
			if (!same_key(binding.key, node.binding.key) || binding.identity != node.binding.identity ||
					binding.role != node.binding.role || binding.behavior_tree != node.binding.behavior_tree ||
					draft.id(binding.key) != node.id) {
				return false;
			}
			const auto member = draft.member(node.id);
			if (!member || member->owner != node.member.owner || member->placed_root != node.member.placed_root ||
					member->cell != node.member.cell || member->order != node.member.order) {
				return false;
			}
		}
		// Includes unassigned rows and the activation/conflict gate.
		return draft.matches_activation(saved.scene);
	}

	std::unique_ptr<const Entry> resident;
	std::uint64_t calls = 0;
};

} // namespace egp::documents
