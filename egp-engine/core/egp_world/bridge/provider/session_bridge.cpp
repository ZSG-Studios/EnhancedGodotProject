#include "selection_launch.h"

#include "core/egp_world/authoring_image.h"
#include "core/egp_world/presentation.h"
#include "core/egp_world/session_host_60.h"

#include "core/egp_world/system_graph.h"

#include <algorithm>
#include <cstddef>
#include <limits>
#include <new>
#include <utility>
#include <vector>

namespace egp::bridge {
namespace {

static_assert(sizeof(double) == 8 && sizeof(std::size_t) <= sizeof(std::uint64_t));

// Structural v1 only, from editor_data_owner.cpp's builtin_document.
// No selection, role inference, or editor refusal-test macro.
bool launch_demo(SessionHost60 &host) {
	const documents::Pin pin{ documents::Doc{ 31 }, 4 };
	const documents::Instance instance{ 9 };
	const documents::Object root{ 40 }, player{ 7 };
	const documents::Key game{ instance, {}, root };
	const documents::Key child{ instance, {}, player };
	documents::AuthoringImage image;
	image.scene = documents::Scene{ pin, instance, { { pin, {
		{ root, {}, { 2, 0, 0 }, "Game" },
		{ player, root, { 0, 3, 0 }, "Player" },
	}, {} } } };
	image.revision = 1;
	image.high_water = 100;
	image.bindings = { { child, 19 }, { game, 71 } };
	const auto history = documents::decode_authoring(image);
	return history && history->current().id(game) == 71 && history->current().id(child) == 19 &&
			host.start(history->current(), game, RuntimeConfig{});
}

Outcome counters(const StandaloneOutcome &value) noexcept {
	return { value.scheduled, value.completed, value.outstanding, value.remainder, value.state_hash };
}

std::uint32_t event_code(EventKind kind) noexcept {
	switch (kind) {
		case EventKind::Created: return 1;
		case EventKind::Reparented: return 2;
		case EventKind::Destroyed: return 3;
		case EventKind::Restored: return 4;
	}
	return 0;
}

} // namespace

struct SessionBridge::Impl {
	SessionHost60 host;
};

SessionBridge::~SessionBridge() noexcept {
	stop();
}

void SessionBridge::stop() noexcept {
	if (busy) {
		return;
	}
	busy = true;
	attempted = true;
	delete impl;
	impl = nullptr;
	busy = false;
}

template <typename Operation>
Status SessionBridge::dispatch(Operation operation) noexcept {
	if (busy) {
		return Status::Refused;
	}
	busy = true;
	Status status = Status::Failed;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		status = operation();
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		status = Status::Failed;
	}
#endif
	busy = false;
	if (status == Status::Failed) {
		stop();
	}
	return status;
}

Status SessionBridge::start_selected() noexcept {
	if (attempted || busy) {
		return Status::Refused;
	}
	attempted = true;
	return Status::NoSelection;
}

Status SelectionLaunch::start(SessionBridge &bridge, const documents::History &history,
		std::unique_ptr<const documents::CookSelection> request) noexcept {
	return launch(bridge, history, std::move(request), nullptr, 0, nullptr);
}

Status SelectionLaunch::start_detach(SessionBridge &bridge, const documents::History &history,
		std::unique_ptr<const documents::CookSelection> request, const documents::Key &actor,
		StableId actor_id, DetachReceipt &receipt) noexcept {
	return launch(bridge, history, std::move(request), &actor, actor_id, &receipt);
}

Status SelectionLaunch::launch(SessionBridge &bridge, const documents::History &history,
		std::unique_ptr<const documents::CookSelection> request, const documents::Key *actor,
		StableId actor_id, DetachReceipt *receipt) noexcept {
	if (!request) {
		return bridge.start_selected();
	}
	if (bridge.attempted || bridge.busy) {
		return Status::Refused;
	}
	bridge.attempted = true;
	return bridge.dispatch([&] {
		// Validate the original owner's cursor, pin, root and complete map
		// at consumption. Nothing can edit the History in this synchronous gap.
		const auto product = documents::cook_entry(history, *request);
		if (!product) {
			return Status::Refused;
		}
		RuntimeConfig config;
		std::shared_ptr<std::uint64_t> emitted;
		if (receipt) {
			const auto *data = product->get();
			if (!data || !actor || !actor_id || receipt->armed()) {
				return Status::Refused;
			}
			const auto node = std::find_if(data->nodes.begin(), data->nodes.end(), [&](const auto &entry) {
				const auto &key = entry.binding.key;
				return entry.id == actor_id && entry.binding.role == documents::SceneNodeRole::behavior_player &&
						!(key < *actor) && !(*actor < key);
			});
			const auto row = std::find_if(data->scene.begin(), data->scene.end(),
					[actor_id](const Record &record) { return record.id == actor_id; });
			if (node == data->nodes.end() || row == data->scene.end() || !row->parent) {
				return Status::Refused;
			}

			// This route installs no physics participant. Stage the sole command
			// before launch. Only the scheduler owns the pending vector thereafter.
			emitted = std::make_shared<std::uint64_t>(0);
			Commands pending{ Reparent{ actor_id, 0, Preserve::World } };
			auto collect = [pending = std::move(pending), emitted](const Snapshot &) mutable noexcept {
				Commands result;
				result.swap(pending);
				*emitted += result.size();
				return result;
			};
			config.systems.push_back({ { Phase::Collect, 1, std::move(collect) },
					{}, { parent_type_id, local_position_type_id }, {} });
		}
		bridge.impl = new (std::nothrow) SessionBridge::Impl;
		if (!bridge.impl || !bridge.impl->host.start_cooked(*product, std::move(config))) {
			return Status::Failed;
		}
		if (receipt) {
			receipt->count = std::move(emitted);
		}
		return Status::Ok;
	});
}

