#include "state_delta.h"

#include <algorithm>
#include <iterator>
#include <stdexcept>

namespace egp {

StateDelta diff_checkpoints(const WorldCheckpoint &before, std::uint64_t before_epoch,
		const WorldCheckpoint &after, std::uint64_t after_epoch) {
	StateDelta result{ diff_snapshots(before.records, before_epoch, after.records, after_epoch),
		before.tick, after.tick, {}, {}, {} };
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

} // namespace egp
