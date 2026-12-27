#pragma once

#include "authoring_publication.h"
#include "cell_link_values.h"

#include <optional>
#include <vector>

namespace egp {

// Trusted coordinator, at a settled barrier. Bound to one published level.
// No retained providers, handles or cached availability. Resolve again after
// every structural change. This read-only check cannot veto an unload.
class CellLinkColumn final {
public:
	[[nodiscard]] static std::optional<CellLinkColumn> bind(const documents::AuthoringPublisher &publisher,
			const documents::History &host, LevelTransition &levels, LevelTransition::Ticket ticket,
			documents::Pin entry, CellLinkField schema, std::vector<CellLinkBinding> bindings);

	[[nodiscard]] CellLinkResult resolve(const documents::AuthoringPublisher &publisher,
			const documents::History &host, LevelTransition &levels, Handle source,
			TypeId type, documents::Field field) const;

	const CellLinkField &declaration() const { return schema; }
	const std::vector<CellLinkBinding> &rows() const { return bindings; }

private:
	CellLinkColumn(LevelTransition::Ticket epoch, documents::Pin pin, CellLinkField declaration,
			std::vector<CellLinkBinding> ordered);

	const LevelTransition::Ticket ticket;
	const documents::Pin entry;
	const CellLinkField schema;
	const std::vector<CellLinkBinding> bindings;
};

} // namespace egp
