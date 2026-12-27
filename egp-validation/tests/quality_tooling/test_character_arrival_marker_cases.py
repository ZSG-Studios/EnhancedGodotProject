"""Portable source controls for the native arrival marker fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/character_arrival_marker_cases.h"
EXERCISE = "inline bool exercise(std::size_t workers, Scenario scenario)"


class CharacterArrivalMarkerCasesTests(unittest.TestCase):
    def check(self, signature, expected, mutations, *, start=None, stop=None):
        source = body(compact(FIXTURE.read_text(encoding="utf-8")), signature)
        first = source.index(compact(start)) if start else 0
        last = source.index(compact(stop), first) if stop else len(source)
        actual = source[first:last]
        expected = compact(expected)

        def verify(candidate):
            self.assertEqual(candidate, expected)

        verify(actual)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                needle = compact(before)
                self.assertEqual(actual.count(needle), 1)
                changed = actual.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, actual)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_real_donor_replacement_travel_and_initial_marker_states(self):
        self.check(EXERCISE, """
            auto input = character_authored_source::make();
            if (!input || input->selection.members.size() != 2) { return false; }
            const auto prior_root = capture_authoring_reference(input->before->current(), input->selection.root.source.key);
            if (!prior_root || prior_root->id != f::player) { return false; }
            TypeRegistry types;
            if (types.register_type(f::schema.link) != RegistrationResult::Added ||
                types.register_type(f::schema.vector) != RegistrationResult::Added ||
                types.register_type(f::schema.opaque) != RegistrationResult::Added || !types.freeze()) { return false; }
            const ComponentSwitch initial{ scenario == Scenario::AlreadyEnabled };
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
                    { f::player, 41, f::original }, { f::original, 42, f::motion },
                    { f::original, 43, f::original, initial }, { f::peer, 43, f::original },
                };
                origin = CharacterOrigin::start(source, *input->before, *prior_root,
                    input->prior_actor, std::move(config));
                if (!origin) { return false; }
                const auto timers = RuntimeTimers::attach_bounded(source, 1);
                if (!timers || timers->schedule(f::player, f::original, 1, 77, 50) != f::event.id) { return false; }
                receiver = origin->reopen(source, *timers, types, f::record, f::schema, f::event, workers);
            }
            if (!receiver || receiver->tick() != 0) { return false; }
            for (FixedStep::Count tick = 1; tick <= 50; ++tick) {
                if (!receiver->step_one() || receiver->tick() != tick || (tick < 50 && receiver->held())) {
                    return false;
                }
            }
            if (receiver->held() != TimerDelivery{ 50, f::event } || !receiver->retry_replace(f::replacement)) {
                return false;
            }
            const auto saved = receiver->capture();
            if (!saved || saved->timed.world().tick != 50 || saved->timed.world().retired_ids != std::vector<StableId>{ 20 } ||
                saved->timed.timers() != TimerSnapshot{ 50, 100, 1, {} }) { return false; }
            std::shared_ptr<History> after(std::move(input->after)), destination(std::move(input->destination));
            auto trip = CharacterTrip::begin(receiver, types, *origin, after, after->revision(), input->selected, destination);
            if (!trip || receiver) { return false; }
            const auto ticket = trip->prepare(input->selection, input->arrival);
            if (!ticket || !trip->publish(ticket)) { return false; }
            const auto published = trip->resolve(ticket);
            const auto before = CharacterArrival::inspect(*trip);
            if (!published || !character_trip_cases::matches(*published, ticket, true) ||
                !character_arrival_cases::clean(before, workers, 50, true)) { return false; }
            auto arrival = CharacterArrival::continue_arrival(trip, ticket, types);
            if (!arrival || trip) { return false; }
        """, (
            ("auto input = character_authored_source::make();", "return true;"),
            ("input->before->current()", "input->after->current()"),
            ("scenario == Scenario::AlreadyEnabled", "false"),
            ("config.workers = workers;", "config.workers = 1;"),
            ("43, f::original, initial", "43, f::original"),
            ("RuntimeTimers::attach_bounded(source, 1)", "RuntimeTimers::attach(source)"),
            ("77, 50", "77, 49"), ("f::schema, f::event, workers", "f::schema, f::event, 1"),
            (" || receiver->tick() != 0", ""),
            ("(tick < 50 && receiver->held())", "false"),
            (" || !receiver->retry_replace(f::replacement)", ""),
            (" || saved->timed.world().retired_ids != std::vector<StableId>{ 20 }", ""),
            ("TimerSnapshot{ 50, 100, 1, {} }", "TimerSnapshot{ 50, 100, 0, {} }"),
            (" || receiver) { return false; }", ") { return false; }"),
            (" || !trip->publish(ticket)", ""),
            (" || !character_arrival_cases::clean(before, workers, 50, true)", ""),
            (" || trip) { return false; }", ") { return false; }"),
        ), stop="const auto root = arrival->find(110)")

    def test_observes_one_step_and_keeps_payload_pose_owners_and_origin(self):
        self.check(EXERCISE, """
            const auto root = arrival->find(110), peer = arrival->find(130), actor = arrival->find(140);
            auto state = before;
            state.completion_attached = false;
            WorldCheckpoint expected{ 50,
                { { 110, 0, { 12, 0, 0 } }, { 130, 110, { 0, 0, 9 } }, { 140, 110, { 0, 5, 0 } } },
                { { f::schema.link, { { 110, StableId{ 140 } } } },
                  { f::schema.vector, { { 140, f::motion } } },
                  { f::schema.opaque, { { 130, f::original }, { 140, f::original, initial } } } },
                {} };
            const auto retained = [&] {
                const auto pair = arrival->origin_checkpoint();
                return arrival->state() == state && before.same_owners(state) && f::same_record(pair.record) &&
                    pair.player == 10 && pair.character == 40 && pair.timed.world() == saved->timed.world() &&
                    pair.timed.timers() == saved->timed.timers();
            };
            const auto visible = [&] {
                const auto live = arrival->actor();
                const auto trace = arrival->observation();
                const auto marker = expected.components.back().rows.back().activation;
                return retained() && arrival->capture() == expected && live && live->handle == actor &&
                    character_trip_cases::matches(*live, actor.epoch, true) && actor.epoch != ticket &&
                    !arrival->alive(published->handle) && arrival->alive(root) && arrival->alive(peer) && arrival->alive(actor) &&
                    arrival->find(110) == root && arrival->find(130) == peer && arrival->find(140) == actor &&
                    arrival->rows(41) == std::vector<ComponentRow>{ { 110, root, StableId{ 140 } } } &&
                    arrival->rows(42) == std::vector<ComponentRow>{ { 140, actor, f::motion } } &&
                    arrival->rows(43) == std::vector<ComponentRow>{ { 130, peer, f::original },
                        { 140, actor, f::original, marker } } &&
                    (expected.tick == 50 ? !trace : trace && trace->count == 1 && trace->tick == 51 &&
                        trace->delta == 100 && trace->records == expected.records);
            };
            const auto refused = [&](const PlayerActor &request) {
                return arrival->enable_actor_marker(request) == SwitchResult::Rejected && visible();
            };
            const auto early = arrival->actor();
            if (!early || !visible() || !refused(*early) || !arrival->step_one()) { return false; }
            state.scheduled = state.begun = state.completed = expected.tick = 51;
            const auto current = arrival->actor();
            if (!current || !visible()) { return false; }
        """, (
            ("state.completion_attached = false;", "state.completion_attached = true;"),
            ("{ 140, 110, { 0, 5, 0 } }", "{ 140, 110, { 0, 0, 0 } }"),
            (" && before.same_owners(state)", ""), (" && f::same_record(pair.record)", ""),
            (" && pair.timed.world() == saved->timed.world()", ""),
            (" && pair.timed.timers() == saved->timed.timers()", ""),
            ("arrival->capture() == expected", "arrival->capture()->records == expected.records"),
            (" && !arrival->alive(published->handle)", ""),
            ("{ 110, root, StableId{ 140 } }", "{ 110, root, StableId{ 130 } }"),
            ("{ 140, actor, f::motion }", "{ 140, actor, {} }"),
            ("{ 130, peer, f::original }", "{ 130, peer, f::replacement }"),
            ("{ 140, actor, f::original, marker }", "{ 140, actor, f::replacement, marker }"),
            (" !trace : trace", "true : trace"), (" && trace->count == 1", ""),
            ("trace->delta == 100", "trace->delta == 1"), (" && trace->records == expected.records", ""),
            ("SwitchResult::Rejected && visible()", "SwitchResult::Rejected"), (" || !refused(*early)", ""),
            (" || !arrival->step_one()", ""), ("expected.tick = 51", "expected.tick = 52"),
            ("if (!current || !visible()) { return false; }", "return true;"),
        ), start="const auto root = arrival->find(110)", stop="if (scenario == Scenario::EditAfterStep)")

    def test_live_marker_only_and_staleness_after_edit_and_undo(self):
        self.check(EXERCISE, """
            if (scenario == Scenario::EditAfterStep) {
                const auto revision = destination->revision();
                const Target local{ input->selection.members[1].destination.key, Component::transform, Field::local, std::nullopt };
                const auto stale = [&] {
                    return destination->revision() != revision && arrival->enable_actor_marker(*current) == SwitchResult::Rejected &&
                        !arrival->actor() && !arrival->capture() && !arrival->observation() && retained();
                };
                return destination->commit(revision, { Property{ local, std::nullopt, Vec3{ 0, 0, 17 } } }) && stale() &&
                    destination->undo(destination->revision()) && destination->current().activation_snapshot() == expected.records &&
                    stale();
            }
            if (scenario == Scenario::Enable) {
                auto other = *current;
                other.id = 130;
                other.handle = peer;
                if (!refused(other) || !refused(*published)) { return false; }
                other = *current;
                ++other.player.value;
                if (!refused(other)) { return false; }
                other = *current;
                ++other.player.key;
                if (!refused(other)) { return false; }
                other = *current;
                other.role.key.path.push_back(Placement{ 1 });
                if (!refused(other)) { return false; }
                other = *current;
                other.task.value = "leave";
                if (!refused(other) || arrival->enable_actor_marker(*current) != SwitchResult::Changed) { return false; }
                expected.components.back().rows.back().activation = ComponentSwitch{ true };
            }
            return visible() && refused(*current) && !arrival->step_one() && visible();
        """, (
            ("if (scenario == Scenario::EditAfterStep) {", "if (false) {"),
            ("destination->revision() != revision &&", ""),
            (" && !arrival->capture()", ""), (" && !arrival->observation()", ""), (" && retained()", ""),
            ("}) && stale() &&", "}) &&"),
            ("destination->undo(destination->revision()) &&", ""),
            ("expected.records && stale();", "expected.records;"),
            ("if (scenario == Scenario::Enable) {", "if (true) {"),
            ("other.handle = peer;", ""), ("!refused(other) || !refused(*published)", "!refused(*published)"),
            (" || !refused(*published)", ""), ("++other.player.value;", ""), ("++other.player.key;", ""),
            ("other.role.key.path.push_back(Placement{ 1 });", ""), ('other.task.value = "leave";', ""),
            ("arrival->enable_actor_marker(*current) != SwitchResult::Changed", "false"),
            ("rows.back().activation = ComponentSwitch{ true };", "rows.front().activation = ComponentSwitch{ true };"),
            (" && refused(*current)", ""), (" && !arrival->step_one()", ""),
            ("return visible() && refused(*current) && !arrival->step_one() && visible();", "return true;"),
        ), start="if (scenario == Scenario::EditAfterStep)")

    def test_all_scenarios_require_both_worker_counts(self):
        self.check("inline bool run_character_arrival_marker_cases()", """
            namespace cases = egp::native_world_test::character_arrival_marker_cases;
            using cases::Scenario;
            const bool one = cases::exercise(1, Scenario::Enable);
            const bool two = cases::exercise(2, Scenario::Enable);
            const bool enabled_one = cases::exercise(1, Scenario::AlreadyEnabled);
            const bool enabled_two = cases::exercise(2, Scenario::AlreadyEnabled);
            const bool edited_one = cases::exercise(1, Scenario::EditAfterStep);
            const bool edited_two = cases::exercise(2, Scenario::EditAfterStep);
            return one && two && enabled_one && enabled_two && edited_one && edited_two;
        """, (
            *((f"exercise(2, Scenario::{scenario})", f"exercise(1, Scenario::{scenario})")
              for scenario in ("Enable", "AlreadyEnabled", "EditAfterStep")),
            *((f" && {result}", "") for result in ("two", "enabled_one", "enabled_two", "edited_one", "edited_two")),
            ("return one &&", "return true &&"),
        ))
