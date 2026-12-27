#pragma once

#include "character_authored_source.h"
#include "character_receiver_cases.h"
#include "core/egp_world/character_publication.h"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::character_authored_donor {

namespace f = character_receiver_cases;

struct Startup {
	documents::Draft draft;
	documents::AuthoringReference root, actor, peer;
	StableId floor;
};

// Keep this owner alive until any subsequent trip is destroyed. The applied
// receiver borrows the registry and is destroyed first.
struct Donor {
	character_authored_source::AuthoredSource authored;
	Startup startup;
	std::uint64_t source_revision;
	TypeRegistry types;
	std::unique_ptr<CharacterOrigin> origin;
	std::optional<f::Donor> initial;
	std::optional<CharacterCheckpoint> settled;
	std::unique_ptr<CharacterReceiver> applied;

	Donor(character_authored_source::AuthoredSource input, Startup retained) :
			authored(std::move(input)), startup(std::move(retained)), source_revision(authored.after->revision()) {}
};

inline bool launch(Donor &donor, std::size_t workers) {
	if (donor.origin || donor.applied || donor.initial || !donor.authored.before) {
		return false;
	}
	const auto &origin = donor.startup;
	RuntimeConfig config;
	config.duration = 100;
	config.max_ticks_per_batch = 1;
	config.workers = workers;
	config.types = { f::schema.link, f::schema.vector, f::schema.opaque };
	config.components = {
		{ origin.root.id, f::schema.link.id, origin.actor.id },
		{ origin.actor.id, f::schema.vector.id, f::motion },
		{ origin.actor.id, f::schema.opaque.id, origin.actor.id, f::disabled },
		{ origin.peer.id, f::schema.opaque.id, origin.actor.id },
	};
	Standalone source;
	donor.origin = CharacterOrigin::start(source, *donor.authored.before, origin.root, origin.actor, std::move(config));
	if (!donor.origin) {
		return false;
	}
	const auto timers = RuntimeTimers::attach_bounded(source, 1);
	if (!timers || timers->schedule(origin.root.id, origin.actor.id, f::event.version, f::event.cause, 50) != f::event.id) {
		return false;
	}
	for (unsigned tick = 1; tick <= 20; ++tick) {
		if (!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}) {
			return false;
		}
	}
	const auto saved = timers->capture(source);
	if (!saved || saved->world().tick != 20 || origin.draft.activation_snapshot() != saved->world().records ||
			saved->timers() != TimerSnapshot{ 20, 100, 1, { { f::event, 3000 } } }) {
		return false;
	}
	donor.initial = f::Donor{ { f::record, origin.root.id, origin.actor.id, *saved }, source.world()->find(origin.root.id),
		source.world()->find(origin.actor.id), source.world()->find(origin.peer.id) };
	donor.applied = donor.origin->reopen(source, *timers, donor.types, f::record, f::schema, f::event, workers);
	return donor.applied != nullptr;
}

