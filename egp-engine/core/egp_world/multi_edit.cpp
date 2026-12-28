#include "multi_edit.h"

#include <algorithm>
#include <utility>

namespace egp::documents {
namespace {

// Resolve the selected subtree against the Inspector's current preorder.
// No label, row index or prefab-local object number is an entity identity.
std::optional<std::vector<LocalMember>> resolve(EditorSession &editor, const HierarchySelection &selected) {
	const auto tree = editor.hierarchy();
	if (!tree || !tree->conflicts.empty() || selected.ids.size() < 2) {
		return {};
	}
	auto row = std::find_if(tree->rows.begin(), tree->rows.end(), [&](const HierarchyRow &candidate) {
		return candidate.id == selected.root.row.id;
	});
	const Draft &draft = editor.history().current();
	std::vector<LocalMember> members;
	members.reserve(selected.ids.size());
	for (StableId id : selected.ids) {
		if (row == tree->rows.end() || row->id != id || draft.id(row->key) != id) {
			return {};
		}
		Target target{ row->key, Component::transform, Field::local, {} };
		const auto before = draft.explicit_value(target);
		members.push_back({ id, std::move(target), row->inherited, before, before.value_or(row->inherited) });
		++row;
	}
	return members;
}

} // namespace

std::optional<MultiEditView> MultiEdit::begin(std::uint64_t expected_revision) {
	if (editor.playing() || expected_revision != editor.history().revision()) {
		return {};
	}
	auto selected = editor.selection();
	if (!selected) {
		return {};
	}
	auto members = resolve(editor, *selected);
	if (!members) {
		return {};
	}
	const LocalMember &first = members->front();
	bool mixed = false;
	bool mixed_overrides = false;
	for (const LocalMember &member : *members) {
		mixed = mixed || member.effective != first.effective;
		mixed_overrides = mixed_overrides || member.explicit_value != first.explicit_value;
	}
	const std::optional<Vec3> common = mixed ? std::nullopt : std::optional<Vec3>{ first.effective };
	pending = std::make_shared<const HierarchySelection>(std::move(*selected));
	revision = expected_revision;
	staged = false;
	return MultiEditView{ MultiEditToken(pending), std::move(*members), mixed, common, mixed_overrides };
}

bool MultiEdit::current(const MultiEditToken &token) const {
	if (!pending || pending != token.selection || editor.playing() || revision != editor.history().revision()) {
		return false;
	}
	const auto selected = editor.selection();
	return selected && selected->ids == pending->ids;
}

bool MultiEdit::stage(const MultiEditToken &token, std::optional<Vec3> next) {
	if (!pending || pending != token.selection) {
		return false;
	}
	// A rejected replacement must never accidentally commit an earlier value.
	staged = false;
	if (!current(token)) {
		return false;
	}
	const auto members = resolve(editor, *pending);
	auto saved = editor.history().current().save();
	if (!members || !saved) {
		return false;
	}
	Draft candidate(std::move(*saved));
	bool changed = false;
	for (const auto &member : *members) {
		if (member.explicit_value == next) {
			continue;
		}
		if (!candidate.apply({ candidate.revision(), member.target, member.explicit_value, next }) ||
				!candidate.conflicts().empty()) {
			return false;
		}
		changed = true;
	}
	value = next;
	staged = changed;
	return changed;
}

bool MultiEdit::set_local(const MultiEditToken &token, Vec3 local) {
	return stage(token, local);
}

bool MultiEdit::clear_local(const MultiEditToken &token) {
	return stage(token, {});
}

bool MultiEdit::cancel(const MultiEditToken &token) {
	if (!pending || pending != token.selection) {
		return false;
	}
	pending.reset();
	staged = false;
	return true;
}

bool MultiEdit::commit(const MultiEditToken &token) {
	if (!staged || !current(token)) {
		return false;
	}
	// The original hierarchy token also checks same-ID reselection and Play
	// exit. Only EditorSession can publish the batch and invalidate its drag.
	auto selected = std::move(pending);
	staged = false;
	return value ? editor.set_local(selected->token, *value) : editor.clear_local(selected->token);
}

} // namespace egp::documents
