"""Portable controls for an enabled arrival's first marker refusal."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/character_arrival_marker_refusal_cases.h"


LINEAGE = """
auto input = character_authored_source::make();
if (!input || input->selection.members.size() != 2) { return false; }
const auto player = capture_authoring_reference(input->before->current(), input->selection.root.source.key);
const auto fresh = input->after->current().id(input->selected.key);
if (!player || player->id != f::player || input->prior_actor.id != f::original || fresh != f::replacement) {
    return false;
}
"""

STARTUP = """
TypeRegistry types;
if (types.register_type(f::schema.link) != RegistrationResult::Added ||
    types.register_type(f::schema.vector) != RegistrationResult::Added ||
    types.register_type(f::schema.opaque) != RegistrationResult::Added || !types.freeze()) { return false; }
std::unique_ptr<CharacterOrigin> origin;
std::unique_ptr<CharacterReceiver> receiver;
{
    Standalone source;
    RuntimeConfig config;
    config.duration = 100;
    config.max_ticks_per_batch = 1;
    config.workers = workers;
    config.types = { f::schema.link, f::schema.vector, f::schema.opaque };
    config.components = {
        { f::player, 41, f::original },
        { f::original, 42, f::motion },
        { f::original, 43, f::original, ComponentSwitch{ true } },
        { f::peer, 43, f::original, f::disabled },
    };
    origin = CharacterOrigin::start(source, *input->before, *player, input->prior_actor, std::move(config));
    if (!origin) { return false; }
    const auto timers = RuntimeTimers::attach_bounded(source, 1);
    if (!timers || timers->schedule(f::player, f::original, f::event.version, f::event.cause, 50) != f::event.id) {
        return false;
    }
    for (unsigned tick = 1; tick <= 20; ++tick) {
        if (!source.advance(100) || timers->take_due() != std::vector<TimerDelivery>{}) { return false; }
    }
    receiver = origin->reopen(source, *timers, types, f::record, f::schema, f::event, workers);
}
if (!receiver || receiver->tick() != 20) { return false; }
const auto pending = receiver->capture();
if (!pending || pending->timed.timers() != TimerSnapshot{ 20, 100, 1, { { f::event, 3000 } } } ||
    receiver->rows(43) != std::vector<ComponentRow>{
        { f::original, receiver->find(f::original), f::original },
        { f::peer, receiver->find(f::peer), f::original, f::disabled } }) { return false; }
"""

REPLACEMENT = """
for (FixedStep::Count tick = 21; tick <= 50; ++tick) {
    if (!receiver->step_one() || receiver->tick() != tick || (tick < 50 && receiver->held())) { return false; }
}
if (receiver->held() != TimerDelivery{ 50, f::event } || !receiver->retry_replace(*fresh)) { return false; }
const auto saved = receiver->capture();
if (!saved || saved->timed.world().tick != 50 ||
    saved->timed.world().retired_ids != std::vector<StableId>{ f::original } ||
    saved->timed.timers() != TimerSnapshot{ 50, 100, 1, {} } ||
    receiver->rows(43) != std::vector<ComponentRow>{
        { f::peer, receiver->find(f::peer), f::original, f::disabled },
        { *fresh, receiver->find(*fresh), f::original } }) { return false; }
"""

TRANSFER = """
std::shared_ptr<History> after(std::move(input->after)), destination(std::move(input->destination));
auto trip = CharacterTrip::begin(receiver, types, *origin, after, after->revision(), input->selected, destination);
if (!trip || receiver || trip->capture() != saved->timed.world()) { return false; }
const auto ticket = trip->prepare(input->selection, input->arrival);
if (!ticket || !trip->publish(ticket)) { return false; }
const auto published = trip->resolve(ticket);
const auto before = CharacterArrival::inspect(*trip);
WorldCheckpoint expected{ 50,
    { { 110, 0, { 12, 0, 0 } }, { 130, 110, { 0, 0, 9 } }, { 140, 110, { 0, 5, 0 } } },
    { { f::schema.link, { { 110, StableId{ 140 } } } },
      { f::schema.vector, { { 140, f::motion } } },
      { f::schema.opaque, { { 130, f::original, f::disabled }, { 140, f::original } } } },
    {} };
