#include "component_buffer.h"

#include <algorithm>
#include <limits>
#include <utility>

namespace egp {

ComponentBuffer::ComponentBuffer(const World &source, const ComponentStore &components, TypeId element_type,
		std::size_t owner_limit, std::size_t column_limit, std::size_t retained) :
		world(source), store(components), type(element_type), per_owner(owner_limit), total(column_limit), history_limit(retained) {}

std::optional<std::vector<BufferSlot>> ComponentBuffer::read(Handle owner) const {
	const StableId id = world.id(owner);
	if (!id) {
		return {};
	}
	const auto it = rows.find({ id, owner.epoch, owner.slot, owner.generation });
	return it == rows.end() ? std::vector<BufferSlot>{} : it->second;
}

std::optional<ComponentValue> ComponentBuffer::find(Handle owner, std::uint64_t slot) const {
	const StableId id = world.id(owner);
	if (id && slot) {
		const auto it = rows.find({ id, owner.epoch, owner.slot, owner.generation });
		if (it != rows.end()) {
			for (const auto &element : it->second) {
				if (element.slot == slot) {
					return element.value;
				}
			}
		}
	}
	return {};
}

void ComponentBuffer::record(BufferChange change) {
	if (history_limit) {
		history.push_back(std::move(change));
		if (history.size() > history_limit) {
			history.pop_front();
		}
	}
	++version;
}

BufferResult ComponentBuffer::replace(Handle owner, std::size_t offset, std::size_t count,
		std::span<const ComponentValue> values) {
	const StableId id = world.id(owner);
	if (!id) {
		return BufferResult::StaleOwner;
	}
	const Key key{ id, owner.epoch, owner.slot, owner.generation };
	const auto it = rows.find(key);
	const std::vector<BufferSlot> empty;
	const auto &old = it == rows.end() ? empty : it->second;
	if (offset > old.size() || count > old.size() - offset) {
		return BufferResult::InvalidRange;
	}
	const auto kept = old.size() - count;
	if (values.size() > per_owner - kept || values.size() > total - (used - count) ||
			values.size() > old.max_size() - kept) {
		return BufferResult::Capacity;
	}
	for (const auto &value : values) {
		if (!store.accepts(type, value)) {
			return BufferResult::InvalidValue;
		}
	}

	// Trim unchanged slots. A growing or shrinking replacement preserves
	// identity at the start of the range, so only equal lengths share a tail.
	std::size_t first = 0;
	while (first < count && first < values.size() && old[offset + first].value == values[first]) {
		++first;
	}
	std::size_t end = count;
	if (count == values.size()) {
		while (end > first && old[offset + end - 1].value == values[end - 1]) {
			--end;
		}
		if (first == end) {
			return BufferResult::Unchanged;
		}
	}
	constexpr auto maximum = (std::numeric_limits<std::uint64_t>::max)();
	if (version == maximum || values.size() - std::min(count, values.size()) > maximum - last_slot) {
		return BufferResult::Exhausted;
	}

	auto next_slot = last_slot;
	std::vector<BufferSlot> next;
	next.reserve(kept + values.size());
	next.insert(next.end(), old.begin(), old.begin() + offset);
	for (std::size_t i = 0; i < values.size(); ++i) {
		const auto slot = i < count ? old[offset + i].slot : ++next_slot;
		next.push_back({ slot, values[i] });
	}
	next.insert(next.end(), old.begin() + offset + count, old.end());

	const auto after_end = count == values.size() ? end : values.size();
	BufferChange change{ version + 1, id, owner, offset + first,
		{ old.begin() + offset + first, old.begin() + offset + end },
		{ next.begin() + offset + first, next.begin() + offset + after_end } };
	// Allocate a new map node before publishing the journal entry. After
	// record succeeds only node transfer, erase or vector swap remains.
	decltype(rows) staged;
	if (it == rows.end()) {
		staged.emplace(key, std::move(next));
	}
	record(std::move(change));
	if (it == rows.end()) {
		rows.merge(staged);
	} else if (next.empty()) {
		rows.erase(it);
	} else {
		it->second.swap(next);
	}
	used = used - count + values.size();
	last_slot = next_slot;
	return BufferResult::Changed;
}

std::optional<std::vector<BufferChange>> ComponentBuffer::changes_since(std::uint64_t revision) const {
	if (revision > version || version - revision > history.size()) {
		return {};
	}
	return std::vector<BufferChange>(history.end() - (version - revision), history.end());
}

std::size_t ComponentBuffer::prune_stale() {
	std::size_t removed = 0;
	for (auto it = rows.begin(); it != rows.end();) {
		const auto &[id, epoch, slot, generation] = it->first;
		const Handle owner{ epoch, slot, generation };
		if (world.alive(owner)) {
			++it;
			continue;
		}
		if (version == (std::numeric_limits<std::uint64_t>::max)()) {
			break;
		}
		record({ version + 1, id, owner, 0, it->second, {} });
		used -= it->second.size();
		it = rows.erase(it);
		++removed;
	}
	return removed;
}

} // namespace egp
