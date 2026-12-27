#include "mixed_play.h"

#if defined(_MSVC_LANG)
static_assert(_MSVC_LANG == 201703L);
#else
static_assert(__cplusplus == 201703L);
#endif

namespace mixed_play {

Status launch(PlayOwner &commands, const EditorLaunchInput &input) noexcept {
	return begin_editor_launch(commands, input, 0);
}

bool retry_matching(PlayOwner &foreign, PlayOwner &matching, const EditorLaunchInput &input) noexcept {
	if (&foreign == &matching || launch(foreign, input) != Status::Refused ||
			foreign.selected_id() || matching.selected_id() || foreign.play_epoch() || matching.play_epoch()) {
		return false;
	}
	return launch(matching, input) == Status::Ok && matching.selected_id() && !foreign.selected_id();
}

bool detached_tick(PlayOwner &p) noexcept {
	Info info{};
	RecordRow rows[3]{};
	EventRow events[4]{};
	if (!p.selected_id() || p.observe(info) != Status::NoSample ||
			p.outer_update_us(16667) != Status::Ok || p.observe(info) != Status::Ok ||
			info.live.completed != 1 || info.key.completed != 1 || info.key.update_id != 1 ||
			info.record_count != 3 || info.event_count != 4 ||
			p.redraw(info.key, rows, 3, events, 4) != Status::Ok) {
		return false;
	}
	// Detaching 19 preserves its world pose, unlike the two ordinary launches.
	return rows[0].id == 19 && !rows[0].parent && rows[0].x == 2 && rows[0].y == 9 && rows[0].z == 0 &&
			rows[1].id == 71 && !rows[1].parent && rows[2].id == 83 && rows[2].parent == 71 &&
			events[0].id == 71 && !events[0].parent && events[0].kind == 1 &&
			events[1].id == 83 && events[1].parent == 71 && events[1].kind == 1 &&
			events[2].id == 19 && events[2].parent == 83 && events[2].kind == 1 &&
			events[3].id == 19 && !events[3].parent && events[3].kind == 2;
}

static bool exact(const Copy &copy) noexcept {
	const RecordRow rows[] = { { 19, 83, 0, 6, 0 }, { 71, 0, 2, 0, 0 }, { 83, 71, 0, 3, 0 } };
	const EventRow events[] = { { 71, 0, 1 }, { 83, 71, 1 }, { 19, 83, 1 } };
	for (int i = 0; i < 3; ++i) {
		const auto &r = copy.rows[i];
		const auto &e = copy.events[i];
		if (r.id != rows[i].id || r.parent != rows[i].parent || r.x != rows[i].x ||
				r.y != rows[i].y || r.z != rows[i].z || e.id != events[i].id ||
				e.parent != events[i].parent || e.kind != events[i].kind) {
			return false;
		}
	}
	return copy.key.epoch && copy.key.update_id == 1 && copy.key.completed == 1;
}

bool first_tick(PlayOwner &p, Copy &copy) noexcept {
	const auto id = p.selected_id();
	Info info{};
	if (!id || p.play_epoch() || p.observe(info) != Status::NoSample || info.last_update ||
			info.live.completed || p.start_play() != Status::Refused || p.selected_id() != id ||
			p.outer_update_us(16667) != Status::Ok || p.observe(info) != Status::Ok ||
			info.last_update != 1 || info.record_count != 3 || info.event_count != 3) {
		return false;
	}
	const auto tick = [&](Outcome o) {
		return o.scheduled == 1 && o.completed == 1 && !o.outstanding && o.remainder == 1 &&
				o.state_hash == info.published.state_hash;
	};
	copy.key = info.key;
	return tick(info.live) && tick(info.published) &&
			p.redraw(copy.key, copy.rows, 3, copy.events, 3) == Status::Ok && exact(copy);
}

bool retained(const Copy &old, const Copy &fresh) noexcept {
	return exact(old) && exact(fresh) && old.key.epoch != fresh.key.epoch;
}

bool replace_and_close(PlayOwner &p, const Copy &old, std::uint64_t retired, Copy &fresh) noexcept {
	const auto id = p.selected_id();
	if (!retired || !id || id == retired || p.stop_selected(retired) != Status::Refused ||
			p.selected_id() != id || !first_tick(p, fresh) || !retained(old, fresh)) {
		return false;
	}
	// Equal live payloads would mask an accidental write. Use distinct destinations.
	Copy scratch{};
	const auto untouched = [&] {
		for (const auto &r : scratch.rows) {
			if (r.id || r.parent || r.x || r.y || r.z) {
				return false;
			}
		}
		for (const auto &e : scratch.events) {
			if (e.id || e.parent || e.kind) {
				return false;
			}
		}
		return true;
	};
	if (p.redraw(old.key, scratch.rows, 3, scratch.events, 3) != Status::Stale || !untouched() ||
			p.selected_id() != id) {
		return false;
	}
	p.shutdown();
	p.shutdown();
	Info hidden{};
	return !p.selected_id() && !p.play_epoch() && p.start_play() == Status::Closed &&
			p.observe(hidden) == Status::Closed && p.outer_update_us(33334) == Status::Closed &&
			p.redraw(fresh.key, scratch.rows, 3, scratch.events, 3) == Status::Closed && untouched();
}

} // namespace mixed_play
