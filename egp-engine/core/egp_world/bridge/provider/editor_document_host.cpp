#ifdef EGP_SELECTED_DESKTOP

#include "editor_document_host.h"

#ifdef TOOLS_ENABLED
#include "document_feed.h"
#include "core/egp_world/document_history.h"

#include <algorithm>
#include <string>
#include <utility>
#endif
#include "editor_document.h"
#include "editor_start_intent.h"

#include <cassert>

namespace egp::bridge {

#ifdef TOOLS_ENABLED
struct ProjectReservations {
	EditorDocumentHost::ProjectFloor floor;
};

class EditorDocumentHost::Document final {
	friend class EditorDocumentHost;
	std::weak_ptr<ProjectReservations> project;
	documents::AuthoringRecord record;
	StableId root;
	std::optional<StableId> player;
	mutable Tab last;

	Document(const std::shared_ptr<ProjectReservations> &owner, documents::AuthoringRecord value,
			StableId root_id, std::optional<StableId> player_id) :
			project(owner), record(std::move(value)), root(root_id), player(player_id) {}
	Document(const Document &) = delete;
	Document &operator=(const Document &) = delete;
};
#endif

struct EditorDocumentHost::State {
#ifdef TOOLS_ENABLED
	std::shared_ptr<ProjectReservations> project;
	bool opened = false;

	// Every accepted image contributes, including ordinary and trial copies.
	// Reopening a lower image can never roll reservations back.
	void accepted(const documents::AuthoringImage &image) noexcept {
		opened = true;
		if (!project) {
			return;
		}
		auto &floor = project->floor;
		floor.stable = std::max(floor.stable, image.high_water);
		floor.instance = std::max(floor.instance, static_cast<std::uint64_t>(image.scene.instance));
		for (const auto &definition : image.scene.definitions) {
			floor.document = std::max(floor.document, static_cast<std::uint64_t>(definition.pin.doc));
			for (const auto &node : definition.nodes) {
				floor.object = std::max(floor.object, static_cast<std::uint64_t>(node.id));
			}
		}
	}
#endif
	std::unique_ptr<GuardedProject> active;
	EditorDocuments documents{ active };
	EditorStartIntent intent;
	Tab running;
	Tab stop_requested;
	Tab discard_tab;
	std::uint64_t discard_cursor = 0;
	bool dispatching = false;

	// Only the host can put an EditorDocuments key into a Tab. Retain its
	// original control block across the C++17 boundary, including after close.
	static EditorDocuments::Tab native(const Tab &tab) noexcept {
		return std::static_pointer_cast<EditorDocuments::Tab::element_type>(tab.key);
	}
};

EditorDocumentHost::EditorDocumentHost() : state(std::make_unique<State>()) {}

EditorDocumentHost::~EditorDocumentHost() noexcept {
	// Main ends its borrow before finalizing EditorNode. A callback must
	// request shutdown and keep the host alive through a refused handback.
	const bool detached = shutdown();
	assert(detached);
	(void)detached;
}

EditorDocumentHost::Tab EditorDocumentHost::open(const documents::AuthoringImage &image) {
	Tab result;
	if (state && !state->dispatching && release_mode() == EditorRelease::Mode::Normal) {
		result.key = state->documents.open(image);
		if (result) {
#ifdef TOOLS_ENABLED
			state->accepted(image);
#endif
			state->discard_tab = {};
			state->intent.current_changed(*this);
		}
	}
	return result;
}

EditorDocumentHost::Tab EditorDocumentHost::open_trial(const documents::AuthoringImage &image) {
	Tab result;
	if (state && !state->dispatching && release_mode() == EditorRelease::Mode::Normal) {
		result.key = state->documents.open_trial(image);
		if (result) {
#ifdef TOOLS_ENABLED
			state->accepted(image);
#endif
			state->discard_tab = {};
			state->intent.current_changed(*this);
		}
	}
	return result;
}

#ifdef TOOLS_ENABLED
namespace {
EditorDocumentHost::Tab open_snapshot(EditorDocumentHost &host, const documents::History &source,
		std::uint64_t revision, RecordOpen mode) {
	if (source.revision() != revision) {
		return {};
	}
	// Save through History, not its current Draft alone. Undone allocations
	// still reserve IDs. Neither an editor preview nor a runtime is copied.
	const auto image = documents::encode_authoring(source);
	if (!image) {
		return {};
	}
	return open_authoring_record(host, documents::make_authoring_record(*image), mode);
}
} // namespace

bool EditorDocumentHost::begin_project(ProjectFloor floor) {
	if (!state || state->dispatching || state->opened || state->project || release_mode() != EditorRelease::Mode::Normal) {
		return false;
	}
	state->project = std::make_shared<ProjectReservations>(ProjectReservations{ floor });
	return true;
}

std::optional<EditorDocumentHost::ProjectFloor> EditorDocumentHost::project_floor() const noexcept {
	if (!state || !state->project) {
		return {};
	}
	return state->project->floor;
}

std::optional<EditorDocumentHost::CreatedDocument> EditorDocumentHost::reopen_created(
		const std::shared_ptr<const Document> &document) {
	if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Normal || !state->project || !document ||
			document->project.lock() != state->project || revision(document->last)) {
		return {};
	}
	auto tab = open_authoring_record(*this, document->record);
	if (!tab) {
		return {};
	}
	// A retained creation record is not a saved document.
	state->documents.mark_created(State::native(tab));
	document->last = tab;
	return CreatedDocument{ std::move(tab), document->root, document->player, document };
}