inline std::unique_ptr<Donor> make(std::size_t workers) {
	auto input = character_authored_source::make();
	if (!input || input->selection.members.size() != 2) {
		return {};
	}
	const auto &draft = input->before->current();
	const auto root = capture_authoring_reference(draft, input->selection.root.source.key);
	const auto actor = capture_authoring_reference(draft, input->prior_actor.key);
	const auto peer = capture_authoring_reference(draft, input->selection.members[1].source.key);
	const auto fresh = input->after->current().id(input->selected.key);
	if (!root || !actor || !peer || root->id != f::player || actor->id != f::original || peer->id != f::peer ||
			!fresh || *fresh != f::replacement || *fresh <= draft.high_water() || draft.id(input->selected.key) ||
			input->selection.members.front().source.id != *fresh) {
		return {};
	}
	Startup startup{ draft, *root, *actor, *peer, draft.high_water() };
	auto donor = std::make_unique<Donor>(std::move(*input), std::move(startup));
	auto &types = donor->types;
	if (types.register_type(f::schema.link) != RegistrationResult::Added ||
			types.register_type(f::schema.vector) != RegistrationResult::Added ||
			types.register_type(f::schema.opaque) != RegistrationResult::Added || !types.freeze()) {
		return {};
	}
	if (!launch(*donor, workers) || !donor->initial) {
		return {};
	}
	// Only the reopened receiver and owned values survive the startup session.
	auto &receiver = donor->applied;
	const auto reopened = receiver->capture();
	if (!reopened || receiver->tick() != 20 || receiver->held() ||
			reopened->timed.world() != donor->initial->saved.timed.world() ||
			reopened->timed.timers() != donor->initial->saved.timed.timers()) {
		return {};
	}
	const Handle p = receiver->find(root->id), a = receiver->find(actor->id), q = receiver->find(peer->id);
	if (!p.epoch || a.epoch != p.epoch || q.epoch != p.epoch || !donor->initial->owner.epoch ||
			p.epoch == donor->initial->owner.epoch || donor->initial->actor.epoch != donor->initial->owner.epoch ||
			donor->initial->bystander.epoch != donor->initial->owner.epoch) {
		return {};
	}
	auto journal = receiver->events();
	const auto unchanged = [&] {
		return receiver->find(root->id) == p && receiver->find(actor->id) == a && receiver->find(peer->id) == q &&
				receiver->find(*fresh) == Handle{} && f::same_record(receiver->record()) && receiver->events() == journal &&
				receiver->rows(41) == std::vector<ComponentRow>{ { root->id, p, actor->id } } &&
				receiver->rows(42) == std::vector<ComponentRow>{ { actor->id, a, f::motion } } &&
				receiver->rows(43) == std::vector<ComponentRow>{ { actor->id, a, actor->id, f::disabled }, { peer->id, q, actor->id } };
	};
	for (FixedStep::Count tick = 21; tick < 50; ++tick) {
		if (!receiver->step_one() || receiver->tick() != tick || receiver->held() || !unchanged()) {
			return {};
		}
	}
	const auto held = [&] {
		return receiver->tick() == 50 && receiver->held() == TimerDelivery{ 50, f::event } && unchanged();
	};
	if (!receiver->step_one() || !held() || receiver->retry_replace(peer->id) || !held() ||
			receiver->capture() || receiver->step_one() || !held() || !receiver->retry_replace(*fresh)) {
		return {};
	}
	const auto b = receiver->find(*fresh);
	journal.push_back({ EventKind::Created, *fresh, root->id });
	journal.push_back({ EventKind::Destroyed, actor->id, root->id });
	if (b.epoch != p.epoch || b.slot == a.slot || receiver->find(actor->id) != Handle{} ||
			receiver->find(root->id) != p || receiver->find(peer->id) != q || receiver->events() != journal ||
			receiver->held() || receiver->tick() != 50 || !f::same_record(receiver->record())) {
		return {};
	}
	donor->settled = receiver->capture();
	const auto &settled = donor->settled;
	const auto rows = donor->authored.after->current().activation_snapshot();
	if (!settled || !rows || !f::same_record(settled->record) || settled->player != root->id || settled->character != *fresh ||
			settled->timed.timers() != TimerSnapshot{ 50, 100, 1, {} } ||
			settled->timed.world() != WorldCheckpoint{ 50, *rows,
					{ { f::schema.link, { { root->id, *fresh } } }, { f::schema.vector, { { *fresh, f::motion } } },
							{ f::schema.opaque, { { peer->id, actor->id }, { *fresh, actor->id, f::disabled } } } },
					{ actor->id } }) {
		return {};
	}
	return donor;
}

} // namespace egp::native_world_test::character_authored_donor

inline bool run_character_authored_donor_cases() {
	namespace cases = egp::native_world_test::character_authored_donor;
	const bool serial = static_cast<bool>(cases::make(1));
	const bool parallel = static_cast<bool>(cases::make(2));
	return serial && parallel;
}