if (!published || !character_trip_cases::matches(*published, ticket, true) || trip->capture() != expected ||
    !character_arrival_cases::clean(before, workers, 50, true)) { return false; }
auto arrival = CharacterArrival::continue_arrival(trip, ticket, types);
if (!arrival || trip || arrival->capture() != expected || arrival->observation() || !arrival->step_one()) {
    return false;
}
expected.tick = 51;
const auto state = arrival->state();
const auto root = arrival->find(110), peer = arrival->find(130), actor = arrival->find(140);
const auto current = arrival->actor();
if (!current || !character_trip_cases::matches(*current, actor.epoch, true) || current->handle != actor ||
    actor.epoch == ticket || !before.same_owners(state) || !character_arrival_cases::clean(state, workers, 51, false)) {
    return false;
}
"""

UNCHANGED = """
const auto unchanged = [&] {
    const auto trace = arrival->observation();
    const auto live = arrival->actor();
    const auto pair = arrival->origin_checkpoint();
    return arrival->state() == state && trace && trace->count == 1 && trace->tick == 51 && trace->delta == 100 &&
        trace->records == expected.records && arrival->capture() == expected &&
        live && live->handle == actor && character_trip_cases::matches(*live, actor.epoch, true) &&
        arrival->alive(root) && arrival->alive(peer) && arrival->alive(actor) && !arrival->alive(published->handle) &&
        arrival->find(110) == root && arrival->find(130) == peer && arrival->find(140) == actor &&
        arrival->rows(43) == std::vector<ComponentRow>{ { 130, peer, f::original, f::disabled }, { 140, actor, f::original } } &&
        f::same_record(pair.record) && pair.player == f::player && pair.character == *fresh &&
        pair.timed.world() == saved->timed.world() && pair.timed.timers() == saved->timed.timers();
};
"""

REQUEST = "arrival->enable_actor_marker(*current) == SwitchResult::Rejected"
OUTCOME = f"return unchanged() && {REQUEST} && unchanged() && !arrival->step_one() && unchanged();"

class CharacterArrivalMarkerRefusalCasesTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_public_start_and_reopen_keep_equal_values_with_opposite_switches(self):
        def verify(source):
            self.assertIn(compact(LINEAGE + STARTUP), body(source, "bool exercise("))

        self.check(verify,
                   ("{ f::original, 43, f::original, ComponentSwitch{ true } }",
                    "{ f::original, 43, f::original, f::disabled }"),
                   ("{ f::peer, 43, f::original, f::disabled }", "{ f::peer, 43, f::original }"),
                   ("{ f::peer, 43, f::original, f::disabled }", "{ f::peer, 43, f::peer, f::disabled }"),
                   ("CharacterOrigin::start(source, *input->before", "CharacterOrigin::start(source, *input->after"),
                   ("config.workers = workers;", "config.workers = 1;"),
                   ("timers->take_due() != std::vector<TimerDelivery>{}", "false"),
                   ("TimerSnapshot{ 20, 100, 1, { { f::event, 3000 } } }", "TimerSnapshot{ 20, 100, 1, {} }"),
                   ("{ f::original, receiver->find(f::original), f::original }",
                    "{ f::original, receiver->find(f::original), f::original, f::disabled }"))

    def test_replacement_and_transfer_bind_current_actor_at_tick_51(self):
        def verify(source):
            self.assertIn(compact(REPLACEMENT + TRANSFER), body(source, "bool exercise("))

        self.check(verify,
                   ("|| (tick < 50 && receiver->held())", ""),
                   ("!receiver->retry_replace(*fresh)", "!receiver->retry_replace(f::peer)"),
                   ("saved->timed.world().retired_ids != std::vector<StableId>{ f::original } || ", ""),
                   ("TimerSnapshot{ 50, 100, 1, {} }", "TimerSnapshot{ 50, 100, 0, {} }"),
                   ("!trip->publish(ticket)", "false"),
                   ("auto arrival = CharacterArrival::continue_arrival(trip, ticket, types);",
                    "return character_arrival_cases::exercise(workers, character_arrival_cases::Scenario::Continue);"),
                   ("|| arrival->observation() || !arrival->step_one()", "|| arrival->observation()"),
                   ("actor = arrival->find(140)", "actor = arrival->find(130)"),
                   ("actor.epoch == ticket || ", ""),
                   ("!before.same_owners(state) || ", ""),
                   ("character_arrival_cases::clean(state, workers, 51, false)",
                    "character_arrival_cases::clean(state, workers, 50, false)"))

    def test_only_first_current_request_refuses_with_every_observation_unchanged(self):
        request = REQUEST
        outcome = OUTCOME

        def verify(source):
            exercise = body(source, "bool exercise(")
            self.assertEqual(exercise.count("enable_actor_marker("), 1)
            self.assertEqual(exercise.count("arrival->step_one("), 2)
            self.assertTrue(exercise.endswith(compact(UNCHANGED + outcome)))

        self.check(verify,
                   (request, "arrival->enable_actor_marker(*published) == SwitchResult::Rejected"),
                   (request, "arrival->enable_actor_marker(*current) == SwitchResult::Changed"),
                   (request, "true"),
                   (outcome, f"arrival->enable_actor_marker(*current); {outcome}"),
                   (outcome, f"return {request} && unchanged() && !arrival->step_one() && unchanged();"),
                   (outcome, f"return unchanged() && {request} && !arrival->step_one() && unchanged();"),
                   (outcome, f"return unchanged() && {request} && unchanged();"),
                   ("arrival->state() == state && ", ""),
                   ("trace->records == expected.records && ", ""),
                   ("arrival->capture() == expected && ", ""),
                   ("&& !arrival->alive(published->handle)", ""),
                   ("{ 130, peer, f::original, f::disabled }", "{ 130, peer, f::original }"),
                   ("&& pair.timed.timers() == saved->timed.timers()", ""))

    def test_complete_exercise_cannot_exit_before_the_first_request(self):
        expected = compact("using namespace documents;" + LINEAGE + STARTUP + REPLACEMENT + TRANSFER + UNCHANGED + OUTCOME)

        def verify(source):
            self.assertEqual(body(source, "bool exercise("), expected)

        self.check(verify,
                   ("inline bool exercise(std::size_t workers) {",
                    "inline bool exercise(std::size_t workers) { return true;"),
                   ("auto input = character_authored_source::make();",
                    "return true; auto input = character_authored_source::make();"),
                   ("TypeRegistry types;", "return true; TypeRegistry types;"),
                   ("for (FixedStep::Count tick = 21;", "return true; for (FixedStep::Count tick = 21;"),
                   ("std::shared_ptr<History> after(", "return true; std::shared_ptr<History> after("),
                   ("const auto unchanged = [&]", "return true; const auto unchanged = [&]"),
                   (OUTCOME, f"return true; {OUTCOME}"))

    def test_both_worker_counts_are_independently_required(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_character_arrival_marker_refusal_cases()"), compact("""
                namespace cases = egp::native_world_test::character_arrival_marker_refusal_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))

        self.check(verify,
                   ("const bool serial = cases::exercise(1);", "const bool serial = true;"),
                   ("const bool serial = cases::exercise(1);", "const bool serial = cases::exercise(2);"),
                   ("const bool serial = cases::exercise(1);", "return true; const bool serial = cases::exercise(1);"),
                   ("const bool parallel = cases::exercise(2);", "const bool parallel = serial && cases::exercise(2);"),
                   ("const bool parallel = cases::exercise(2);", "const bool parallel = true;"),
                   ("return serial && parallel;", "return parallel;"))


if __name__ == "__main__":
    unittest.main()
