#pragma once

#include "session_loop.h"

#include <cstdint>
#include <limits>
#include <memory>
#include <new>
#include <utility>

namespace egp::bridge {

// Single coordinator thread. All Play and selection commands for this
// context enter here. No editor types or mutable loop escape to callers.
class PlayOwner final {
	friend class EditorPlayOwner;

	struct Editor {
		virtual std::uint64_t epoch() const noexcept = 0;
		virtual Status start() noexcept = 0;
		virtual Status stop(std::uint64_t epoch) noexcept = 0;

	protected:
		~Editor() = default;
	};

	Editor &editor;
	std::unique_ptr<SessionLoop> loop;
	std::uint64_t serial = 0;
	bool busy = false;
	bool closed = false;

	explicit PlayOwner(Editor &port) noexcept : editor(port) {}
	~PlayOwner() noexcept { shutdown(); }

	void release() noexcept {
		loop.reset();
		if (const auto epoch = editor.epoch()) {
			(void)editor.stop(epoch);
		}
	}

	template <class Action>
	Status command(Action action) noexcept {
		if (closed || busy) {
			return closed ? Status::Closed : Status::Refused;
		}
		busy = true;
		const auto result = action();
		// A shutdown requested inside a command waits for candidate cleanup.
		if (closed) {
			release();
		}
		busy = false;
		return closed ? Status::Closed : result;
	}

	template <class Launch>
	Status start_selected(std::uint64_t origin_us, Launch launch) noexcept {
		return command([&]() noexcept {
			if (loop || editor.epoch()) {
				return Status::Refused;
			}
			if (serial == (std::numeric_limits<std::uint64_t>::max)()) {
				return Status::Range;
			}
			std::unique_ptr<SessionLoop> candidate(new (std::nothrow) SessionLoop);
			std::unique_ptr<SessionBridge> bridge(new (std::nothrow) SessionBridge);
			if (!candidate || !bridge) {
				return Status::Failed;
			}
			const auto started = launch(*bridge);
			if (started != Status::Ok || closed) {
				return started;
			}
			const auto attached = candidate->attach(bridge, origin_us);
			if (attached == Status::Ok && !closed) {
				loop = std::move(candidate);
				++serial;
			}
			return attached;
		});
	}

	template <class Action>
	Status drive(Action action) noexcept {
		return command([&]() noexcept {
			if (!loop) {
				return Status::Closed;
			}
			const auto result = action(*loop);
			if (result == Status::Failed || result == Status::Closed) {
				loop.reset();
			}
			return result;
		});
	}

public:
	PlayOwner(const PlayOwner &) = delete;
	PlayOwner &operator=(const PlayOwner &) = delete;

	[[nodiscard]] std::uint64_t play_epoch() const noexcept { return editor.epoch(); }
	[[nodiscard]] std::uint64_t selected_id() const noexcept { return loop ? serial : 0; }

	[[nodiscard]] Status start_play() noexcept {
		return command([&]() noexcept {
			return loop || editor.epoch() ? Status::Refused : editor.start();
		});
	}

	[[nodiscard]] Status stop_play(std::uint64_t epoch) noexcept {
		return command([&]() noexcept {
			return loop || !epoch || editor.epoch() != epoch ? Status::Refused : editor.stop(epoch);
		});
	}

	[[nodiscard]] Status stop_selected(std::uint64_t id) noexcept {
		return command([&]() noexcept {
			if (!loop || id != serial) {
				return Status::Refused;
			}
			loop.reset();
			return Status::Ok;
		});
	}

	[[nodiscard]] Status outer_update_us(std::uint64_t raw) noexcept {
		return drive([raw](SessionLoop &session) noexcept { return session.outer_update_us(raw); });
	}

	[[nodiscard]] Status pause_solo_us(std::uint64_t raw) noexcept {
		return drive([raw](SessionLoop &session) noexcept { return session.pause_solo_us(raw); });
	}

	[[nodiscard]] Status resume_solo_us(std::uint64_t raw) noexcept {
		return drive([raw](SessionLoop &session) noexcept { return session.resume_solo_us(raw); });
	}

	[[nodiscard]] Status observe(Info &out) const noexcept {
		if (closed || busy || !loop) {
			out = {};
			return busy && !closed ? Status::Refused : Status::Closed;
		}
		return loop->observe(out);
	}

	[[nodiscard]] Status redraw(Key key, RecordRow *rows, std::uint64_t row_capacity,
			EventRow *events, std::uint64_t event_capacity) const noexcept {
		if (closed || busy || !loop) {
			return busy && !closed ? Status::Refused : Status::Closed;
		}
		return loop->redraw(key, rows, row_capacity, events, event_capacity);
	}

	void shutdown() noexcept {
		if (!closed) {
			closed = true;
			if (!busy) {
				release();
			}
		}
	}
};

} // namespace egp::bridge
