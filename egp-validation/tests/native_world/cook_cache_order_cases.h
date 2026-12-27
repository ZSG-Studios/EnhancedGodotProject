#pragma once

#include "cooked_scene_cases.h"
#include "core/egp_world/scene_cook_cache.h"

#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace egp::native_world_test::cook_cache_order_cases {

using namespace documents;
namespace nested = cooked_scene_cases;
namespace images = authoring_image_cases;

inline bool same_product(const CookedScene::Data &a, const CookedScene::Data &b) {
	if (!images::same_pin(a.entry, b.entry) || a.instance != b.instance || a.root != b.root ||
			a.scene != b.scene || a.nodes.size() != b.nodes.size()) {
		return false;
	}
	SceneRoles left{ {}, a.trees, a.sequences }, right{ {}, b.trees, b.sequences };
	for (std::size_t i = 0; i < a.nodes.size(); ++i) {
		const auto &x = a.nodes[i];
		const auto &y = b.nodes[i];
		if (x.id != y.id || x.member.owner != y.member.owner || x.member.placed_root != y.member.placed_root ||
				x.member.cell != y.member.cell || x.member.order != y.member.order) {
			return false;
		}
		left.nodes.push_back(x.binding);
		right.nodes.push_back(y.binding);
	}
	return images::same_roles(left, right);
}

inline bool exercise() {
	auto input = nested::author();
	if (!input || !input->scene.roles || input->scene.roles->trees.size() != 1) {
		return false;
	}
	// Vector element addresses survive the moves into Draft and History.
	// Never borrow the moved-from vector or change the History cursor.
	auto *tree = std::addressof(input->scene.roles->trees.front());
	auto draft = Draft::rehydrate(std::move(input->scene),
			{ { nested::root, 71 }, { nested::unassigned, 83 }, { nested::actor, 19 } }, {}, 100);
	if (!draft) {
		return false;
	}
	History history(std::move(*draft));
	const auto &roles = history.current().scene().roles;
	const std::vector<std::string> original{ "right", "left" }, reversed{ "left", "right" };
	if (!roles || roles->trees.size() != 1 || std::addressof(roles->trees.front()) != tree ||
			tree->child_ids != original) {
		return false;
	}
	const auto revision = history.revision();
	const auto select = [&] {
		return CookSelection(history, revision, nested::entry, nested::instance, nested::root, 71,
				{ { nested::root, 71 }, { nested::actor, 19 } });
	};
	using Outcome = SceneCookCache::Outcome;
	SceneCookCache cache;
	const auto first = cache.cook(history, select());
	if (first.outcome != Outcome::Produced || cache.producer_calls() != 1 || !first.product || !first.product->get()) {
		return false;
	}
	const auto &before = *first.product->get();
	const auto warm = cache.cook(history, select());
	if (before.trees.size() != 1 || before.trees.front().child_ids != original ||
			warm.outcome != Outcome::Hit || !warm.product || warm.product->get() != &before || cache.producer_calls() != 1) {
		return false;
	}

	std::swap(tree->child_ids[0], tree->child_ids[1]);
	const auto request = select();
	const auto oracle = cook_entry(history, request);
	if (history.revision() != revision || history.current().activation_snapshot() != before.scene ||
			!oracle || !oracle->get() || oracle->get()->scene != before.scene ||
			oracle->get()->trees.size() != 1 || oracle->get()->trees.front().child_ids != reversed) {
		return false;
	}
	const auto refreshed = cache.cook(history, request);
	if (refreshed.outcome != Outcome::Produced || cache.producer_calls() != 2 ||
			!refreshed.product || !refreshed.product->get() || refreshed.product->get() == &before ||
			!same_product(*refreshed.product->get(), *oracle->get())) {
		return false;
	}
	const auto repeat = cache.cook(history, select());
	return repeat.outcome == Outcome::Hit && repeat.product && repeat.product->get() == refreshed.product->get() &&
			cache.producer_calls() == 2 && before.trees.front().child_ids == original &&
			refreshed.product->get()->trees.front().child_ids == reversed;
}

} // namespace egp::native_world_test::cook_cache_order_cases

inline bool run_cook_cache_order_cases() {
	return egp::native_world_test::cook_cache_order_cases::exercise();
}
