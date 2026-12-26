#pragma once

#include "core/egp_world/document_history.h"
#include "core/egp_world/play_session.h"

#include <iostream>

namespace egp::native_world_test::play_cases {

using namespace documents;

inline constexpr Pin pin{ Doc{ 1 }, 1 };
inline constexpr Instance owner{ 1 };
inline constexpr Object parent_object{ 1 };
inline constexpr Object child_object{ 2 };
inline constexpr Vec3 parent_local{ 2, 0, 0 };
inline constexpr Vec3 base_local{ 0, 3, 0 };
inline constexpr Vec3 edited_local{ 0, 5, 0 };
inline constexpr Vec3 later_local{ 0, 7, 0 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world play: " << description << '\n';
	}
	return condition;
}

inline Scene author_scene() {
	return { pin, owner, { { pin, {
			{ parent_object, {}, parent_local, "parent" },
			{ child_object, parent_object, base_local, "child" },
		}, {} } } };
}

inline bool inactive(const PlaySession &play) {
	return !play.active() && play.source_revision() == 0 && play.runtime().epoch() == 0 &&
			play.runtime().snapshot().empty() && play.runtime().find(2) == Handle{};
}

inline bool check_play_isolation() {
	const Target target{ { owner, {}, child_object }, Component::transform, Field::local, {} };
	const Snapshot expected{ { 1, 0, parent_local }, { 2, 1, edited_local } };
	History author{ Draft(author_scene()) };
	World reference;
	if (!check(author.commit(1, { Property{ target, {}, edited_local } }) &&
					author.commit(2, { Property{ target, edited_local, later_local } }) && author.undo(3),
				"authoring fixture starts between two accepted edits") ||
			!check(author.current().spawn(reference) && reference.snapshot() == expected,
					"reference World contains the current authoring records")) {
		return false;
	}

	const auto author_unchanged = [&] {
		const Draft &draft = author.current();
		const Scene &scene = draft.scene();
		if (!check(scene.definitions.size() == 1 && scene.definitions.front().nodes.size() == 2,
					"authoring scene retains its original definition and two nodes")) {
			return false;
		}
		const Definition &definition = scene.definitions.front();
		World copy;
		return check(author.revision() == 4 && author.undo_count() == 1 && author.redo_count() == 1 &&
							draft.revision() == 2 && draft.conflicts().empty() && scene.entry.doc == pin.doc &&
							scene.entry.revision == pin.revision && scene.instance == owner &&
							definition.pin.doc == pin.doc && definition.pin.revision == pin.revision &&
							definition.nodes[1].label == "child" && definition.nodes[1].parent == parent_object &&
							definition.nodes[1].local == base_local && draft.id(target.key) == StableId{ 2 } &&
							draft.explicit_value(target) == edited_local && draft.spawn(copy) && copy.snapshot() == expected,
					"Play preserves author pins, hierarchy, IDs, override, records and both undo/redo depths");
	};

	PlaySession play;
	auto &run = play.runtime();
	if (!check(inactive(play) && play.start(author) && play.source_revision() == 4,
				"first start activates Play at the selected author revision") || !author_unchanged()) {
		return false;
	}
	const auto epoch = run.epoch();
	const Handle parent = run.find(1);
	const Handle child = run.find(2);
	if (!check(epoch != 0 && run.snapshot() == expected && run.alive(parent) && run.alive(child) &&
					!run.alive(reference.find(2)),
				"Play copies authored records into its own World and rejects reference World handles") ||
			!check(run.reparent(child, {}, Preserve::World) && run.destroy(parent),
					"detach the runtime child while preserving its world position, then remove the runtime parent") ||
			!author_unchanged()) {
		return false;
	}

	const Handle temporary = run.create(epoch, 9, { 0, 0, 1 }, child);
	const Snapshot mutated{ { 2, 0, { 2, 5, 0 } }, { 9, 2, { 0, 0, 1 } } };
	if (!check(run.alive(temporary) && !run.alive(parent) && run.snapshot() == mutated,
				"runtime hierarchy edits and spawned entity are visible only in Play") ||
			!check(!play.start(author) && run.epoch() == epoch && run.snapshot() == mutated &&
							play.source_revision() == 4 && run.alive(temporary),
					"duplicate start preserves the mutated runtime and its captured author revision") ||
			!author_unchanged() ||
			!check(play.cancel(epoch) && inactive(play) && !run.alive(child) && !run.alive(temporary) &&
							!run.destroy(temporary) && !run.reparent(child, {}, Preserve::Local) &&
							run.create(epoch, 9) == Handle{} && !play.cancel(epoch),
					"cancellation clears Play and rejects further use of the cancelled generation") ||
			!author_unchanged() ||
			!check(play.start(author) && run.epoch() != 0 && run.epoch() != epoch && play.source_revision() == 4 &&
							run.snapshot() == expected && run.find(9) == Handle{} && !run.alive(child) &&
							!run.alive(temporary) && run.alive(run.find(2)),
					"restart clones authoring again with a fresh epoch and discards previous runtime edits")) {
		return false;
	}

	return check(!play.cancel(epoch) && run.create(epoch, 9) == Handle{} && !run.destroy(child) &&
						!run.reparent(child, {}, Preserve::Local) && run.snapshot() == expected,
				   "old handles and epochs cannot change restarted Play") &&
			author_unchanged() &&
			check(author.redo(4) && author.revision() == 5 && author.undo_count() == 2 && author.redo_count() == 0 &&
							author.current().explicit_value(target) == later_local && run.snapshot() == expected &&
							play.source_revision() == 4,
					"the original redo still works while Play keeps its captured author revision and snapshot") &&
			check(play.cancel(run.epoch()) && inactive(play) &&
							author.undo(5) && author.current().explicit_value(target) == edited_local &&
							author.undo(6) && !author.current().explicit_value(target) && author.redo_count() == 2,
					"after Play stops, the original undo sequence still reaches the inherited value");
}