std::optional<EditorDocumentHost::CreatedDocument> EditorDocumentHost::create_document(const NewDocument &request) {
	if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Normal) {
		return {};
	}
	auto input = request;
	auto next = project_floor();
	if (next) {
		const std::uint64_t count = input.player ? 2 : 1;
		if (input.document || input.instance || input.first_id || input.root.object ||
				(input.player && input.player->node.object) || next->document == UINT64_MAX ||
				next->instance == UINT64_MAX || next->object > UINT64_MAX - count ||
				next->stable > UINT64_MAX - count) {
			return {};
		}
		input.document = ++next->document;
		input.instance = ++next->instance;
		input.root.object = ++next->object;
		if (input.player) {
			input.player->node.object = ++next->object;
		}
		input.first_id = next->stable + 1;
		next->stable += count;
	}
	namespace doc = egp::documents;
	const doc::Pin entry{ doc::Doc{ input.document }, input.revision };
	const doc::Instance instance{ input.instance };
	const auto node = [](const NewNode &source, std::optional<doc::Object> parent) {
		return doc::Node{ doc::Object{ source.object }, parent, { source.x, source.y, source.z }, std::string(source.label) };
	};
	const doc::Key root{ instance, {}, doc::Object{ input.root.object } };
	doc::Definition definition{ entry, { node(input.root, {}) }, {} };
	doc::SceneRoles roles;
	roles.nodes.push_back({ root, std::string(input.root.identity), doc::SceneNodeRole::scene_root, {} });
	if (input.player) {
		const auto &player = *input.player;
		const doc::Key actor{ instance, {}, doc::Object{ player.node.object } };
		const doc::SceneTreeId tree{ std::string(player.tree) };
		const doc::SceneSequenceId task{ std::string(player.sequence) };
		definition.nodes.push_back(node(player.node, root.object));
		roles.nodes.push_back({ actor, std::string(player.node.identity), doc::SceneNodeRole::behavior_player, tree });
		roles.trees.push_back({ tree, task, {}, {} });
		roles.sequences.push_back({ task, {}, {} });
	}

	doc::Scene scene{ entry, instance, {}, std::move(roles) };
	scene.definitions.push_back(std::move(definition));
	doc::Draft draft(std::move(scene), input.first_id);
	// Expansion validates all roles, pins, transforms and the available ID range.
	// Key order can allocate the child before its parent.
	const auto root_id = draft.id(root);
	if (!root_id) {
		return {};
	}
	std::optional<StableId> player_id;
	if (input.player) {
		player_id = draft.id({ instance, {}, doc::Object{ input.player->node.object } });
		if (!player_id) {
			return {};
		}
	}
	const doc::History history(std::move(draft));
	if (next) {
		const auto image = doc::encode_authoring(history);
		if (!image || image->high_water != next->stable) {
			return {};
		}
		// Allocate the retained key and all data before publishing a tab.
		std::shared_ptr<const Document> key(new Document(state->project,
				doc::make_authoring_record(*image), *root_id, player_id));
		auto tab = open_authoring_record(*this, key->record);
		if (!tab) {
			return {};
		}
		state->documents.mark_created(State::native(tab));
		key->last = tab;
		return CreatedDocument{ std::move(tab), *root_id, player_id, std::move(key) };
	}
	auto tab = open_committed(history, history.revision());
	if (!tab) {
		return {};
	}
	state->documents.mark_created(State::native(tab));
	return CreatedDocument{ std::move(tab), *root_id, player_id };
}

