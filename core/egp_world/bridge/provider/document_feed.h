#pragma once

#if defined(TOOLS_ENABLED) && defined(EGP_SELECTED_DESKTOP)

#include "editor_document_host.h"
#include "core/egp_world/authoring_record.h"

namespace egp::bridge {

enum class RecordOpen { Edit, SelectedTrial };

// Synchronous C++23 editor command. The host owns strict reopen and tab
// publication. Opening a trial does not select an actor or request Play.
[[nodiscard]] inline EditorDocumentHost::Tab open_authoring_record(EditorDocumentHost &host,
		const documents::AuthoringRecord &record, RecordOpen mode = RecordOpen::Edit) {
	const auto image = documents::make_authoring_image(record);
	if (!image) {
		return {};
	}
	switch (mode) {
		case RecordOpen::Edit:
			return host.open(*image);
		case RecordOpen::SelectedTrial:
			return host.open_trial(*image);
	}
	return {};
}

} // namespace egp::bridge

#endif
