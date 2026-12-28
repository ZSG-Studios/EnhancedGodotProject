#pragma once

#include "authoring_image.h"
#include "authoring_json_writer.h"
#include "editor_data_owner.h"
#include "editor_session.h"

#include <optional>
#include <string>

namespace egp::data {

// Call on the editor thread between transactions. The returned document owns
// its bytes independently of the session and the owner's startup observation.
[[nodiscard]] inline std::optional<std::string> serialize_current(
		const EditorDataOwner &owner, const documents::EditorSession &editor) {
	if (owner.observe().status != EditorDataStatus::Ready) {
		return std::nullopt;
	}
	const auto image = documents::encode_authoring(editor.history());
	return image ? write_authoring_json(*image) : std::nullopt;
}

} // namespace egp::data