EditorDocumentHost::Tab EditorDocumentHost::open_committed(const documents::History &source, std::uint64_t revision) {
	if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Normal) {
		return {};
	}
	return open_snapshot(*this, source, revision, RecordOpen::Edit);
}

std::optional<EditorDocumentHost::DiscardTarget> EditorDocumentHost::discard_target() const {
	const auto tab = current();
	const auto cursor = revision(tab);
	if (!can_discard(tab, cursor)) {
		return {};
	}
	const auto *editor = state->documents.editor(State::native(tab));
	const auto &scene = editor->history().current().scene();
	return DiscardTarget{ tab, cursor, static_cast<std::uint64_t>(scene.entry.doc),
		static_cast<std::uint64_t>(scene.instance) };
}

bool EditorDocumentHost::can_discard(const Tab &tab, std::uint64_t cursor) const {
	const auto mode = release_mode();
	return state && state->project && !state->dispatching && !state->active && !state->running && !state->stop_requested &&
			!state->intent.pending && (mode == EditorRelease::Mode::Normal || mode == EditorRelease::Mode::Blocked) &&
			state->documents.discardable(State::native(tab), cursor);
}

bool EditorDocumentHost::request_discard(const Tab &tab, std::uint64_t cursor) {
	if (!can_discard(tab, cursor) || state->discard_tab) {
		return false;
	}
	state->discard_tab = tab;
	state->discard_cursor = cursor;
	return true;
}

void EditorDocumentHost::cancel_discard() noexcept {
	if (state) {
		state->discard_tab = {};
		state->discard_cursor = 0;
	}
}

std::optional<EditorDocumentHost::Review> EditorDocumentHost::next_unsaved() const {
	if (!state || !state->project || state->dispatching || release_mode() != EditorRelease::Mode::Blocked) {
		return {};
	}
	const auto from = current();
	auto &registry = state->documents;
	const auto &tabs = registry.tabs;
	auto it = tabs.find(State::native(from));
	// Cycle over the existing registry. No retained iterator, second list or new tab.
	for (auto left = tabs.size(); left; --left) {
		if (it == tabs.end() || ++it == tabs.end()) {
			it = tabs.begin();
		}
		Tab to;
		to.key = it->first;
		if (to != from && it->second.local && !it->second.local->playing() &&
				registry.dirty(it->first).value_or(false)) {
			const auto &scene = it->second.local->history().current().scene();
			return Review{ from, to, revision(from), revision(to),
				static_cast<std::uint64_t>(scene.entry.doc), static_cast<std::uint64_t>(scene.instance) };
		}
	}
	return {};
}

bool EditorDocumentHost::review_unsaved(const Review &choice) {
	const auto live = next_unsaved();
	return live && live->from == choice.from && live->from_revision == choice.from_revision &&
			live->to == choice.to && live->to_revision == choice.to_revision &&
			live->document == choice.document && live->instance == choice.instance && select(live->to);
}

EditorDocumentHost::Tab EditorDocumentHost::held_trial() const noexcept {
	if (!state || !state->project || state->dispatching || !state->active || state->stop_requested ||
			release_mode() != EditorRelease::Mode::Blocked) {
		return {};
	}
	return state->running;
}

bool EditorDocumentHost::request_blocked_stop(const Tab &held) noexcept {
	if (!held || held != held_trial()) {
		return false;
	}
	state->stop_requested = held;
	return true;
}

