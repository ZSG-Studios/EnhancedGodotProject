#include "change_stream.h"

#include <algorithm>
#include <limits>

namespace egp {

ChangeStream::ChangeStream(std::size_t max_publications, std::uint64_t initial_epoch, std::size_t max_payload_bytes) :
		capacity(max_publications), byte_limit(max_payload_bytes), head{ initial_epoch, 0, identity } {}

std::size_t ChangeStream::live_payloads() const {
	return std::count_if(allocations.begin(), allocations.end(), [](const Allocation &a) { return !a.payload.expired(); });
}

std::size_t ChangeStream::live_bytes() const {
	std::size_t total = 0;
	for (const auto &a : allocations) {
		if (!a.payload.expired()) {
			total += a.bytes;
		}
	}
	return total;
}

bool ChangeStream::publish(const ChangeSet &delta) {
	return append(delta, nullptr) == PublishStatus::Published;
}

PublishStatus ChangeStream::publish_state(const StateDelta &delta) {
	return append(delta.records, &delta);
}

PublishStatus ChangeStream::append(const ChangeSet &delta, const StateDelta *state) {
	if (!capacity || !delta.after_epoch || delta.before_epoch != head.epoch ||
			head.sequence == (std::numeric_limits<std::uint64_t>::max)() ||
			(state && !delta.reset() && state->after_tick < state->before_tick)) {
		return PublishStatus::Invalid;
	}
	if (delta.reset()) {
		// Old readers need a full baseline. Never replay across a restore or
		// keep a second authoritative snapshot inside the stream.
		retained.clear();
		epoch_start = head.sequence + 1;
	} else {
		std::size_t remaining = byte_limit;
		const auto charge = [&](std::size_t count, std::size_t width) {
			if (count > remaining / width) {
				return false;
			}
			remaining -= count * width;
			return true;
		};
		if (!charge(1, state ? sizeof(StateDelta) : sizeof(ChangeSet)) ||
				!charge(delta.changes.size(), sizeof(RecordChange))) {
			return PublishStatus::TooLarge;
		}
		if (state) {
			if (!charge(state->components.size(), sizeof(ComponentChange)) ||
					!charge(state->retired_added.size(), sizeof(StableId)) ||
					!charge(state->retired_removed.size(), sizeof(StableId)) ||
					!charge(state->tags.size(), sizeof(TagColumnChange))) {
				return PublishStatus::TooLarge;
			}
			for (const auto &column : state->tags) {
				if (!charge(column.added.size(), sizeof(StableId)) ||
						!charge(column.removed.size(), sizeof(StableId))) {
					return PublishStatus::TooLarge;
				}
			}
			for (const auto &change : state->components) {
				if (!charge(change.type.name.size(), sizeof(char))) {
					return PublishStatus::TooLarge;
				}
			}
		}
		// Allow one extra window for outstanding deliveries. A weak reference
		// tracks both aliases without extending the life of an evicted payload.
		std::erase_if(allocations, [](const Allocation &a) { return a.payload.expired(); });
		const auto bytes = byte_limit - remaining;
		if (allocations.size() / 2 >= capacity || bytes > (std::numeric_limits<std::size_t>::max)() - live_bytes()) {
			return PublishStatus::Backpressure;
		}
		Entry entry;
		if (state) {
			entry.state = std::make_shared<const StateDelta>(*state);
			entry.delta = std::shared_ptr<const ChangeSet>(entry.state, &entry.state->records);
		} else {
			entry.delta = std::make_shared<const ChangeSet>(delta);
		}
		allocations.push_back({ entry.delta, bytes });
		retained.push_back(std::move(entry));
		if (retained.size() > capacity) {
			retained.pop_front();
		}
	}
	head = { delta.after_epoch, head.sequence + 1, identity };
	return PublishStatus::Published;
}

ChangeRead ChangeStream::next(const ReaderState &state) const {
	const auto &last = state.acknowledged;
	if (last.source && last.source != identity) {
		return { ChangeStatus::ForeignStream, head, {} };
	}
	if (!last.source || last.epoch != head.epoch || last.sequence < epoch_start) {
		return { ChangeStatus::ResyncRequired, head, {} };
	}
	const auto unread = head.sequence - last.sequence;
	if (unread > retained.size()) {
		return { ChangeStatus::Expired, head, {} };
	}
	if (!unread) {
		return { ChangeStatus::CaughtUp, head, {} };
	}
	// Bind the receipt to this cursor even when readers share the same delta.
	const auto &entry = retained[retained.size() - unread];
	return { ChangeStatus::Ready, { head.epoch, last.sequence + 1, state.receipt }, entry.delta, entry.state };
}

} // namespace egp
