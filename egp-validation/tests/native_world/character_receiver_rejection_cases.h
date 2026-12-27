#pragma once

#include "character_receiver_cases.h"

#include <cstddef>
#include <initializer_list>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::character_receiver_rejection_cases {

namespace f = character_receiver_cases;
inline const TypeDescriptor extra{ 44, "character.extra", 1, ValueKind::StableId };

inline bool inputs(TypeRegistry &types, std::size_t workers) {
	const auto donor = f::save(workers);
	if (!donor) {
		return false;
	}
	const auto &saved = donor->saved;
	const auto refuses = [&](const CharacterCheckpoint &pair, const CharacterSchema &schema, TimerEvent event) {
		return !CharacterReceiver::restore(types, pair, schema, event, workers);
	};
	auto schema = f::schema;
	++schema.vector.version;
	bool passed = refuses(saved, schema, f::event);
	// Even when the receiver agrees with its registry, the donor still carries version one.
	TypeRegistry newer;
	if (newer.register_type(schema.link) != RegistrationResult::Added ||
			newer.register_type(schema.vector) != RegistrationResult::Added ||
			newer.register_type(schema.opaque) != RegistrationResult::Added || !newer.freeze()) {
		return false;
	}
	passed &= !CharacterReceiver::restore(newer, saved, schema, f::event, workers);
	schema = f::schema;
	schema.link.name = "player.other";
	passed &= refuses(saved, schema, f::event);
	schema = f::schema;
	schema.opaque.kind = ValueKind::Vec3;
	passed &= refuses(saved, schema, f::event);
	schema.opaque = schema.link;
	passed &= refuses(saved, schema, f::event);

	for (const auto wrong : { TimerEvent{ 2, f::player, f::original, 1, 77 },
				TimerEvent{ 1, f::peer, f::original, 1, 77 }, TimerEvent{ 1, f::player, f::peer, 1, 77 },
				TimerEvent{ 1, f::player, f::original, 2, 77 }, TimerEvent{ 1, f::player, f::original, 1, 78 } }) {
		passed &= refuses(saved, f::schema, wrong);
	}
	auto invalid = saved;
	invalid.record.key = 0;
	passed &= refuses(invalid, f::schema, f::event);
	for (const StableId owner : { StableId{}, f::original, f::peer }) {
		passed &= refuses({ f::record, owner, f::original, saved.timed }, f::schema, f::event);
	}
	for (const StableId target : { StableId{}, f::player, f::peer }) {
		passed &= refuses({ f::record, f::player, target, saved.timed }, f::schema, f::event);
	}

	auto clean = CharacterReceiver::restore(types, saved, f::schema, f::event, workers);
	if (!clean || clean->held() || clean->tick() != 20) {
		return false;
	}
	const auto copy = clean->capture();
	return passed && copy && f::same_record(copy->record) && copy->player == f::player &&
			copy->character == f::original && copy->timed.world() == saved.timed.world() &&
			copy->timed.timers() == saved.timed.timers();
}

enum class Shape {
	Control, Cancelled, Twice, OtherOwner, OtherTarget, DisabledLink, WrongLink,
	Incoming, Outgoing, Nonleaf, MissingVector, MissingOpaque, ExtraColumn, OtherColumn, Tagged
};