bool EditorDocumentHost::in_dispatch() const noexcept {
	return state && state->dispatching;
}

std::optional<Status> EditorDocumentHost::drain_blocked_stop() noexcept {
	if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Blocked || !state->stop_requested) {
		return {};
	}
	const Tab held = state->stop_requested;
	state->stop_requested = {};
	// stop checks the running key, registry borrow and Main's matching owner.
	return stop(held);
}

bool EditorDocumentHost::confirm_discard() {
	if (!state || !state->discard_tab) {
		return false;
	}
	const Tab tab = state->discard_tab;
	const auto cursor = state->discard_cursor;
	cancel_discard();
	return can_discard(tab, cursor) && close(tab);
}

std::vector<EditorDocumentHost::TabChoice> EditorDocumentHost::document_tabs() const {
	std::vector<TabChoice> rows;
	if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Normal) {
		return rows;
	}
	auto &registry = state->documents;
	for (const auto &[key, entry] : registry.tabs) {
		const auto *editor = registry.editor(key);
		if (!editor) {
			continue;
		}
		Tab tab;
		tab.key = key;
		const auto &history = editor->history();
		const auto &scene = history.current().scene();
		rows.push_back({ tab, history.revision(), static_cast<std::uint64_t>(scene.entry.doc),
				static_cast<std::uint64_t>(scene.instance), entry.display_order, !entry.local,
				bool(entry.copied_from), tab == state->running });
	}
	std::sort(rows.begin(), rows.end(), [](const TabChoice &a, const TabChoice &b) { return a.order < b.order; });
	return rows;
}

bool EditorDocumentHost::navigate(const Tab &from, std::uint64_t cursor, const TabChoice &to) {
	if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Normal ||
			from != current() || (from ? !cursor || revision(from) != cursor : cursor != 0) ||
			!to.tab || !to.revision || revision(to.tab) != to.revision) {
		return false;
	}
	return select(to.tab);
}

bool EditorDocumentHost::can_close_copy(const Tab &tab, std::uint64_t cursor) const {
	if (!state || state->dispatching || state->active || state->running || state->stop_requested ||
			state->intent.pending || release_mode() != EditorRelease::Mode::Normal ||
			!tab || tab != current() || !state->documents.current_trial_available()) {
		return false;
	}
	auto &registry = state->documents;
	const auto found = registry.tabs.find(State::native(tab));
	if (found == registry.tabs.end()) {
		return false;
	}
	const auto &entry = found->second;
	const auto source = registry.tabs.find(entry.copied_from);
	const auto *editor = registry.editor(found->first);
	return source != registry.tabs.end() && source->second.local && !entry.created && !entry.local &&
			editor && !editor->playing() && cursor == entry.opened_revision && editor->history().revision() == cursor;
}

bool EditorDocumentHost::close_copy(const Tab &tab, std::uint64_t cursor) {
	return can_close_copy(tab, cursor) && close(tab);
}

bool EditorDocumentHost::can_copy_document(const Tab &tab, std::uint64_t revision) const {
	if (!state || state->dispatching || state->active || state->stop_requested ||
			release_mode() != EditorRelease::Mode::Normal || !tab || tab != current() ||
			state->documents.current_trial_available()) {
		return false;
	}
	const auto *editor = state->documents.editor(State::native(tab));
	return editor && !editor->playing() && editor->history().revision() == revision;
}

std::vector<EditorDocumentHost::ActorChoice> EditorDocumentHost::trial_actors(const Tab &tab, std::uint64_t revision) const {
	std::vector<ActorChoice> choices;
	if (!state || state->dispatching || state->stop_requested || release_mode() != EditorRelease::Mode::Normal ||
			!tab || tab != current() || !state->documents.current_trial_available()) {
		return choices;
	}
	const auto *editor = state->documents.editor(State::native(tab));
	if (!editor || editor->playing() || editor->history().revision() != revision) {
		return choices;
	}
	const auto &draft = editor->history().current();
	const auto &scene = draft.scene();
	if (scene.roles) {
		// Draft expansion already verifies the single role root and tree links.
		// Resolve every full authored key in this copy, never by display text.
		for (const auto &node : scene.roles->nodes) {
			if (node.role != documents::SceneNodeRole::behavior_player) {
				continue;
			}
			const auto id = draft.id(node.key);
			if (id) {
				const auto member = draft.member(*id);
				if (member && member->owner == scene.instance && member->placed_root != *id) {
					choices.push_back({ *id, node.identity });
				}
			}
		}
	}
	return choices;
}

