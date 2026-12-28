#include "authoring_publication.h"

#include <utility>

namespace egp::documents {

AuthoringPublisher::AuthoringPublisher(const History &owner, LevelTransition &coordinator) :
		source(owner), destination(coordinator) {}

AuthoringPublisher::~AuthoringPublisher() {
	if (pending.ticket) {
		(void)destination.cancel_for(this, pending.ticket);
	}
}

bool AuthoringPublisher::current(const Record &record) const {
	const Scene &scene = source.current().scene();
	return source.revision() == record.revision && scene.instance == record.instance &&
			scene.entry.doc == record.entry.doc && scene.entry.revision == record.entry.revision;
}

AuthoringPublisher::Ticket AuthoringPublisher::prepare(std::vector<Cell> cells, const ComponentSnapshot &seeds) {
	if (pending.ticket) {
		return 0;
	}
	const Draft &draft = source.current();
	Record candidate{ source.revision(), draft.scene().entry, draft.scene().instance, 0 };
	candidate.ticket = destination.prepare_for(this, draft, std::move(cells), seeds);
	if (candidate.ticket) {
		pending = candidate;
	}
	return candidate.ticket;
}

bool AuthoringPublisher::cancel(Ticket ticket) {
	if (!ticket || pending.ticket != ticket) {
		return false;
	}
	pending = {};
	return destination.cancel_for(this, ticket);
}

bool AuthoringPublisher::publish(Ticket ticket) {
	if (!ticket || pending.ticket != ticket) {
		return false;
	}
	// A missed tick or an intervening edit consumes this attempt. Never
	// associate a fresh revision with an already prepared destination.
	if (!current(pending) || !destination.publish_for(this, ticket)) {
		(void)cancel(ticket);
		return false;
	}
	active = pending;
	pending = {};
	return true;
}

std::optional<AuthoringPublication> AuthoringPublisher::resolve(const History &host,
		LevelTransition &levels, Ticket ticket) const {
	if (&host != &source || &levels != &destination || !ticket || active.ticket != ticket || !current(active)) {
		return {};
	}
	const World *world = destination.world();
	const CellLifecycle *cells = destination.cells();
	if (!world || world->epoch() != ticket || destination.instance() != active.instance || !cells || !cells->valid()) {
		return {};
	}
	return AuthoringPublication{ source, active.revision, destination, active.ticket };
}

} // namespace egp::documents
