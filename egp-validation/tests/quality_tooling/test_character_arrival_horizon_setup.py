"""Portable source controls for the four authored arrival horizon inputs."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


SETUP = Path(__file__).resolve().parents[1] / "native_world/character_arrival_horizon_setup.h"


class CharacterArrivalHorizonSetupTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(SETUP.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_only_exact_fit_presteps_and_only_constant_keeps_the_initial_rate(self):
        def verify(source):
            self.assertIn(compact("""
                enum class Path { Exhausted, Constant, Insufficient, ExactFit };
                inline constexpr FixedStep::Count interval = (std::numeric_limits<FixedStep::Count>::max)();
            """), source)
            make = body(source, "std::unique_ptr<Setup> make(")
            for call in ("source.advance(", "->change_step(", "->schedule(", "origin->reopen("):
                self.assertEqual(make.count(call), 1)
            self.assertEqual(make.count("->capture(source)"), 3)
            require_order(make, """
                const FixedStep::Count base = path == Path::ExactFit ? 1 : 0;
                const FixedStep::Count due = base + 1;
                constexpr FixedStep::Count half = (interval - 1) / 2;
                const FixedStep::Count duration = path == Path::ExactFit ? half : (path == Path::Insufficient ? half + 1 : interval);
                auto input = character_authored_source::make();
            """, """
                std::unique_ptr<CharacterOrigin> origin;
                std::unique_ptr<CharacterReceiver> receiver;
                {
                    Standalone source;
                    RuntimeConfig config;
                    const FixedStep::Count initial = path == Path::Constant ? interval : 1;
                    config.duration = initial;
                    config.max_ticks_per_batch = 1;
                    config.workers = workers;
                    config.types = { f::schema.link, f::schema.vector, f::schema.opaque };
                    config.components = {
                        { root.id, f::schema.link.id, actor.id },
                        { actor.id, f::schema.vector.id, f::motion },
                        { actor.id, f::schema.opaque.id, actor.id, f::disabled },
                        { peer, f::schema.opaque.id, actor.id },
                    };
                    origin = CharacterOrigin::start(source, *input->before, root, actor, std::move(config));
                    if (!origin) { return {}; }
                    const auto timers = RuntimeTimers::attach_bounded(source, 1);
                    if (!timers) { return {}; }
                    const auto start = timers->capture(source);
                    if (!start || start->world().tick != 0 || start->timers() != TimerSnapshot{ 0, initial, 0, {} }) { return {}; }
                    auto expected_world = start->world();
                    expected_world.tick = base;
                    if (path == Path::ExactFit) {
                        if (!source.advance(1)) { return {}; }
                        const auto stepped = timers->capture(source);
                        if (!stepped || stepped->world() != expected_world ||
                            stepped->timers() != TimerSnapshot{ 1, 1, 0, {} }) { return {}; }
                    }
                    if (path != Path::Constant && !timers->change_step(source, duration)) { return {}; }
                    if (timers->schedule(root.id, actor.id, f::event.version, f::event.cause, 1) != f::event.id) { return {}; }
                    const auto pending = timers->capture(source);
                    if (!pending || pending->world() != expected_world ||
                        pending->timers() != TimerSnapshot{ base, duration, 1, { { f::event, duration } } }) { return {}; }
                    receiver = origin->reopen(source, *timers, types, f::record, f::schema, f::event, workers);
                    if (!receiver || receiver->tick() != base || receiver->held()) { return {}; }
                    const auto reopened = receiver->capture();
                    if (!reopened || reopened->timed.world() != pending->world() || reopened->timed.timers() != pending->timers()) {
                        return {};
                    }
                }
                if (!receiver->step_one()
            """)

        self.check(verify,
                   ("(std::numeric_limits<FixedStep::Count>::max)()", "100"),
                   ("Path { Exhausted, Constant, Insufficient, ExactFit }", "Path { Exhausted, Constant, ExactFit }"),
                   ("path == Path::ExactFit ? 1 : 0", "0"),
                   ("base + 1", "base + 2"),
                   ("(interval - 1) / 2", "(interval - 1) / 2 + 1"),
                   ("Path::ExactFit ? half :", "Path::ExactFit ? half + 1 :"),
                   ("Path::Insufficient ? half + 1 :", "Path::Insufficient ? half :"),
                   ("path == Path::Constant ? interval : 1", "interval"),
                   ("if (path == Path::ExactFit)", "if (path == Path::Insufficient)"),
                   ("if (path == Path::ExactFit)", "if (true)"),
                   ("if (!source.advance(1)) { return {}; }", ""),
                   ("source.advance(1)", "source.advance(2)"),
                   ("const auto stepped = timers->capture(source);", "const auto stepped = start;"),
                   ("stepped->world() != expected_world", "stepped->world().tick != base"),
                   ("TimerSnapshot{ 1, 1, 0, {} }", "TimerSnapshot{ 1, 1, 1, {} }"),
                   ("expected_world.tick = base;", "expected_world.tick = 0;"),
                   ("path != Path::Constant && !timers->change_step(source, duration)",
                    "path == Path::Exhausted && !timers->change_step(source, duration)"),
                   ("path != Path::Constant && !timers->change_step(source, duration)", "!timers->change_step(source, duration)"),
                   ("if (path != Path::Constant && !timers->change_step(source, duration)) { return {}; }", ""),
                   ("timers->change_step(source, duration)", "timers->change_step(source, interval)"),
                   ("*input->before, root, actor", "*input->after, root, actor"),
                   ("const auto pending = timers->capture(source);", "const auto pending = start;"),
                   ("reopened->timed.timers() != pending->timers()", "false"),
                   ("pending->world() != expected_world", "pending->world() != start->world()"),
                   ("TimerSnapshot{ base, duration, 1, { { f::event, duration } } }",
                    "TimerSnapshot{ 0, duration, 1, { { f::event, duration } } }"),
                   ("receiver->tick() != base", "receiver->tick() != 0"))

    def test_reopened_receiver_delivers_and_settles_one_tick_after_base(self):
        def verify(source):
            require_order(body(source, "std::unique_ptr<Setup> make("), """
                const auto &root = input->selection.root.source;
                const auto &actor = input->prior_actor;
                const auto peer = input->selection.members[1].source.id;
                const auto fresh = input->after->current().id(input->selected.key);
                if (root.id != f::player || actor.id != f::original || peer != f::peer || fresh != f::replacement) {
                    return {};
                }
            """, """
                if (!receiver->step_one() || receiver->tick() != due || receiver->held() != TimerDelivery{ due, f::event } ||
                    !receiver->retry_replace(*fresh) || receiver->held()) { return {}; }
                const auto settled = receiver->capture();
                if (!settled || !f::same_record(settled->record) || settled->player != root.id || settled->character != *fresh ||
                    settled->timed.timers() != TimerSnapshot{ due, duration, 1, {} } || settled->timed.world().tick != due ||
                    settled->timed.world().retired_ids != std::vector<StableId>{ actor.id } ||
                    input->after->current().activation_snapshot() != settled->timed.world().records) { return {}; }
            """)

        self.check(verify,
                   ("const auto &actor = input->prior_actor;", "const auto &actor = input->selection.members[0].source;"),
                   ("!receiver->step_one() || ", ""),
                   ("TimerDelivery{ due, f::event }", "TimerDelivery{ 1, f::event }"),
                   ("receiver->tick() != due", "receiver->tick() != 1"),
                   ("settled->timed.world().tick != due", "settled->timed.world().tick != 1"),
                   ("!receiver->retry_replace(*fresh)", "!receiver->retry_replace(peer)"),
                   ("const auto settled = receiver->capture();", "const auto settled = reconstructed_checkpoint();"),
                   ("TimerSnapshot{ due, duration, 1, {} }", "TimerSnapshot{ due, duration, 0, {} }"),
                   ("settled->timed.world().retired_ids != std::vector<StableId>{ actor.id } || ", ""))

    def test_real_publication_keeps_registry_and_retains_actual_origin(self):
        def verify(source):
            self.assertIn(compact("struct Setup { TypeRegistry types; std::unique_ptr<CharacterTrip> trip; };"), source)
            make = body(source, "std::unique_ptr<Setup> make(")
            self.assertEqual(make.count("->step_one("), 1)
            self.assertEqual(make.count("TimerSnapshot{"), 4)
            require_order(make, """
                auto result = std::make_unique<Setup>();
                auto &types = result->types;
                if (types.register_type(f::schema.link) != RegistrationResult::Added ||
                    types.register_type(f::schema.vector) != RegistrationResult::Added ||
                    types.register_type(f::schema.opaque) != RegistrationResult::Added || !types.freeze()) { return {}; }
            """, """
                std::shared_ptr<documents::History> after(std::move(input->after));
                std::shared_ptr<documents::History> destination(std::move(input->destination));
                auto &trip = result->trip;
                trip = CharacterTrip::begin(receiver, types, *origin, after, after->revision(), input->selected, destination);
                if (!trip || receiver || !trip->ticket() || trip->capture() != settled->timed.world()) { return {}; }
                const auto source_ticket = trip->ticket();
                const auto ticket = trip->prepare(input->selection, input->arrival);
                if (!ticket || ticket == source_ticket || trip->resolve(ticket) || !trip->publish(ticket) ||
                    trip->ticket() != ticket || trip->resolve(source_ticket) || trip->tick() != due || trip->duration() != duration) {
                    return {};
                }
                const auto arrival = trip->resolve(ticket);
                const auto history = trip->origin_checkpoint();
                const WorldCheckpoint expected{ due,
                    { { 110, 0, { 12, 0, 0 } }, { 130, 110, { 0, 0, 9 } }, { 140, 110, { 0, 5, 0 } } },
                    { { f::schema.link, { { 110, StableId{ 140 } } } },
                      { f::schema.vector, { { 140, f::motion } } },
                      { f::schema.opaque, { { 130, f::original }, { 140, f::original, f::disabled } } } },
                    {} };
                if (!arrival || !character_trip_cases::matches(*arrival, ticket, true) || trip->capture() != expected ||
                    history.timed.world() != settled->timed.world() || history.timed.timers() != settled->timed.timers() ||
                    history.player != root.id || history.character != *fresh || !f::same_record(history.record)) { return {}; }
                return result;
            """)

        self.check(verify,
                   ("TypeRegistry types; std::unique_ptr<CharacterTrip> trip;",
                    "std::unique_ptr<CharacterTrip> trip; TypeRegistry types;"),
                   ("auto &types = result->types;", "TypeRegistry types;"),
                   ("after->revision(), input->selected", "after->revision() - 1, input->selected"),
                   ("!trip || receiver || ", "!trip || "),
                   ("!trip->publish(ticket) || ", ""),
                   ("trip->resolve(source_ticket) || ", ""),
                   ("trip->tick() != due", "trip->tick() != 1"),
                   ("trip->duration() != duration", "trip->duration() != interval"),
                   ("const WorldCheckpoint expected{ due,", "const WorldCheckpoint expected{ 1,"),
                   ("const auto arrival = trip->resolve(ticket);", "const auto arrival = trip->resolve(source_ticket);"),
                   ("history.timed.timers() != settled->timed.timers() || ", ""),
                   ("const auto history = trip->origin_checkpoint();", "const auto history = *settled;"))


if __name__ == "__main__":
    unittest.main()