bool EditorDocumentHost::pick_trial_actor(const Tab &tab, std::uint64_t revision, const ActorChoice &actor) {
	// Validate before select. A failed choice must not displace a previous pick.
	for (const auto &candidate : trial_actors(tab, revision)) {
		if (candidate.id == actor.id && candidate.identity == actor.identity) {
			return pick(tab, revision, candidate.id);
		}
	}
	return false;
}

EditorDocumentHost::Tab EditorDocumentHost::open_trial_copy(const Tab &source, std::uint64_t revision) {
	if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Normal || !source || source != current() || state->active) {
		return {};
	}
	const auto *editor = state->documents.editor(State::native(source));
	if (!editor || editor->playing()) {
		return {};
	}
	// Only an ordinary editor source grants disposable-copy provenance.
	const auto origin = State::native(source);
	const auto source_entry = state->documents.tabs.find(origin);
	if (source_entry == state->documents.tabs.end()) {
		return {};
	}
	const bool authored = bool(source_entry->second.local);
	auto copy = open_snapshot(*this, editor->history(), revision, RecordOpen::SelectedTrial);
	if (copy && authored) {
		const auto entry = state->documents.tabs.find(State::native(copy));
		if (entry != state->documents.tabs.end()) {
			entry->second.copied_from = origin;
		}
	}
	return copy;
}
#endif

EditorDocumentHost::Tab EditorDocumentHost::current() const noexcept {
	Tab result;
	if (state) {
		result.key = state->documents.current();
	}
	return result;
}

bool EditorDocumentHost::select(const Tab &tab) {
	if (!state || state->dispatching) {
		return false;
	}
	if (release_mode() != EditorRelease::Mode::Normal) {
		if (release_mode() != EditorRelease::Mode::Blocked || !state->project ||
				!state->documents.dirty(State::native(tab)).value_or(false)) {
			return false;
		}
		const auto *editor = state->documents.editor(State::native(tab));
		if (!editor || editor->playing()) {
			return false;
		}
	}
	if (!state->documents.select(State::native(tab))) {
		return false;
	}
	state->discard_tab = {};
	state->intent.current_changed(*this);
	return true;
}

bool EditorDocumentHost::close(const Tab &tab) {
	if (!state || state->dispatching || !state->documents.close(State::native(tab))) {
		return false;
	}
	state->discard_tab = {};
	state->intent.current_changed(*this);
	return true;
}

std::uint64_t EditorDocumentHost::revision(const Tab &tab) const {
	if (state && !state->dispatching) {
		if (const auto *editor = state->documents.editor(State::native(tab))) {
			return editor->history().revision();
		}
	}
	return 0;
}

bool EditorDocumentHost::pick(const Tab &tab, std::uint64_t revision, std::uint64_t stable_id) {
	if (!state || state->dispatching || release_mode() != EditorRelease::Mode::Normal || !tab || tab != current()) {
		return false;
	}
	auto *editor = state->documents.editor(State::native(tab));
	if (!editor || !editor->select(revision, stable_id)) {
		return false;
	}
	cancel_start();
	return true;
}

bool EditorDocumentHost::trial_actor_selected() const {
	if (!state || state->dispatching || !state->documents.current_trial_available()) {
		return false;
	}
	auto *editor = state->documents.editor(state->documents.current());
	if (!editor || editor->playing()) {
		return false;
	}
	const auto &draft = editor->history().current();
	const auto &roles = draft.scene().roles;
	if (!roles) {
		return false;
	}
	const auto selection = editor->selection();
	if (!selection) {
		return false;
	}
	const auto &row = selection->root.row;
	for (const auto &node : roles->nodes) {
		if (node.role == documents::SceneNodeRole::behavior_player &&
				!(node.key < row.key) && !(row.key < node.key) && draft.id(node.key) == row.id) {
			return true;
		}
	}
	return false;
}