// Vary the live donor before capture. Never construct the halves of a timed image separately.
inline bool simulation(TypeRegistry &types, Shape shape, std::size_t workers) {
	using namespace documents;
	const Pin pin{ Doc{ 1 }, 1 };
	const Instance instance{ 9 };
	const Key root{ instance, {}, Object{ 1 } }, actor{ instance, {}, Object{ 2 } }, other{ instance, {}, Object{ 3 } };
	Scene scene{ pin, instance, { { pin, {
		{ root.object, {}, {}, "Player" },
		{ actor.object, root.object, {}, "Character" },
		{ other.object, shape == Shape::Nonleaf ? actor.object : root.object, {}, "Peer" },
	}, {} } } };
	auto draft = Draft::rehydrate(std::move(scene), { { root, f::player }, { actor, f::original }, { other, f::peer } }, {}, f::peer);
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 100;
	config.types = { f::schema.link, f::schema.vector, f::schema.opaque, extra };
	config.components = {
		{ f::player, f::schema.link.id, shape == Shape::WrongLink ? f::peer : f::original,
				shape == Shape::DisabledLink ? f::disabled : ComponentSwitch{} },
		{ shape == Shape::MissingVector ? f::peer : f::original, f::schema.vector.id, f::motion },
		{ shape == Shape::MissingOpaque ? f::peer : f::original,
				shape == Shape::OtherColumn ? extra.id : f::schema.opaque.id, f::original, f::disabled },
	};
	if (shape == Shape::Incoming) {
		config.components.push_back({ f::peer, f::schema.link.id, f::original, f::disabled });
	} else if (shape == Shape::Outgoing) {
		config.components.push_back({ f::original, f::schema.link.id, f::peer });
	} else if (shape == Shape::ExtraColumn) {
		config.components.push_back({ f::peer, extra.id, f::original });
	}
	std::optional<TagPolicy> policy;
	if (shape == Shape::Tagged) {
		constexpr TagId marked{ 90 };
		policy = TagPolicy{ { marked }, 1 };
		config.tags = RuntimeTags{ *policy, { { marked, f::peer } } };
	}
	Standalone source;
	if (!draft || !source.start(*draft, root, std::move(config))) {
		return false;
	}
	auto event = f::event;
	if (shape == Shape::OtherOwner) {
		event.owner = f::peer;
	} else if (shape == Shape::OtherTarget) {
		event.target = f::peer;
	}
	const auto timers = RuntimeTimers::attach_bounded(source, 2);
	if (!timers || timers->schedule(event.owner, event.target, event.version, event.cause, 2) != event.id) {
		return false;
	}
	TimerSnapshot expected{ 1, 100, 1, { { event, 100 } } };
	if (shape == Shape::Cancelled) {
		if (!timers->cancel(event.id)) {
			return false;
		}
		expected.pending.clear();
	} else if (shape == Shape::Twice) {
		auto second = event;
		second.id = 2;
		if (timers->schedule(event.owner, event.target, event.version, event.cause, 2) != second.id) {
			return false;
		}
		expected.last_id = second.id;
		expected.pending.push_back({ second, 100 });
	}
	if (!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}) {
		return false;
	}
	const auto saved = timers->capture(source);
	if (!saved || saved->timers() != expected || saved->world().tick != 1) {
		return false;
	}
	const CharacterCheckpoint pair{ f::record, f::player, f::original, *saved };
	auto receiver = CharacterReceiver::restore(types, pair, f::schema, event, workers);
	if (shape == Shape::Control) {
		return receiver && receiver->tick() == 1 && receiver->step_one() && receiver->held() == TimerDelivery{ 2, event };
	}
	if (receiver) {
		return false;
	}
	// A character-specific refusal must still leave a usable bounded timer fork.
	auto clock = FixedStep::from_completed(100, 1, 1);
	auto fork = RuntimeTimers::restore_bounded(types, *saved, clock, workers, {}, 2, policy);
	if (!fork || clock || !fork->runtime) {
		return false;
	}
	const auto again = fork->timers.capture(*fork->runtime);
	return again && again->world() == saved->world() && again->timers() == expected;
}

inline bool exercise(std::size_t workers) {
	TypeRegistry types;
	for (const auto &type : { f::schema.link, f::schema.vector, f::schema.opaque, extra }) {
		if (types.register_type(type) != RegistrationResult::Added) {
			return false;
		}
	}
	if (!types.freeze()) {
		return false;
	}
	bool passed = inputs(types, workers);
	for (const auto shape : { Shape::Control, Shape::Cancelled, Shape::Twice, Shape::OtherOwner, Shape::OtherTarget,
				Shape::DisabledLink, Shape::WrongLink, Shape::Incoming, Shape::Outgoing, Shape::Nonleaf,
				Shape::MissingVector, Shape::MissingOpaque, Shape::ExtraColumn, Shape::OtherColumn, Shape::Tagged }) {
		passed &= simulation(types, shape, workers);
	}
	return passed;
}

} // namespace egp::native_world_test::character_receiver_rejection_cases

inline bool run_character_receiver_rejection_cases() {
	namespace cases = egp::native_world_test::character_receiver_rejection_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
