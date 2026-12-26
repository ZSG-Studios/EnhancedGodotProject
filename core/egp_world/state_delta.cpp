#include "state_delta.h"

#include <algorithm>
#include <iterator>
#include <stdexcept>
#include <utility>

namespace egp {
namespace {

void diff_tags(const std::optional<TagSnapshot> &before, const std::optional<TagSnapshot> &after,
		StateDelta &result) {
	result.before_tags_configured = before.has_value();
	result.after_tags_configured = after.has_value();
	const bool reset = result.records.reset();
	std::size_t i = 0, j = 0;
	while ((before && i < before->size()) || (after && j < after->size())) {
		const auto *old = before && i < before->size() ? &(*before)[i] : nullptr;
		const auto *now = after && j < after->size() ? &(*after)[j] : nullptr;
		if (!now || (old && old->tag < now->tag)) {
			result.tags.push_back({ old->tag, true, false, {}, old->members });
			++i;
		} else if (!old || now->tag < old->tag) {
			result.tags.push_back({ now->tag, false, true, now->members, {} });
			++j;
		} else {
			if (reset) {
				// Even equal stable IDs refer to different live owners.
				result.tags.push_back({ now->tag, true, true, now->members, old->members });
			} else if (old->members != now->members) {
				TagColumnChange change{ now->tag, true, true, {}, {} };
				std::set_difference(now->members.begin(), now->members.end(),
						old->members.begin(), old->members.end(), std::back_inserter(change.added));
				std::set_difference(old->members.begin(), old->members.end(),
						now->members.begin(), now->members.end(), std::back_inserter(change.removed));
				result.tags.push_back(std::move(change));
			}
			++i;
			++j;
		}
	}
}

} // namespace

StateDelta diff_checkpoints(const WorldCheckpoint &before, std::uint64_t before_epoch,
		const WorldCheckpoint &after, std::uint64_t after_epoch) {
	StateDelta result{ diff_snapshots(before.records, before_epoch, after.records, after_epoch),
		before.tick, after.tick, {}, {}, {} };
	diff_tags(before.tags, after.tags, result);
	std::set_difference(after.retired_ids.begin(), after.retired_ids.end(),
			before.retired_ids.begin(), before.retired_ids.end(), std::back_inserter(result.retired_added));
	std::set_difference(before.retired_ids.begin(), before.retired_ids.end(),
			after.retired_ids.begin(), after.retired_ids.end(), std::back_inserter(result.retired_removed));

	// Captures already sort both columns and sparse rows. Merge them without
	// materializing a duplicate store or assuming dense type or owner IDs.
	std::size_t i = 0, j = 0;
	while (i < before.components.size() || j < after.components.size()) {
		const auto *old = i < before.components.size() ? &before.components[i] : nullptr;
		const auto *now = j < after.components.size() ? &after.components[j] : nullptr;
		if (!now || (old && old->type.id < now->type.id)) {
			for (const auto &row : old->rows) {
				result.components.push_back({ old->type, row.owner, row.value, std::nullopt, row.activation, {} });
			}
			++i;
			continue;
		}
		if (!old || now->type.id < old->type.id) {
			for (const auto &row : now->rows) {
				result.components.push_back({ now->type, row.owner, std::nullopt, row.value, {}, row.activation });
			}
			++j;
			continue;
		}
		if (old->type != now->type) {
			throw std::invalid_argument("Checkpoint component schema mismatch");
		}
		std::size_t a = 0, b = 0;
		while (a < old->rows.size() || b < now->rows.size()) {
			const auto *left = a < old->rows.size() ? &old->rows[a] : nullptr;
			const auto *right = b < now->rows.size() ? &now->rows[b] : nullptr;
			if (!right || (left && left->owner < right->owner)) {
				result.components.push_back({ old->type, left->owner, left->value, std::nullopt, left->activation, {} });
				++a;
			} else if (!left || right->owner < left->owner) {
				result.components.push_back({ now->type, right->owner, std::nullopt, right->value, {}, right->activation });
				++b;
			} else {
				if (result.records.reset() || left->value != right->value || left->activation != right->activation) {
					result.components.push_back({ now->type, right->owner, left->value, right->value,
							left->activation, right->activation });
				}
				++a;
				++b;
			}
		}
		++i;
		++j;
	}
	return result;
}

StateDelta diff_checkpoints(const WorldCheckpoint &before, std::uint64_t before_epoch,
		const WorldCheckpoint &after, std::uint64_t after_epoch, TagRevisions revisions) {
	if (before.tags.has_value() != revisions.before.has_value() ||
			after.tags.has_value() != revisions.after.has_value()) {
		throw std::invalid_argument("Tag revisions must match configured checkpoint stores");
	}
	auto result = diff_checkpoints(before, before_epoch, after, after_epoch);
	result.tag_revisions = revisions;
	return result;
}

} // namespace egp