Status SessionBridge::start_structural_demo() noexcept {
	if (attempted || busy) {
		return Status::Refused;
	}
	attempted = true;
	return dispatch([this] {
		impl = new (std::nothrow) Impl;
		return impl && launch_demo(impl->host) ? Status::Ok : Status::Failed;
	});
}

Status SessionBridge::begin_us(std::uint64_t raw) noexcept {
	return dispatch([&] {
		if (!impl) {
			return Status::Closed;
		}
		return impl->host.begin_us(raw) ? Status::Ok : Status::Refused;
	});
}

Status SessionBridge::pause_solo_us(std::uint64_t raw) noexcept {
	return dispatch([&] {
		if (!impl) {
			return Status::Closed;
		}
		return impl->host.pause_solo_us(raw) ? Status::Ok : Status::Refused;
	});
}

Status SessionBridge::resume_solo_us(std::uint64_t raw) noexcept {
	return dispatch([&] {
		if (!impl) {
			return Status::Closed;
		}
		return impl->host.resume_solo_us(raw) ? Status::Ok : Status::Refused;
	});
}

Status SessionBridge::outer_update_us(std::uint64_t raw) noexcept {
	return dispatch([&] {
		if (!impl) {
			return Status::Closed;
		}
		auto &host = impl->host;
		const auto before = host.last_update();
		if (!host.outer_update_us(raw)) {
			if (!host.running()) {
				return Status::Failed;
			}
			return host.last_update() == before ? Status::Refused : Status::ConsumedFailure;
		}

		// Check each new complete endpoint before making it visible. Redraws
		// copy local rows, so no derived frame or second journal is retained.
		const auto sample = host.latest();
		if (sample && sample->update_id == host.last_update()) {
			const std::vector<LocalBasis> bases;
			if (!extract_presentation({ sample->records, bases, sample->epoch, sample->outcome.completed })) {
				return Status::Failed;
			}
		}
		return Status::Ok;
	});
}

Status SessionBridge::observe(Info &out) const noexcept {
	out = {};
	if (busy) {
		return Status::Refused;
	}
	if (!impl) {
		return Status::Closed;
	}
	const auto &host = impl->host;
	const auto live = host.outcome();
	if (!live) {
		return Status::Failed;
	}
	out.last_update = host.last_update();
	out.live = counters(*live);
	const auto sample = host.latest();
	if (!sample) {
		return Status::NoSample;
	}
	out.published = counters(sample->outcome);
	out.key = { sample->epoch, sample->update_id, sample->outcome.completed };
	out.record_count = sample->records.size();
	out.event_count = sample->events.size();
	return Status::Ok;
}

Status SessionBridge::copy_latest(Key expected, RecordRow *rows, std::uint64_t row_capacity,
		EventRow *events, std::uint64_t event_capacity) const noexcept {
	if (busy) {
		return Status::Refused;
	}
	if (!impl) {
		return Status::Closed;
	}
	const auto sample = impl->host.latest();
	if (!sample) {
		return Status::NoSample;
	}
	if (expected.epoch != sample->epoch || expected.update_id != sample->update_id ||
			expected.completed != sample->outcome.completed) {
		return Status::Stale;
	}
	const auto n = sample->records.size();
	const auto m = sample->events.size();
	if (n > row_capacity || m > event_capacity) {
		return Status::Capacity;
	}
	constexpr auto limit = (std::numeric_limits<std::size_t>::max)();
	if ((n && !rows) || (m && !events) || n > limit / sizeof(RecordRow) || m > limit / sizeof(EventRow)) {
		return Status::Range;
	}
	for (const auto &event : sample->events) {
		if (!event_code(event.kind)) {
			return Status::Range;
		}
	}
	for (std::size_t i = 0; i < n; ++i) {
		const auto &row = sample->records[i];
		rows[i] = { row.id, row.parent, row.local.x, row.local.y, row.local.z };
	}
	for (std::size_t i = 0; i < m; ++i) {
		const auto &event = sample->events[i];
		events[i] = { event.id, event.parent, event_code(event.kind) };
	}
	return Status::Ok;
}

} // namespace egp
