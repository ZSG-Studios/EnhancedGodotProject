#pragma once

#include "cell_cases.h"
#include "core/egp_world/cell_move_owner.h"

#include <memory>
#include <optional>
#include <vector>

namespace egp::native_world_test::cell_move_owner_cases {

using namespace cell_cases;
using Image = CellMoveSave::Image;

inline constexpr CellSaveIdentity writer{ 1, 2, 3, 4, 5, 6, 7 };
inline constexpr CellMoveReceipt committed{ 80, 10, 24, 7 };
inline const Snapshot rows{
	{ west_root, 0, { 2, 0, 0 } }, { west_child, west_root, { 0, 3, 0 } },
	{ east_root, 0, { 9, 4, 1 } }, { east_child, east_root, { 0, 3, 0 } },
};

inline bool selected(const CellMoveSave &save, const Image &image) {
	const auto actual = save.selected_image();
	return actual && actual == image && !actual.owner_before(image) && !image.owner_before(actual);
}

inline bool detached(const CellMoveSave &save, const Image &image) {
	return !save.world() && !save.cells() && selected(save, image);
}

inline bool placement(const World &world, const CellLifecycle &cells, documents::Cell destination) {
	return world.snapshot() == rows && world.retired_ids().empty() &&
			world.events() == std::vector<Event>{ { EventKind::Restored, 0, 0 } } &&
			cells.active(west) && cells.active(east) && owns(cells, west_root, west_root, west) &&
			owns(cells, west_child, west_root, west) && owns(cells, east_root, east_root, destination) &&
			owns(cells, east_child, east_root, destination);
}

inline bool attached(const CellMoveSave &save, documents::Cell destination) {
	return save.world() && save.cells() && placement(*save.world(), *save.cells(), destination);
}

inline bool historical(const std::optional<CellMoveSave::HistoricalView> &view) {
	if (!view || view->receipt || view->records != rows || view->membership.size() != rows.size()) {
		return false;
	}
	for (const auto &row : rows) {
		const auto member = view->membership.find(row.id);
		const auto root = row.parent ? row.parent : row.id;
		if (member == view->membership.end() || member->second.owner != instance ||
				member->second.placed_root != root || member->second.cell != (root == east_root ? east : west)) {
			return false;
		}
	}
	return true;
}

// Produce a second real successor from the predecessor. Only its image escapes.
inline Image sibling(TypeRegistry &registry, const FixedStep &clock, const Image &parent, const CellMoveRequest &move) {
	auto branch = CellMovePublication::recover(registry, clock, writer, parent);
	if (!branch || branch->receipt(move) || !placement(branch->world(), branch->cells(), east)) {
		return {};
	}
	const auto ticket = branch->prepare(move, true);
	if (!ticket || branch->publish(*ticket, writer, true) != committed || branch->receipt(move) != committed ||
			branch->publish(*ticket, writer, true) || !placement(branch->world(), branch->cells(), west)) {
		return {};
	}
	return branch->published();
}

inline bool rejects_branches(CellMoveSave &save, const Image &parent, const Image &latest, const Image &other) {
	auto lower = writer;
	auto higher = writer;
	--lower.term;
	++higher.term;
	const auto refuses = [&](const CellSaveIdentity &identity, const Image &candidate) {
		return !save.recover_latest(identity, candidate) && detached(save, latest);
	};
	// Both real images outlive the aliasing probes.
	return other && other != latest && other != parent &&
			refuses(writer, {}) && refuses(writer, parent) && refuses(writer, other) &&
			refuses(lower, latest) && refuses(higher, latest) &&
			refuses(writer, Image{ other, latest.get() }) && refuses(writer, Image{ latest, other.get() });
}

inline bool exercise() {
	TypeRegistry registry;
	const auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !registry.freeze()) {
		return false;
	}
	std::unique_ptr<CellMoveSave> save;
	CellMoveRequest move;
	{
		const documents::Draft draft(fixture_scene(), west_root);
		move = { writer, 80, 9, 23, draft.revision(), draft.scene().entry.revision,
			{ instance, { documents::Placement{ 2 } }, documents::Object{ 1 } }, east_root, east, west };
		save = CellMoveSave::create(registry, *clock, writer, move.parent, move.tail, draft, WorldCheckpoint{ 7, rows, {} });
	}
	if (!save || !attached(*save, east) || save->receipt(move, writer) || save->inspect_parent(writer, move)) {
		return false;
	}
	const std::weak_ptr parent_watch{ save->selected_image() };
	const auto interrupted = save->prepare(move, true);
	if (!check(interrupted && save->detach(writer) && detached(*save, parent_watch.lock()) &&
						!save->inspect_parent(writer, move) && !save->publish(*interrupted, writer, true) &&
						save->recover_latest(writer, parent_watch.lock()) && attached(*save, east) &&
						!save->receipt(move, writer) && save->world()->epoch() != interrupted->epoch,
				"pending loss recovers only the selected parent")) {
		return false;
	}
	const Observation before(*save->world());
	auto foreign = writer;
	++foreign.term;
	const auto rejected = save->prepare(move, true);
	// The first ticket after restart can reuse the serial, never the epoch.
	if (!check(rejected && rejected->epoch == before.epoch && !save->publish(*interrupted, writer, true) &&
						save->prepare(move, true) == rejected && !save->publish(*rejected, foreign, true) &&
						!save->cancel(*rejected, writer) &&
						!save->publish(*rejected, writer, true) && !save->receipt(move, writer) &&
						selected(*save, parent_watch.lock()) && attached(*save, east) && before.matches(*save->world()),
				"failed writer recheck consumes only the candidate")) {
		return false;
	}
	const auto retry = save->prepare(move, true);
	if (!check(retry && *retry != *rejected && retry->epoch == before.epoch && !save->publish(*interrupted, writer, true) &&
						save->prepare(move, true) == retry && selected(*save, parent_watch.lock()) &&
						!save->receipt(move, writer) && before.matches(*save->world()),
				"stale completion leaves the fresh pending ticket intact")) {
		return false;
	}
	// Discard the reply. The slot must own the successor before the publisher disappears.
	if (!save->publish(*retry, writer, true)) {
		return false;
	}
	const std::weak_ptr latest_watch{ save->selected_image() };
	if (!save->detach(writer)) {
		return false;
	}
	{
		const auto parent = parent_watch.lock();
		const auto latest = latest_watch.lock();
		if (!parent || !latest || parent == latest || !detached(*save, latest)) {
			return false;
		}
		const auto other = sibling(registry, *clock, parent, move);
		if (!check(rejects_branches(*save, parent, latest, other), "only the exact selected successor can attach")) {
			return false;
		}
	}
	// Parent inspection now depends on the successor's own predecessor link.
	if (save->inspect_parent(foreign, move) || !detached(*save, latest_watch.lock())) {
		return false;
	}
	auto view = save->inspect_parent(writer, move);
	if (!historical(view) || !detached(*save, latest_watch.lock())) {
		return false;
	}
	view->records.clear();
	view->membership.clear();
	if (!historical(save->inspect_parent(writer, move)) || !detached(*save, latest_watch.lock())) {
		return false;
	}
	auto previous = before;
	auto foreign_request = move;
	foreign_request.identity = foreign;
	for (int restart = 0; restart < 2; ++restart) {
		const auto latest = latest_watch.lock();
		if (!latest || !save->recover_latest(writer, latest) || !attached(*save, west) ||
				save->world()->epoch() == previous.epoch || !selected(*save, latest)) {
			return false;
		}
		for (const auto handle : previous.handles) {
			if (save->world()->alive(handle)) {
				return false;
			}
		}
		previous = Observation(*save->world());
		if (!check(save->receipt(move, writer) == committed && !save->recover_latest(writer, latest) &&
							!save->inspect_parent(writer, move) && !save->receipt(move, foreign) &&
							!save->receipt(foreign_request, writer) && !save->detach(foreign) &&
							selected(*save, latest) && attached(*save, west) && previous.matches(*save->world()),
					"duplicate attachment and foreign term preserve the recovered owner")) {
			return false;
		}
		if (!check(save->receipt(move, writer) == committed && !save->prepare(move, true) &&
							!save->publish(*retry, writer, true) && save->receipt(move, writer) == committed &&
							selected(*save, latest) && attached(*save, west) && previous.matches(*save->world()) &&
							save->detach(writer) && detached(*save, latest),
					"recovering the committed reply never moves the placement twice")) {
			return false;
		}
	}
	if (!clock->advance(10) || clock->begin_tick() != 8 || !clock->complete_tick(8) ||
			save->recover_latest(writer, latest_watch.lock()) || !detached(*save, latest_watch.lock()) ||
			parent_watch.expired()) {
		return false;
	}
	save.reset();
	return check(parent_watch.expired() && latest_watch.expired(), "slot release frees both retained generations");
}

} // namespace egp::native_world_test::cell_move_owner_cases

inline bool run_cell_move_owner_cases() {
	return egp::native_world_test::cell_move_owner_cases::exercise();
}
