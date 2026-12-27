#pragma once

#include "authoring_availability.h"

namespace egp {
class CharacterTrip;
}

namespace egp::documents {

// Use at editor structural barriers. Both owners outlive this publisher.
// Drive its pending ticket exclusively through publish or cancel here.
class AuthoringPublisher {
public:
	using Ticket = LevelTransition::Ticket;

	AuthoringPublisher(const History &owner, LevelTransition &coordinator);
	~AuthoringPublisher();
	AuthoringPublisher(const AuthoringPublisher &) = delete;
	AuthoringPublisher &operator=(const AuthoringPublisher &) = delete;

	[[nodiscard]] Ticket prepare(std::vector<Cell> cells, const ComponentSnapshot &seeds = {});
	[[nodiscard]] bool cancel(Ticket ticket);
	[[nodiscard]] bool publish(Ticket ticket);

	// Consume immediately with the existing availability or selection API.
	[[nodiscard]] std::optional<AuthoringPublication> resolve(const History &host,
			LevelTransition &levels, Ticket ticket) const;

private:
	friend class egp::CharacterTrip;
	[[nodiscard]] Ticket publish_resident(std::uint64_t revision, const WorldCheckpoint &image, Cell cell);

	struct Record {
		std::uint64_t revision;
		Pin entry;
		Instance instance;
		Ticket ticket;
	};

	const History &source;
	LevelTransition &destination;
	Record pending{};
	Record active{};

	bool current(const Record &record) const;
};

} // namespace egp::documents