inline bool check_start_boundaries() {
	PlaySession play;
	auto &run = play.runtime();
	History invalid{ Draft(Scene{ pin, owner, {} }) };
	Draft conflicted(author_scene());
	const Target absent{ { owner, {}, Object{ 99 } }, Component::transform, Field::local, {} };
	if (!check(!play.start(invalid) && inactive(play) && !play.cancel(0),
				"invalid authoring and zero-epoch cancellation leave Play inactive") ||
			!check(conflicted.apply({ 1, absent, {}, edited_local }).has_value() && !conflicted.conflicts().empty(),
					"the unresolved authoring fixture retains its missing-object override")) {
		return false;
	}
	const History unresolved{ conflicted };
	if (!check(!play.start(unresolved) && inactive(play), "unresolved conflicts cannot start Play")) {
		return false;
	}

	{
		const History transient{ Draft(author_scene()) };
		if (!check(play.start(transient), "valid author starts after rejected attempts")) {
			return false;
		}
	}
	const Snapshot original{ { 1, 0, parent_local }, { 2, 1, base_local } };
	if (!check(run.snapshot() == original && run.alive(run.find(2)) &&
					play.cancel(run.epoch()) && inactive(play),
				"Play owns its data and survives destruction of the author history")) {
		return false;
	}

	const History empty{ Draft(Scene{ pin, owner, { { pin, {}, {} } } }) };
	return check(play.start(empty) && play.active() && run.epoch() != 0 && run.snapshot().empty() &&
						play.cancel(run.epoch()) && inactive(play),
			"a valid empty scene has an active Play epoch and cancels normally");
}

} // namespace egp::native_world_test::play_cases

inline bool run_play_cases() {
	using namespace egp::native_world_test::play_cases;
	return check_play_isolation() && check_start_boundaries();
}