bool EditorDocumentHost::request_start() {
	if (state && state->stop_requested) {
		return false;
	}
	return release.mode() == EditorRelease::Mode::Normal && state && !state->dispatching && state->intent.request(*this);
}

void EditorDocumentHost::cancel_start() noexcept {
	if (state) {
		state->intent.cancel();
	}
}

bool EditorDocumentHost::can_stop_trial() const noexcept {
	return state && (state->running || state->intent.pending.has_value());
}

void EditorDocumentHost::request_stop() noexcept {
	// A queued gesture has no running tab. Cancel it even in that case.
	cancel_start();
	if (state && state->running && release_mode() == EditorRelease::Mode::Normal) {
		state->stop_requested = state->running;
	}
}

std::optional<Status> EditorDocumentHost::drain_start() {
	if (!state || release_mode() != EditorRelease::Mode::Normal) {
		return std::nullopt;
	}
	if (state->dispatching) {
		return Status::Refused;
	}
	if (state->stop_requested) {
		const Tab requested = state->stop_requested;
		state->stop_requested = {};
		// Refusal retains ownership. A later explicit gesture can retry.
		return stop(requested);
	}
	return state->intent.dispatch(*this);
}

Status EditorDocumentHost::begin(const Tab &tab, std::uint64_t initiating_revision) noexcept {
	if (!state) {
		return Status::Closed;
	}
	cancel_start();
	if (release.mode() != EditorRelease::Mode::Normal || state->dispatching || state->active) {
		return Status::Refused;
	}
	state->discard_tab = {};
	const Tab issuing = tab;
	state->dispatching = true;
	const auto result = state->documents.begin(State::native(issuing), initiating_revision);
	if (result == Status::Ok) {
		state->running = issuing;
	}
	state->dispatching = false;
	return result;
}

Status EditorDocumentHost::stop(const Tab &tab) noexcept {
	if (!state) {
		return Status::Closed;
	}
	if (state->dispatching || !tab || tab != state->running) {
		return Status::Refused;
	}
	state->dispatching = true;
	const auto result = state->documents.stop(State::native(tab));
	if (result == Status::Ok) {
		cancel_start();
		state->stop_requested = {};
		state->running = {};
	}
	state->dispatching = false;
	return result;
}

Status EditorDocumentHost::observe(const Tab &tab, Info &out) const noexcept {
	out = {};
	if (!state || !state->active) {
		return Status::Closed;
	}
	if (state->dispatching || !tab || tab != state->running) {
		return Status::Refused;
	}
	const auto *commands = state->active->commands();
	return commands ? commands->observe(out) : Status::Closed;
}

bool EditorDocumentHost::has_unsaved() const noexcept {
	return state && state->documents.has_unsaved();
}

bool EditorDocumentHost::needs_handback() const noexcept {
	return state && (state->dispatching || state->active || !state->documents.empty() ||
			release.mode() != EditorRelease::Mode::Normal);
}

bool EditorDocumentHost::retry_shutdown() noexcept {
	return state && !state->dispatching && !state->stop_requested && release.retry();
}

bool EditorDocumentHost::finish_desktop(bool keep_changes) noexcept {
	// A pending ordinary Stop must not turn into a blocked-mode request.
	if (state && release_mode() == EditorRelease::Mode::Normal) {
		state->stop_requested = {};
	}
	if (state) {
		state->discard_tab = {};
	}
	cancel_start();
	return release.finish(state && state->dispatching, [this, keep_changes]() noexcept {
		return !keep_changes && shutdown();
	});
}

bool EditorDocumentHost::shutdown() noexcept {
	if (!state) {
		return true;
	}
	cancel_start();
	if (state->dispatching || has_unsaved()) {
		return false;
	}
	if (state->active && (stop(state->running) != Status::Ok || has_unsaved())) {
		return false;
	}
	state.reset();
	return true;
}

} // namespace egp::bridge

#endif
