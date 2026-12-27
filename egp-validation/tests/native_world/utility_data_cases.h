#pragma once

#include "core/egp_world/authoring_image.h"
#include "core/egp_world/authoring_json_writer.h"
#include "core/egp_world/lifecycle.h"
#include "core/egp_world/utility_selection.h"
#include "scene_role_writer_cases.h"

#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace egp::native_world_test::utility_data_cases {

namespace fixture = scene_role_writer_cases;
enum class Trial { Legacy, Roles, WrongVersion };

inline bool exercise(Trial trial) {
	using State = Lifecycle::State;
	const bool legacy = trial == Trial::Legacy;
	const bool fail = trial == Trial::WrongVersion;
	const auto expected = legacy ? fixture::v1 : fixture::v2;

	// These slots and all callback observations outlive the graph.
	std::optional<documents::AuthoringImage> image;
	std::optional<std::string> text;
	unsigned projected = 0, written = 0, released_text = 0, released_image = 0;
	bool refused = false, ordered = true;

	Lifecycle::Service scene{ "scene_document", {}, [&] {
		++projected;
		auto candidate = legacy ? fixture::project(std::nullopt) : fixture::project(fixture::graph());
		if (!candidate || candidate->version != (legacy ? 1u : 2u) || candidate->scene.roles.has_value() != !legacy) {
			return false;
		}
		image.emplace(std::move(*candidate));
		return true;
	}, [&]() noexcept {
		ordered &= image.has_value() && !text;
		image.reset();
		++released_image;
	} };
	// Both registration and lexical order put the writer first. Only the
	// dependency can make the typed document available before the write.
	Lifecycle::Service writer{ "egp_data", { "scene_document" }, [&] {
		if (!image || text) {
			return false;
		}
		++written;
		if (fail) {
			auto wrong = *image;
			wrong.version = 1;
			text = data::write_authoring_json(wrong);
			refused = !text;
		} else {
			text = data::write_authoring_json(*image);
		}
		return text.has_value();
	}, [&]() noexcept {
		ordered &= image.has_value() && text.has_value() && *text == expected;
		text.reset();
		++released_text;
	} };

	const UtilitySelection selection{ UtilityPresence::Required };
	const auto missing = check_utilities(selection, std::vector<Lifecycle::Service>{ scene });
	const auto duplicate = check_utilities(selection, std::vector<Lifecycle::Service>{ writer, scene, writer });
	std::vector<Lifecycle::Service> rows{ writer, scene };
	const auto selected = check_utilities(selection, rows);
	if (missing.data != UtilityStatus::Missing || missing.matches_selected() ||
			duplicate.data != UtilityStatus::Duplicate || duplicate.matches_selected() ||
			selected.data != UtilityStatus::Present || !selected.matches_selected() ||
			projected || written || released_text || released_image || image || text) {
		return false;
	}

	const auto released = [&] {
		return ordered && !image && !text && projected == 1 && written == 1 &&
				released_image == 1 && released_text == (fail ? 0u : 1u) && refused == fail;
	};
	{
		Lifecycle graph(std::move(rows));
		const bool started = graph.start();
		if (fail) {
			if (started || graph.state() != State::Failed || !released()) {
				return false;
			}
		} else if (!started || graph.state() != State::Running || !image || !text || *text != expected ||
				projected != 1 || written != 1 || released_image || released_text) {
			return false;
		}
		const auto terminal = fail ? State::Failed : State::Stopped;
		graph.stop();
		if (graph.state() != terminal || !released()) {
			return false;
		}
		graph.stop();
		if (graph.start() || graph.state() != terminal || !released()) {
			return false;
		}
	}
	return released();
}

} // namespace egp::native_world_test::utility_data_cases

inline bool run_utility_data_cases() {
	namespace cases = egp::native_world_test::utility_data_cases;
	const bool legacy = cases::exercise(cases::Trial::Legacy);
	const bool roles = cases::exercise(cases::Trial::Roles);
	const bool rollback = cases::exercise(cases::Trial::WrongVersion);
	return legacy && roles && rollback;
}
