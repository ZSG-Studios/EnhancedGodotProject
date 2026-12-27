#include "mixed_play.h"
#include "editor_launch_input.h"
#include "editor_setup.h"

#include <cstdio>
#include <utility>

namespace mixed_play {
using namespace play_cases;

static bool edit_and_undo(doc::EditorSession &editor, Count revision) {
	const auto picked = fixture::pick_actor(editor, fixture::pose_a);
	return picked && editor.set_local(picked->selection.token, fixture::pose_b.local) &&
			editor.undo(revision + 1) && pick(editor);
}

static bool run(Copy &old, Copy &fresh) {
	auto editor = fixture::make_editor();
	auto peer = fixture::make_editor();
	if (!editor || !peer) {
		return false;
	}
	const auto original = editor->history().revision();
	if (peer->history().revision() != original || !edit_and_undo(*editor, original) ||
			!edit_and_undo(*peer, original)) {
		return false;
	}
	auto owner = EditorPlayOwner::acquire(*editor);
	auto foreign = EditorPlayOwner::acquire(*peer);
	if (!owner || !foreign || EditorPlayOwner::acquire(*editor) || editor->start_play()) {
		return false;
	}
	auto &p = owner->commands();
	auto &q = foreign->commands();
	const HistoryWitness history(*editor);
	const HistoryWitness other(*peer);
	if (history.revision != other.revision || !history.image || !other.image ||
			!fixture::images::same_image(*history.image, *other.image)) {
		return false;
	}
	const auto start = [&](Count revision, Bindings roles) {
		const EditorLaunchInput input(*owner, revision, std::move(roles));
		return launch(p, input);
	}; // Each input dies before the next observation.
	if (history.revision != original + 2 || start(original, assigned()) != Status::Refused ||
			p.selected_id() || start(history.revision, { { nested::root, 71 }, { nested::unassigned, 19 } }) != Status::Refused ||
			p.selected_id() || !history.unchanged()) {
		return false;
	}
	const auto current = [&] { return start(history.revision, assigned()); };
	{
		const EditorLaunchInput input(*owner, history.revision, assigned());
		if (!retry_matching(q, p, input) || !inactive(*editor) || !inactive(*peer) ||
				!history.unchanged() || !other.unchanged()) {
			return false;
		}
	}
	const auto id = p.selected_id();
	if (!id || current() != Status::Refused || p.selected_id() != id || !inactive(*editor) ||
			!first_tick(p, old) || !history.unchanged() || p.stop_selected(id) != Status::Ok) {
		return false;
	}
	// The same opaque command must survive a foreign refusal. Neither the
	// editor nor its receipt is exposed to the C++17 launcher.
	DetachReceipt receipt;
	{
		const EditorLaunchInput input(*owner, history.revision, assigned(), nested::actor, 19, receipt);
		if (launch(q, input) != Status::Refused || receipt.armed() || p.selected_id() || q.selected_id() ||
				!history.unchanged() || !other.unchanged() || launch(p, input) != Status::Ok ||
				!receipt.armed() || receipt.consumed()) {
			return false;
		}
	}
	const auto command_id = p.selected_id();
	if (!command_id || command_id == id || !detached_tick(p) || receipt.emissions() != 1 ||
			p.stop_selected(command_id) != Status::Ok || receipt.emissions() != 1 ||
			!history.unchanged() || !other.unchanged() ||
			p.start_play() != Status::Ok) {
		return false;
	}
	const auto epoch = p.play_epoch();
	if (!local(*editor, epoch) || editor->stop_play(epoch) || current() != Status::Refused || p.selected_id() ||
			!local(*editor, epoch) || !history.unchanged() || p.stop_play(epoch) != Status::Ok ||
			!pick(*editor) || current() != Status::Ok || !inactive(*editor)) {
		return false;
	}
	return p.selected_id() != command_id && replace_and_close(p, old, id, fresh) && current() == Status::Closed &&
			!p.selected_id() && inactive(*editor) && history.unchanged() &&
			!q.selected_id() && inactive(*peer) && other.unchanged();
}
} // namespace mixed_play

int main() {
	mixed_play::Copy old{}, fresh{};
	if (!mixed_play::run(old, fresh) || !mixed_play::retained(old, fresh)) {
		std::fputs("mixed_play_guard FAIL\n", stderr);
		return 1;
	}
	std::puts("mixed_play_guard PASS");
	return 0;
}
