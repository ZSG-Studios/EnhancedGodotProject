#pragma once

#include "state_delta.h"

#include <deque>
#include <memory>

namespace egp {

enum class ChangeStatus { Ready, CaughtUp, Expired, ResyncRequired, ForeignStream };
enum class PublishStatus { Published, Invalid, TooLarge, Backpressure };

struct ChangePosition {
	std::uint64_t epoch = 0;
	std::uint64_t sequence = 0;

	ChangePosition() = default;

private:
	friend class ChangeStream;
	struct Identity {};
	std::shared_ptr<const Identity> source;

	ChangePosition(std::uint64_t version, std::uint64_t number, const std::shared_ptr<const Identity> &owner) :
			epoch(version), sequence(number), source(owner) {}
};

struct ChangeRead {
	ChangeStatus status;
	ChangePosition position;
	std::shared_ptr<const ChangeSet> delta;
	std::shared_ptr<const StateDelta> state{}; // Null for presentation-only publications.
};

enum class ChangeReader { Save, Display, Query, Diagnostic };

class ChangeStream {
	using Identity = ChangePosition::Identity;
	struct ReaderState {
		const std::shared_ptr<const Identity> receipt = std::make_shared<const Identity>();
		ChangePosition acknowledged{};
	};

	const std::shared_ptr<const Identity> identity = std::make_shared<const Identity>();
	const std::size_t capacity;
	const std::size_t byte_limit;
	ChangePosition head;
	std::uint64_t epoch_start = 0;
	struct Allocation {
		std::weak_ptr<const ChangeSet> payload;
		std::size_t bytes;
	};
	std::vector<Allocation> allocations;
	struct Entry {
		std::shared_ptr<const ChangeSet> delta;
		std::shared_ptr<const StateDelta> state;
	};
	std::deque<Entry> retained;

	ChangeRead next(const ReaderState &state) const;
	PublishStatus append(const ChangeSet &delta, const StateDelta *state);

public:
	template <ChangeReader Reader>
	class Cursor {
		friend class ChangeStream;
		ReaderState state;

	public:
		Cursor() = default;
		Cursor(const Cursor &) = delete;
		Cursor &operator=(const Cursor &) = delete;
	};

	// One serialized publisher. Readers handle immutable payloads independently
	// and return to the publication barrier to acknowledge or resynchronize.
	ChangeStream(std::size_t max_publications, std::uint64_t initial_epoch,
			std::size_t max_payload_bytes = 16 * 1024 * 1024);
	ChangeStream(const ChangeStream &) = delete;
	ChangeStream &operator=(const ChangeStream &) = delete;

	ChangePosition position() const { return head; }
	bool publish(const ChangeSet &delta);
	PublishStatus publish_state(const StateDelta &delta);
	// Includes evicted publications held by readers. Bytes count logical
	// payload data, excluding control blocks and allocator overhead.
	std::size_t live_payloads() const;
	std::size_t live_bytes() const;

	// Install the authoritative snapshot captured at this stream's head first.
	template <ChangeReader Reader>
	bool resync(Cursor<Reader> &cursor, ChangePosition baseline) const {
		auto &state = cursor.state;
		if ((state.acknowledged.source && state.acknowledged.source != identity) ||
				baseline.source != identity || !head.epoch ||
				baseline.epoch != head.epoch || baseline.sequence != head.sequence) {
			return false;
		}
		state.acknowledged = head;
		return true;
	}

	template <ChangeReader Reader>
	ChangeRead read(const Cursor<Reader> &cursor) const {
		return next(cursor.state);
	}

	template <ChangeReader Reader>
	bool acknowledge(Cursor<Reader> &cursor, const ChangeRead &item) const {
		auto &state = cursor.state;
		const auto expected = next(state);
		if (expected.status != ChangeStatus::Ready || item.status != ChangeStatus::Ready ||
				item.position.epoch != expected.position.epoch || item.position.sequence != expected.position.sequence ||
				item.delta != expected.delta || item.state != expected.state || item.position.source != state.receipt) {
			return false;
		}
		state.acknowledged = { head.epoch, expected.position.sequence, identity };
		return true;
	}
};

using SaveCursor = ChangeStream::Cursor<ChangeReader::Save>;
using DisplayCursor = ChangeStream::Cursor<ChangeReader::Display>;
using QueryCursor = ChangeStream::Cursor<ChangeReader::Query>;
using DiagnosticCursor = ChangeStream::Cursor<ChangeReader::Diagnostic>;

} // namespace egp
